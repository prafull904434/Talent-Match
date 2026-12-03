"""Role-aware RAG chat.

- Company users: the question is turned into a search plan (filters + semantic query), candidates are
  filtered, the best resume chunks are retrieved, and the LLM answers with citations.
- Candidate users: retrieves from open job descriptions and company profiles.
"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Candidate, Company, Job
from app.services import vector_store
from app.services.anonymizer import anonymize
from app.services.llm import get_llm
from app.services.matching import visible_candidate_ids
from app.services.scoring import _contains_place, candidate_skill_set
from app.services.taxonomy import normalize_skills

MAX_CONTEXT_CHUNKS = 8


def _filter_candidates(cands: list[Candidate], plan: dict) -> tuple[set[int], bool]:
    """Apply hard filters. Returns (ids, relaxed) - skills are relaxed to >=50% if nothing matches."""

    def passes(c: Candidate, skill_ratio: float) -> bool:
        p = c.profile
        exp = p.get("total_experience_years") or 0
        if plan.get("min_experience_years") is not None and exp < plan["min_experience_years"]:
            return False
        if plan.get("max_experience_years") is not None and exp > plan["max_experience_years"]:
            return False
        if plan.get("location") and not _contains_place(p.get("location"), plan["location"]):
            return False
        notice = plan.get("max_notice_period_days")
        if notice is not None and p.get("notice_period_days") is not None and p["notice_period_days"] > notice:
            return False
        req = normalize_skills(plan.get("required_skills", []))
        if req:
            have = candidate_skill_set(p, c.raw_text)
            if sum(s in have for s in req) / len(req) < skill_ratio:
                return False
        return True

    strict = {c.id for c in cands if passes(c, 1.0)}
    if strict:
        return strict, False
    return {c.id for c in cands if passes(c, 0.5)}, True


def company_chat(db: Session, company: Company, question: str) -> dict:
    llm = get_llm()
    plan = llm.plan_candidate_search(question).model_dump()
    visible = visible_candidate_ids(db, company)
    cands = list(db.execute(select(Candidate).where(Candidate.id.in_(visible))).scalars()) if visible else []
    ids, relaxed = _filter_candidates(cands, plan)
    by_id = {c.id: c for c in cands}

    contexts, sources = [], []
    if ids:
        hits = vector_store.search_chunks(db, "candidate", plan["semantic_query"] or question,
                                          top_n=MAX_CONTEXT_CHUNKS, owner_ids=ids)
        anon = get_settings().anonymize_for_scoring
        for h in hits:
            cand = by_id[h.owner_id]
            ref = f"{len(contexts) + 1}"
            p = cand.profile
            text = anonymize(h.text, cand.full_name) if anon else h.text
            contexts.append((ref, f"Candidate #{cand.id} | {p.get('total_experience_years')} yrs | "
                                  f"{p.get('location') or '-'} | notice {p.get('notice_period_days')} days | "
                                  f"section: {h.section}\n{text}"))
            sources.append({"ref": ref, "type": "candidate", "id": cand.id, "section": h.section,
                            "snippet": text[:200], "score": round(h.score, 3)})
    own_jobs = set(db.execute(select(Job.id).where(Job.company_id == company.id)).scalars())
    if own_jobs:
        for h in vector_store.search_chunks(db, "job", question, top_n=2, owner_ids=own_jobs):
            ref = f"{len(contexts) + 1}"
            contexts.append((ref, f"Your job #{h.owner_id} ({h.section})\n{h.text}"))
            sources.append({"ref": ref, "type": "job", "id": h.owner_id, "section": h.section,
                            "snippet": h.text[:200], "score": round(h.score, 3)})

    answer = llm.answer(question, "company", contexts)
    return {
        "answer": answer,
        "search_plan": plan,
        "filters_relaxed": relaxed,
        "matching_candidate_ids": sorted(ids)[:50],
        "sources": sources,
    }


def candidate_chat(db: Session, cand: Candidate, question: str) -> dict:
    llm = get_llm()
    open_jobs = set(db.execute(select(Job.id).where(Job.status == "ready", Job.is_open.is_(True))).scalars())
    contexts, sources = [], []
    job_hits = vector_store.search_chunks(db, "job", question, top_n=5, owner_ids=open_jobs) if open_jobs else []
    company_hits = vector_store.search_chunks(db, "company", question, top_n=3)
    jobs = {j.id: j for j in db.execute(select(Job).where(Job.id.in_([h.owner_id for h in job_hits]))).scalars()}
    companies = {c.id: c for c in db.execute(
        select(Company).where(Company.id.in_([h.owner_id for h in company_hits]))).scalars()}

    for h in job_hits:
        job = jobs[h.owner_id]
        ref = f"{len(contexts) + 1}"
        contexts.append((ref, f"Job #{job.id}: {job.title} at {job.company.name} ({h.section})\n{h.text}"))
        sources.append({"ref": ref, "type": "job", "id": job.id, "title": job.title, "company": job.company.name,
                        "section": h.section, "snippet": h.text[:200], "score": round(h.score, 3)})
    for h in company_hits:
        company = companies[h.owner_id]
        ref = f"{len(contexts) + 1}"
        contexts.append((ref, f"Company: {company.name} ({h.section})\n{h.text}"))
        sources.append({"ref": ref, "type": "company", "id": company.id, "company": company.name,
                        "section": h.section, "snippet": h.text[:200], "score": round(h.score, 3)})

    p = cand.profile or {}
    question_with_profile = (f"{question}\n\n(About me: {p.get('headline', '')}; skills: "
                             f"{', '.join(p.get('skills', [])[:20])}; preferences: {cand.preferences or {}})")
    return {"answer": llm.answer(question_with_profile, "candidate", contexts), "sources": sources}
