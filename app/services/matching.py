"""Two-way matching engine.

Pipeline (same in both directions):
  1. Hybrid retrieval (dense + BM25) narrows the pool to RETRIEVAL_TOP_N.
  2. Rule-based signals score every retrieved item (cheap, explainable).
  3. The LLM scores and explains only the top-K (cost control), with results cached per
     (job version, candidate version) so repeated requests don't re-bill.
  4. Final score = 0.15 * retrieval + 0.35 * rules + 0.50 * LLM.
  5. Mutual score = harmonic mean of "candidate fits company" and "company fits candidate".
"""
import logging
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Candidate, Company, Job, MatchResult, ShortlistDecision
from app.services import vector_store
from app.services.anonymizer import anonymize
from app.services.events import audit
from app.services.llm import LLMError, get_llm
from app.services.scoring import candidate_job_signals, harmonic, job_preference_signals, skill_gap_summary

log = logging.getLogger(__name__)
W_RETRIEVAL, W_RULES, W_LLM = 0.15, 0.35, 0.50
LLM_WORKERS = 5


def visible_candidate_ids(db: Session, company: Company) -> set[int]:
    """A company sees self-registered candidates plus candidates it uploaded itself (never another company's)."""
    rows = db.execute(select(Candidate.id).where(
        Candidate.status == "ready",
        or_(Candidate.user_id.is_not(None), Candidate.sourced_by_company_id == company.id),
    )).scalars()
    return set(rows)


def _job_query(job: Job) -> str:
    req = job.requirements
    return (f"{job.title}. {req.get('summary', '')} Required: {', '.join(req.get('required_skills', []))}. "
            f"Responsibilities: {'; '.join(req.get('responsibilities', []))}")


def _candidate_query(cand: Candidate) -> str:
    p = cand.profile
    interests = ", ".join((cand.preferences or {}).get("tech_interests", []))
    return (f"{p.get('headline', '')}. {p.get('summary', '')} Skills: {', '.join(p.get('skills', []))}. "
            f"Interests: {interests}")


def _job_payload(job: Job) -> dict:
    return {"title": job.title, "company": job.company.name, **job.requirements}


def _company_payload(company: Company) -> dict:
    return {"name": company.name, **(company.profile or {})}


def _cached(db: Session, job: Job, cand: Candidate, direction: str) -> MatchResult | None:
    # Valid only for the same job/candidate versions AND the same LLM, so switching provider
    # (e.g. mock -> Gemini) re-scores instead of showing the old provider's results.
    return db.execute(select(MatchResult).where(
        MatchResult.job_id == job.id, MatchResult.candidate_id == cand.id, MatchResult.direction == direction,
        MatchResult.job_version == job.content_version, MatchResult.candidate_version == cand.content_version,
        MatchResult.model == get_llm().name,
    )).scalar_one_or_none()


def _store(db: Session, job: Job, cand: Candidate, direction: str, assessment: dict, model: str) -> None:
    existing = db.execute(select(MatchResult).where(
        MatchResult.job_id == job.id, MatchResult.candidate_id == cand.id, MatchResult.direction == direction,
    )).scalar_one_or_none()
    if existing is None:
        existing = MatchResult(job_id=job.id, candidate_id=cand.id, direction=direction)
        db.add(existing)
    existing.job_version, existing.candidate_version = job.content_version, cand.content_version
    existing.llm_score, existing.assessment, existing.model = float(assessment["score"]), assessment, model


def _candidate_text_for_llm(cand: Candidate) -> str:
    if get_settings().anonymize_for_scoring:
        return anonymize(cand.raw_text, cand.full_name)
    return cand.raw_text


def _redact(cand: Candidate, text: str) -> str:
    return anonymize(text, cand.full_name) if get_settings().anonymize_for_scoring else text


def _profile_for_llm(cand: Candidate) -> dict:
    # The schema has no name/contact fields, but free-text fields could still echo them - redact defensively.
    p = dict(cand.profile)
    for key in ("headline", "summary"):
        if isinstance(p.get(key), str):
            p[key] = _redact(cand, p[key])
    return p


def assess_pair(db: Session, job: Job, cand: Candidate) -> dict:
    """Get (cached or fresh) LLM assessment of a candidate for a job - company's perspective."""
    cached = _cached(db, job, cand, "job_to_candidate")
    if cached:
        return cached.assessment
    signals = candidate_job_signals(job.requirements, cand.profile, cand.raw_text)
    llm = get_llm()
    assessment = llm.assess_candidate_for_job(_job_payload(job), _candidate_text_for_llm(cand),
                                              _profile_for_llm(cand), signals).model_dump()
    _store(db, job, cand, "job_to_candidate", assessment, llm.name)
    db.commit()
    return assessment


# ---------------------------------------------------------------------------
# Company side: shortlist candidates for a job
# ---------------------------------------------------------------------------
def shortlist_for_job(db: Session, job: Job, company: Company, limit: int = 20, min_score: float = 0,
                      use_llm: bool = True, actor_user_id: int | None = None) -> list[dict]:
    settings = get_settings()
    visible = visible_candidate_ids(db, company)
    if not visible:
        return []
    hits = vector_store.search_owners(db, "candidate", _job_query(job), top_n=settings.retrieval_top_n,
                                      owner_ids=visible)
    if not hits:
        return []
    best = max(h.score for h in hits) or 1.0
    cands = {c.id: c for c in db.execute(select(Candidate).where(Candidate.id.in_([h.owner_id for h in hits]))).scalars()}

    rows = []
    for h in hits:
        cand = cands[h.owner_id]
        signals = candidate_job_signals(job.requirements, cand.profile, cand.raw_text)
        retrieval = 100 * h.score / best
        rows.append({"cand": cand, "hit": h, "signals": signals, "retrieval": retrieval,
                     "pre": 0.3 * retrieval + 0.7 * signals["rule_score"]})
    rows.sort(key=lambda r: -r["pre"])

    # LLM stage for top-K, cache-aware and parallel
    llm = get_llm()
    top = rows[: settings.llm_rerank_top_k] if use_llm else []
    todo = []
    for r in top:
        cached = _cached(db, job, r["cand"], "job_to_candidate")
        if cached:
            r["assessment"] = cached.assessment
        else:
            todo.append(r)
    if todo:
        job_payload = _job_payload(job)

        def run(r):
            try:
                return llm.assess_candidate_for_job(job_payload, _candidate_text_for_llm(r["cand"]),
                                                    _profile_for_llm(r["cand"]), r["signals"]).model_dump()
            except LLMError as exc:
                log.warning("LLM assessment failed for candidate %s: %s", r["cand"].id, exc)
                return None

        with ThreadPoolExecutor(max_workers=LLM_WORKERS) as pool:
            for r, result in zip(todo, pool.map(run, todo)):
                if result is not None:
                    r["assessment"] = result
                    _store(db, job, r["cand"], "job_to_candidate", result, llm.name)
        db.commit()

    decisions = {d.candidate_id: d for d in db.execute(
        select(ShortlistDecision).where(ShortlistDecision.job_id == job.id)).scalars()}

    results = []
    for r in rows:
        cand, signals = r["cand"], r["signals"]
        assessment = r.get("assessment")
        if assessment:
            final = W_RETRIEVAL * r["retrieval"] + W_RULES * signals["rule_score"] + W_LLM * assessment["score"]
        else:
            final = r["pre"]
        company_fit = None
        if cand.user_id and cand.preferences:
            company_fit = job_preference_signals(cand.preferences, job.requirements, company.profile or {},
                                                 cand.profile, cand.raw_text)["preference_score"]
        if final < min_score:
            continue
        decision = decisions.get(cand.id)
        results.append({
            "candidate_id": cand.id,
            "display_name": f"Candidate #{cand.id}" if settings.anonymize_for_scoring else (cand.full_name or f"Candidate #{cand.id}"),
            "headline": _redact(cand, cand.profile.get("headline") or ""),
            "experience_years": cand.profile.get("total_experience_years"),
            "location": cand.profile.get("location"),
            "notice_period_days": cand.profile.get("notice_period_days"),
            "source": "platform" if cand.user_id else "uploaded",
            "final_score": round(final, 1),
            "retrieval_score": round(r["retrieval"], 1),
            "rule_score": signals["rule_score"],
            "llm_score": assessment["score"] if assessment else None,
            "company_fit_score": company_fit,  # how much the candidate wants this job (if they set preferences)
            "mutual_score": harmonic(final, company_fit) if company_fit is not None else None,
            "signals": signals,
            "assessment": assessment,
            "evidence_chunks": [{"section": c.section, "text": _redact(cand, c.text)[:300]} for c in r["hit"].chunks],
            "decision": decision.status if decision else None,
        })
    results.sort(key=lambda x: -x["final_score"])
    results = results[:limit]
    audit(db, "shortlist_generated", "job", job.id, {
        "llm": llm.name if use_llm else None,
        "anonymized": settings.anonymize_for_scoring,
        "results": [{"candidate_id": x["candidate_id"], "final": x["final_score"], "llm": x["llm_score"]}
                    for x in results],
    }, actor_user_id=actor_user_id)
    return results


# ---------------------------------------------------------------------------
# Candidate side: recommend jobs/companies for a candidate
# ---------------------------------------------------------------------------
def _open_job_ids(db: Session) -> set[int]:
    return set(db.execute(select(Job.id).where(Job.status == "ready", Job.is_open.is_(True))).scalars())


def recommend_jobs(db: Session, cand: Candidate, limit: int = 10, use_llm: bool = True,
                   actor_user_id: int | None = None) -> list[dict]:
    settings = get_settings()
    open_ids = _open_job_ids(db)
    if not open_ids:
        return []
    hits = vector_store.search_owners(db, "job", _candidate_query(cand), top_n=settings.retrieval_top_n,
                                      owner_ids=open_ids)
    if not hits:
        return []
    best = max(h.score for h in hits) or 1.0
    jobs = {j.id: j for j in db.execute(select(Job).where(Job.id.in_([h.owner_id for h in hits]))).scalars()}
    prefs = cand.preferences or {}

    rows = []
    for h in hits:
        job = jobs[h.owner_id]
        company = job.company
        pref_sig = job_preference_signals(prefs, job.requirements, company.profile or {}, cand.profile, cand.raw_text)
        fit_sig = candidate_job_signals(job.requirements, cand.profile, cand.raw_text)
        retrieval = 100 * h.score / best
        rows.append({"job": job, "hit": h, "pref": pref_sig, "fit": fit_sig, "retrieval": retrieval,
                     "pre": 0.3 * retrieval + 0.7 * pref_sig["rule_score"]})
    rows.sort(key=lambda r: -r["pre"])

    llm = get_llm()
    top = rows[: settings.llm_rerank_top_k] if use_llm else []
    todo = []
    for r in top:
        cached = _cached(db, r["job"], cand, "candidate_to_job")
        if cached:
            r["assessment"] = cached.assessment
        else:
            todo.append(r)
    if todo:
        payloads = [(r, _job_payload(r["job"]), _company_payload(r["job"].company)) for r in todo]

        def run(item):
            r, jp, cp = item
            try:
                return llm.assess_job_for_candidate(cand.profile, prefs, jp, cp, r["pref"]).model_dump()
            except LLMError as exc:
                log.warning("LLM job assessment failed for job %s: %s", r["job"].id, exc)
                return None

        with ThreadPoolExecutor(max_workers=LLM_WORKERS) as pool:
            for r, result in zip(todo, pool.map(run, payloads)):
                if result is not None:
                    r["assessment"] = result
                    _store(db, r["job"], cand, "candidate_to_job", result, llm.name)
        db.commit()

    results = []
    for r in rows:
        job, assessment = r["job"], r.get("assessment")
        if assessment:
            candidate_side = W_RETRIEVAL * r["retrieval"] + W_RULES * r["pref"]["rule_score"] + W_LLM * assessment["score"]
        else:
            candidate_side = r["pre"]
        # how the company would see this candidate (cached LLM score if a recruiter already ran it)
        company_cached = _cached(db, job, cand, "job_to_candidate")
        company_side = (0.5 * r["fit"]["rule_score"] + 0.5 * company_cached.llm_score) if company_cached \
            else r["fit"]["rule_score"]
        results.append({
            "job_id": job.id,
            "title": job.title,
            "company_id": job.company.id,
            "company": job.company.name,
            "location": job.requirements.get("location"),
            "remote_policy": job.requirements.get("remote_policy"),
            "salary_range": [job.requirements.get("salary_min"), job.requirements.get("salary_max"),
                             job.requirements.get("salary_currency")],
            "fit_for_you": round(candidate_side, 1),
            "your_fit_for_them": round(company_side, 1),
            "mutual_score": harmonic(candidate_side, company_side),
            "retrieval_score": round(r["retrieval"], 1),
            "preference_signals": r["pref"],
            "skills_you_have": r["fit"]["matched_required_skills"],
            "skills_to_learn": r["fit"]["missing_required_skills"],
            "assessment": assessment,
        })
    results.sort(key=lambda x: -x["mutual_score"])
    results = results[:limit]
    audit(db, "recommendations_generated", "candidate", cand.id,
          {"llm": llm.name if use_llm else None,
           "results": [{"job_id": x["job_id"], "mutual": x["mutual_score"]} for x in results]},
          actor_user_id=actor_user_id)
    return results


def skill_gap(db: Session, cand: Candidate, top_jobs: int = 25) -> dict:
    """Which skills would unlock the most relevant open roles for this candidate?"""
    recs = recommend_jobs(db, cand, limit=top_jobs, use_llm=False)
    jobs = [db.get(Job, r["job_id"]) for r in recs]
    gaps = skill_gap_summary([j.requirements for j in jobs], cand.profile, cand.raw_text)
    fully_qualified = [r["job_id"] for r in recs if not r["skills_to_learn"]]
    return {
        "jobs_considered": len(jobs),
        "jobs_fully_qualified": len(fully_qualified),
        "skills_to_learn": gaps[:15],
    }
