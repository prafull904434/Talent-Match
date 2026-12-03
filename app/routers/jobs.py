"""Jobs and company-side shortlisting."""
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import get_current_user, require_company
from app.database import get_db
from app.models import Candidate, Company, Job, ShortlistDecision, User
from app.routers.common import job_out
from app.schemas import DecisionIn, JobIn, JobOut, JobPatch
from app.services import matching, vector_store
from app.services.anonymizer import anonymize
from app.services.events import audit, notify
from app.services.ingestion import process_job
from app.services.llm import get_llm
from app.services.scoring import candidate_job_signals

router = APIRouter(prefix="/jobs", tags=["jobs"])


def _own_job(db: Session, job_id: int, company: Company, require_ready: bool = True) -> Job:
    job = db.get(Job, job_id)
    if job is None or job.company_id != company.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Job not found")
    if require_ready and job.status != "ready":
        raise HTTPException(status.HTTP_409_CONFLICT, f"Job not ready (status: {job.status})")
    return job


def _visible_candidate(db: Session, company: Company, candidate_id: int) -> Candidate:
    if candidate_id not in matching.visible_candidate_ids(db, company):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Candidate not found")
    return db.get(Candidate, candidate_id)


@router.post("", response_model=JobOut, status_code=202)
def create_job(body: JobIn, background: BackgroundTasks, company: Company = Depends(require_company),
               db: Session = Depends(get_db)):
    """Post a job. Requirements are extracted by the LLM in the background; poll GET /jobs/{id}."""
    job = Job(company_id=company.id, title=body.title, description=body.description, is_open=body.is_open)
    db.add(job)
    db.commit()
    background.add_task(process_job, job.id)
    return job_out(job)


@router.get("", response_model=list[JobOut])
def list_jobs(q: str | None = None, open_only: bool = True, limit: int = Query(50, ge=1, le=200),
              db: Session = Depends(get_db)):
    """Browse jobs. With `q`, jobs are ranked by hybrid semantic + keyword search."""
    stmt = select(Job).where(Job.status == "ready")
    if open_only:
        stmt = stmt.where(Job.is_open.is_(True))
    jobs = {j.id: j for j in db.execute(stmt).scalars()}
    if q:
        hits = vector_store.search_owners(db, "job", q, top_n=limit, owner_ids=set(jobs))
        return [job_out(jobs[h.owner_id]) for h in hits]
    return [job_out(j) for j in sorted(jobs.values(), key=lambda j: j.id, reverse=True)[:limit]]


@router.get("/mine", response_model=list[JobOut])
def my_jobs(company: Company = Depends(require_company), db: Session = Depends(get_db)):
    return [job_out(j) for j in db.execute(select(Job).where(Job.company_id == company.id)
                                           .order_by(Job.id.desc())).scalars()]


@router.get("/{job_id}", response_model=JobOut)
def get_job(job_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Job not found")
    return job_out(job)


@router.patch("/{job_id}", response_model=JobOut)
def update_job(job_id: int, body: JobPatch, background: BackgroundTasks,
               company: Company = Depends(require_company), db: Session = Depends(get_db)):
    job = _own_job(db, job_id, company, require_ready=False)
    if body.is_open is not None:
        job.is_open = body.is_open
    if body.title is not None or body.description is not None:
        job.title = body.title or job.title
        job.description = body.description or job.description
        job.status = "processing"
        job.content_version += 1  # invalidates cached LLM assessments
        background.add_task(process_job, job.id)
    db.commit()
    return job_out(job)


@router.get("/{job_id}/shortlist")
def shortlist(job_id: int, limit: int = Query(20, ge=1, le=100), min_score: float = Query(0, ge=0, le=100),
              use_llm: bool = True, company: Company = Depends(require_company), db: Session = Depends(get_db)):
    """Ranked candidates with scores, evidence, gaps and (if candidates set preferences) mutual fit.
    Only the top LLM_RERANK_TOP_K are scored by the LLM; results are cached per job/candidate version."""
    job = _own_job(db, job_id, company)
    results = matching.shortlist_for_job(db, job, company, limit=limit, min_score=min_score, use_llm=use_llm,
                                         actor_user_id=company.user_id)
    return {"job_id": job.id, "title": job.title, "requirements": job.requirements, "results": results,
            "note": "AI recommendations only. A person must review and decide (PUT .../decision)."}


@router.get("/{job_id}/candidates/{candidate_id}/assessment")
def assessment(job_id: int, candidate_id: int, company: Company = Depends(require_company),
               db: Session = Depends(get_db)):
    """Full explanation for one candidate: LLM assessment with evidence + rule signals."""
    job = _own_job(db, job_id, company)
    cand = _visible_candidate(db, company, candidate_id)
    result = matching.assess_pair(db, job, cand)
    audit(db, "assessment_viewed", "candidate", cand.id, {"job_id": job.id, "score": result["score"]},
          actor_user_id=company.user_id)
    return {"candidate_id": cand.id, "job_id": job.id, "assessment": result,
            "signals": candidate_job_signals(job.requirements, cand.profile, cand.raw_text)}


@router.get("/{job_id}/candidates/{candidate_id}/interview-questions")
def interview_questions(job_id: int, candidate_id: int, company: Company = Depends(require_company),
                        db: Session = Depends(get_db)):
    job = _own_job(db, job_id, company)
    cand = _visible_candidate(db, company, candidate_id)
    result = matching.assess_pair(db, job, cand)
    kit = get_llm().interview_kit({"title": job.title, **job.requirements},
                                  anonymize(cand.raw_text, cand.full_name), result)
    return kit.model_dump()


@router.get("/{job_id}/candidates/{candidate_id}/profile")
def candidate_profile(job_id: int, candidate_id: int, reveal_identity: bool = False,
                      company: Company = Depends(require_company), db: Session = Depends(get_db)):
    """Candidate details. Identity (name/contact) is hidden unless reveal_identity=true (audited) -
    reveal only after an anonymous first screen."""
    _own_job(db, job_id, company)
    cand = _visible_candidate(db, company, candidate_id)
    data = {"candidate_id": cand.id, "profile": cand.profile,
            "resume_text": cand.raw_text if reveal_identity else anonymize(cand.raw_text, cand.full_name)}
    if reveal_identity:
        data.update(full_name=cand.full_name, email=cand.email, phone=cand.phone)
        audit(db, "identity_revealed", "candidate", cand.id, {"job_id": job_id}, actor_user_id=company.user_id)
    return data


@router.put("/{job_id}/candidates/{candidate_id}/decision")
def decide(job_id: int, candidate_id: int, body: DecisionIn, company: Company = Depends(require_company),
           db: Session = Depends(get_db)):
    """Human-in-the-loop decision. Candidates on the platform are notified on shortlist/interview."""
    job = _own_job(db, job_id, company)
    cand = _visible_candidate(db, company, candidate_id)
    decision = db.execute(select(ShortlistDecision).where(
        ShortlistDecision.job_id == job.id, ShortlistDecision.candidate_id == cand.id)).scalar_one_or_none()
    if decision is None:
        decision = ShortlistDecision(job_id=job.id, candidate_id=cand.id, decided_by=company.user_id, status=body.status)
        db.add(decision)
    decision.status, decision.note, decision.decided_by = body.status, body.note, company.user_id
    db.commit()
    audit(db, "decision_made", "candidate", cand.id, {"job_id": job.id, "status": body.status, "note": body.note},
          actor_user_id=company.user_id)
    if cand.user_id and body.status in ("shortlisted", "interview"):
        notify(db, cand.user_id, "application_update",
               f"{company.name} {'shortlisted you' if body.status == 'shortlisted' else 'invited you to interview'} "
               f"for {job.title}", {"job_id": job.id, "status": body.status})
    return {"job_id": job.id, "candidate_id": cand.id, "status": decision.status}
