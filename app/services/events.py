"""Audit logging and in-app notifications."""
from sqlalchemy.orm import Session

from app.models import AuditLog, Notification


def audit(db: Session, action: str, entity_type: str, entity_id: int | None,
          details: dict | None = None, actor_user_id: int | None = None, commit: bool = True) -> None:
    db.add(AuditLog(actor_user_id=actor_user_id, action=action, entity_type=entity_type,
                    entity_id=entity_id, details=details or {}))
    if commit:
        db.commit()


def notify(db: Session, user_id: int, kind: str, message: str, payload: dict | None = None,
           commit: bool = True) -> None:
    db.add(Notification(user_id=user_id, kind=kind, message=message, payload=payload or {}))
    if commit:
        db.commit()
