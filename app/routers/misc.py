"""Chat, insights, notifications and audit log."""
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.auth import get_current_user, require_candidate, require_company
from app.database import get_db
from app.models import AuditLog, Company, Job, Notification, User
from app.schemas import AuditOut, ChatIn, NotificationOut
from app.services import chat as chat_service
from app.services.insights import market_insights

router = APIRouter()


@router.post("/chat", tags=["chat"])
def chat(body: ChatIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """RAG assistant. Companies search the candidate pool; candidates research jobs and companies.
    Answers cite their sources as [n]."""
    if user.role == "company":
        return chat_service.company_chat(db, require_company(user, db), body.question)
    cand = require_candidate(user, db)
    return chat_service.candidate_chat(db, cand, body.question)


@router.get("/insights/market", tags=["insights"])
def insights(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Demand vs supply of skills, shortages, remote mix, salary midpoints."""
    return market_insights(db)


@router.get("/notifications", response_model=list[NotificationOut], tags=["notifications"])
def notifications(unread_only: bool = False, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    stmt = select(Notification).where(Notification.user_id == user.id)
    if unread_only:
        stmt = stmt.where(Notification.is_read.is_(False))
    return db.execute(stmt.order_by(Notification.id.desc()).limit(100)).scalars().all()


@router.post("/notifications/{notification_id}/read", status_code=204, tags=["notifications"])
def mark_read(notification_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    n = db.get(Notification, notification_id)
    if n is None or n.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Notification not found")
    n.is_read = True
    db.commit()


@router.get("/audit", response_model=list[AuditOut], tags=["audit"])
def audit_log(limit: int = Query(100, ge=1, le=500), company: Company = Depends(require_company),
              db: Session = Depends(get_db)):
    """Audit trail of AI scores and human decisions for your company (for bias audits / compliance)."""
    job_ids = list(db.execute(select(Job.id).where(Job.company_id == company.id)).scalars())
    stmt = select(AuditLog).where(or_(
        AuditLog.actor_user_id == company.user_id,
        (AuditLog.entity_type == "job") & AuditLog.entity_id.in_(job_ids),
    )).order_by(AuditLog.id.desc()).limit(limit)
    return db.execute(stmt).scalars().all()
