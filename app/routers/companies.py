"""Company side: profile, bulk resume upload, list sourced candidates."""
from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import require_company
from app.database import get_db
from app.models import Candidate, Company
from app.routers.common import read_upload_text
from app.schemas import CandidateOut, CompanyOut, CompanyProfileIn, UploadResult
from app.services.anonymizer import guess_contact_details
from app.services.events import audit
from app.services.ingestion import process_candidate, process_company

router = APIRouter(tags=["company"])
MAX_BULK_FILES = 100


@router.get("/companies/me", response_model=CompanyOut)
def get_my_company(company: Company = Depends(require_company)):
    return company


@router.put("/companies/me", response_model=CompanyOut, status_code=202)
def update_my_company(body: CompanyProfileIn, background: BackgroundTasks,
                      company: Company = Depends(require_company), db: Session = Depends(get_db)):
    """Describe your company (culture, tech stack, benefits). Indexed so candidates can research you."""
    if body.name:
        company.name = body.name
    company.description = body.description
    company.status = "processing"
    company.content_version += 1
    db.commit()
    background.add_task(process_company, company.id)
    return company


@router.post("/companies/me/resumes", response_model=list[UploadResult], status_code=202)
async def bulk_upload_resumes(background: BackgroundTasks, files: list[UploadFile] = File(...),
                              company: Company = Depends(require_company), db: Session = Depends(get_db)):
    """Upload many resumes at once (PDF/DOCX/TXT). They are private to your company."""
    if len(files) > MAX_BULK_FILES:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Max {MAX_BULK_FILES} files per request")
    results = []
    for f in files:
        try:
            text = await read_upload_text(f)
        except HTTPException as exc:
            results.append(UploadResult(candidate_id=0, filename=f.filename or "?", status="rejected",
                                        error=str(exc.detail)))
            continue
        contact = guess_contact_details(text)
        cand = Candidate(sourced_by_company_id=company.id, raw_text=text, filename=f.filename,
                         full_name=contact["full_name"], email=contact["email"], phone=contact["phone"],
                         status="processing")
        db.add(cand)
        db.commit()
        background.add_task(process_candidate, cand.id)
        results.append(UploadResult(candidate_id=cand.id, filename=f.filename or "?", status="processing"))
    audit(db, "bulk_resume_upload", "company", company.id,
          {"accepted": sum(r.status == "processing" for r in results), "rejected": sum(r.status == "rejected" for r in results)},
          actor_user_id=company.user_id)
    return results


@router.get("/companies/me/candidates", response_model=list[CandidateOut])
def my_uploaded_candidates(company: Company = Depends(require_company), db: Session = Depends(get_db)):
    return db.execute(select(Candidate).where(Candidate.sourced_by_company_id == company.id)
                      .order_by(Candidate.id.desc())).scalars().all()


@router.get("/companies")
def list_companies(db: Session = Depends(get_db)):
    companies = db.execute(select(Company).order_by(Company.name)).scalars().all()
    return [{"id": c.id, "name": c.name, "industry": (c.profile or {}).get("industry"),
             "size": (c.profile or {}).get("size"), "open_jobs": sum(j.is_open and j.status == "ready" for j in c.jobs)}
            for c in companies]


@router.get("/companies/{company_id}")
def get_company(company_id: int, db: Session = Depends(get_db)):
    c = db.get(Company, company_id)
    if c is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Company not found")
    return {"id": c.id, "name": c.name, "description": c.description, "profile": c.profile,
            "open_jobs": [{"id": j.id, "title": j.title} for j in c.jobs if j.is_open and j.status == "ready"]}
