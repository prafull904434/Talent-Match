"""Ingestion pipeline: raw text -> LLM structured extraction -> chunk + embed -> index -> notify matches.

Each function opens its own DB session so it can run as a FastAPI background task.
(For high volume, move these calls to a Celery/RQ worker; the functions don't need to change.)
"""
import logging

from sqlalchemy import select

from app.database import SessionLocal
from app.models import Candidate, Company, Job, User
from app.services import vector_store
from app.services.events import audit, notify
from app.services.llm import LLMError, get_llm
from app.services.scoring import candidate_job_signals
from app.services.taxonomy import normalize_skills

log = logging.getLogger(__name__)
NOTIFY_THRESHOLD = 70.0


def _profile_chunk(profile: dict) -> str:
    return (f"{profile.get('headline', '')}\n{profile.get('summary', '')}\n"
            f"Skills: {', '.join(profile.get('skills', []))}\n"
            f"Experience: {profile.get('total_experience_years', 0)} years; "
            f"Domains: {', '.join(profile.get('domains', []))}; Location: {profile.get('location') or '-'}")


def _job_chunk(job: Job, req: dict) -> str:
    return (f"{job.title} ({req.get('seniority', '')})\n{req.get('summary', '')}\n"
            f"Required: {', '.join(req.get('required_skills', []))}\n"
            f"Nice to have: {', '.join(req.get('nice_to_have_skills', []))}\n"
            f"Location: {req.get('location') or '-'} ({req.get('remote_policy', '')})")


def _company_chunk(company: Company, prof: dict) -> str:
    return (f"{company.name}: {prof.get('summary', '')}\nIndustry: {prof.get('industry', '')}; "
            f"Size: {prof.get('size', '')}; Remote: {prof.get('remote_policy', '')}\n"
            f"Tech stack: {', '.join(prof.get('tech_stack', []))}\nCulture: {', '.join(prof.get('culture', []))}\n"
            f"Benefits: {', '.join(prof.get('benefits', []))}\nLocations: {', '.join(prof.get('locations', []))}")


def process_candidate(candidate_id: int) -> None:
    db = SessionLocal()
    try:
        cand = db.get(Candidate, candidate_id)
        if cand is None:
            return
        try:
            profile = get_llm().extract_resume(cand.raw_text).model_dump()
        except LLMError as exc:
            cand.status, cand.error = "failed", str(exc)
            db.commit()
            return
        profile["skills"] = normalize_skills(profile.get("skills", []))
        cand.profile = profile
        vector_store.index_document(db, "candidate", cand.id, cand.raw_text,
                                    extra_chunks=[("profile", _profile_chunk(profile))])
        cand.status, cand.error = "ready", None
        db.commit()
        audit(db, "candidate_indexed", "candidate", cand.id,
              {"skills": profile["skills"], "llm": get_llm().name})
        if cand.user_id:
            _notify_candidate_of_matching_jobs(db, cand)
    except Exception as exc:  # noqa: BLE001 - mark as failed rather than crash the worker
        log.exception("candidate %s processing failed", candidate_id)
        db.rollback()
        cand = db.get(Candidate, candidate_id)
        if cand:
            cand.status, cand.error = "failed", f"{type(exc).__name__}: {exc}"
            db.commit()
    finally:
        db.close()


def process_job(job_id: int) -> None:
    db = SessionLocal()
    try:
        job = db.get(Job, job_id)
        if job is None:
            return
        try:
            req = get_llm().extract_job(job.title, job.description).model_dump()
        except LLMError as exc:
            job.status, job.error = "failed", str(exc)
            db.commit()
            return
        req["required_skills"] = normalize_skills(req.get("required_skills", []))
        req["nice_to_have_skills"] = [s for s in normalize_skills(req.get("nice_to_have_skills", []))
                                      if s not in req["required_skills"]]
        job.requirements = req
        vector_store.index_document(db, "job", job.id, f"{job.title}\n\n{job.description}",
                                    extra_chunks=[("requirements", _job_chunk(job, req))])
        job.status, job.error = "ready", None
        db.commit()
        audit(db, "job_indexed", "job", job.id, {"requirements": req, "llm": get_llm().name})
        _notify_on_new_job(db, job)
    except Exception as exc:  # noqa: BLE001
        log.exception("job %s processing failed", job_id)
        db.rollback()
        job = db.get(Job, job_id)
        if job:
            job.status, job.error = "failed", f"{type(exc).__name__}: {exc}"
            db.commit()
    finally:
        db.close()


def process_company(company_id: int) -> None:
    db = SessionLocal()
    try:
        company = db.get(Company, company_id)
        if company is None or not company.description.strip():
            return
        try:
            prof = get_llm().extract_company(company.name, company.description).model_dump()
        except LLMError as exc:
            company.status = "failed"
            db.commit()
            log.warning("company %s extraction failed: %s", company_id, exc)
            return
        prof["tech_stack"] = normalize_skills(prof.get("tech_stack", []))
        company.profile = prof
        vector_store.index_document(db, "company", company.id, company.description,
                                    extra_chunks=[("profile", _company_chunk(company, prof))])
        company.status = "ready"
        db.commit()
    except Exception:  # noqa: BLE001
        log.exception("company %s processing failed", company_id)
        db.rollback()
    finally:
        db.close()


# --- smart notifications (rule-based, no LLM cost) ---------------------------
def _notify_on_new_job(db, job: Job) -> None:
    candidates = db.execute(
        select(Candidate).where(Candidate.status == "ready", Candidate.user_id.is_not(None))
    ).scalars().all()
    strong = 0
    for cand in candidates:
        sig = candidate_job_signals(job.requirements, cand.profile, cand.raw_text)
        if sig["rule_score"] >= NOTIFY_THRESHOLD:
            strong += 1
            notify(db, cand.user_id, "job_match",
                   f"New job matches your profile: {job.title} at {job.company.name}",
                   {"job_id": job.id, "rule_score": sig["rule_score"]}, commit=False)
    company_user = db.get(User, job.company.user_id)
    if company_user:
        notify(db, company_user.id, "candidates_available",
               f"{strong} strong candidates on the platform already match '{job.title}'",
               {"job_id": job.id, "count": strong}, commit=False)
    db.commit()


def _notify_candidate_of_matching_jobs(db, cand: Candidate) -> None:
    jobs = db.execute(select(Job).where(Job.status == "ready", Job.is_open.is_(True))).scalars().all()
    matches = [j.id for j in jobs
               if candidate_job_signals(j.requirements, cand.profile, cand.raw_text)["rule_score"] >= NOTIFY_THRESHOLD]
    if matches:
        notify(db, cand.user_id, "job_match", f"{len(matches)} open jobs match your resume",
               {"job_ids": matches[:20]})
