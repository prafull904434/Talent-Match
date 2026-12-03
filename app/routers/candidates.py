"""Candidate side: upload resume, set preferences, get company/job recommendations."""
from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.auth import require_candidate
from app.database import get_db
from app.models import Candidate, Company, Job, MatchResult, Notification, ShortlistDecision
from app.routers.common import read_upload_text
from app.schemas import CandidateOut, CompareIn, PreferencesIn
from app.services import matching, vector_store
from app.services.anonymizer import guess_contact_details
from app.services.events import audit
from app.services.ingestion import process_candidate
from app.services.llm import get_llm

router = APIRouter(prefix="/candidates/me", tags=["candidate"])


def _require_ready(cand: Candidate) -> None:
    if cand.status != "ready":
        raise HTTPException(status.HTTP_409_CONFLICT,
                            f"Resume not ready (status: {cand.status}). Upload a resume and wait for processing.")


@router.get("", response_model=CandidateOut)
def get_me(cand: Candidate = Depends(require_candidate)):
    return cand


@router.post("/resume", response_model=CandidateOut, status_code=202)
async def upload_resume(background: BackgroundTasks, file: UploadFile = File(...),
                        cand: Candidate = Depends(require_candidate), db: Session = Depends(get_db)):
    """Upload or replace your resume (PDF/DOCX/TXT). Processing (extraction + indexing) runs in the background;
    poll GET /candidates/me until status is `ready`."""
    text = await read_upload_text(file)
    contact = guess_contact_details(text)
    cand.raw_text, cand.filename = text, file.filename
    cand.phone = contact["phone"] or cand.phone
    cand.status, cand.error = "processing", None
    cand.content_version += 1
    db.commit()
    background.add_task(process_candidate, cand.id)
    return cand


@router.put("/preferences", response_model=CandidateOut)
def set_preferences(body: PreferencesIn, cand: Candidate = Depends(require_candidate), db: Session = Depends(get_db)):
    """What you want from a company. Used for 'fit for you' and mutual scores."""
    cand.preferences = body.model_dump()
    cand.content_version += 1
    db.commit()
    return cand


@router.get("/recommendations")
def recommendations(limit: int = Query(10, ge=1, le=50), use_llm: bool = True,
                    cand: Candidate = Depends(require_candidate), db: Session = Depends(get_db)):
    """Jobs ranked by mutual fit: how well each job fits you AND how well you fit it."""
    _require_ready(cand)
    return {"results": matching.recommend_jobs(db, cand, limit=limit, use_llm=use_llm,
                                               actor_user_id=cand.user_id)}


@router.get("/skill-gap")
def skill_gap(cand: Candidate = Depends(require_candidate), db: Session = Depends(get_db)):
    """Skills to learn that would unlock the most relevant open roles."""
    _require_ready(cand)
    return matching.skill_gap(db, cand)


@router.post("/tailor/{job_id}")
def tailor_resume(job_id: int, cand: Candidate = Depends(require_candidate), db: Session = Depends(get_db)):
    """Honest resume tailoring suggestions for one job."""
    _require_ready(cand)
    job = db.get(Job, job_id)
    if job is None or job.status != "ready":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Job not found")
    plan = get_llm().tailor_resume({"title": job.title, **job.requirements}, cand.raw_text)
    return plan.model_dump()


@router.post("/compare-companies")
def compare_companies(body: CompareIn, cand: Candidate = Depends(require_candidate), db: Session = Depends(get_db)):
    _require_ready(cand)
    companies = [db.get(Company, cid) for cid in body.company_ids]
    if any(c is None for c in companies):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Company not found")
    payload = []
    for c in companies:
        open_jobs = [j.title for j in c.jobs if j.is_open and j.status == "ready"][:10]
        payload.append({"name": c.name, **(c.profile or {}), "open_roles": open_jobs})
    return get_llm().compare_companies(cand.profile, cand.preferences or {}, payload).model_dump()


@router.delete("", status_code=204)
def delete_my_data(cand: Candidate = Depends(require_candidate), db: Session = Depends(get_db)):
    """Right to erasure: removes resume text, extracted profile, embeddings and match history."""
    vector_store.delete_document(db, "candidate", cand.id)
    db.query(MatchResult).filter(MatchResult.candidate_id == cand.id).delete()
    db.query(ShortlistDecision).filter(ShortlistDecision.candidate_id == cand.id).delete()
    db.query(Notification).filter(Notification.user_id == cand.user_id).delete()
    cand.raw_text, cand.profile, cand.preferences, cand.filename, cand.phone = "", {}, {}, None, None
    cand.status = "no_resume"
    cand.content_version += 1
    db.commit()
    audit(db, "candidate_data_erased", "candidate", cand.id, actor_user_id=cand.user_id)
