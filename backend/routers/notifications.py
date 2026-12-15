"""Notification Center endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import Notification, User
from backend.security import get_current_user
from backend.services.calendar_service import run_reminder_notification_sweep

router = APIRouter(prefix="/api/notifications", tags=["Notifications"])


@router.get("")
def list_notifications(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    run_reminder_notification_sweep(db, user.workspace_id)
    rows = (
        db.query(Notification)
        .filter(Notification.workspace_id == user.workspace_id)
        .order_by(Notification.created_at.desc())
        .limit(40)
        .all()
    )
    return [
        {
            "id": n.id,
            "case_id": n.case_id,
            "category": n.category,
            "title": n.title,
            "message": n.message,
            "is_read": n.is_read,
            "channel": n.channel,
            "created_at": n.created_at.isoformat(),
        }
        for n in rows
    ]


@router.patch("/{notif_id}/read")
def mark_read(notif_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    n = db.query(Notification).filter(Notification.id == notif_id, Notification.workspace_id == user.workspace_id).first()
    if n:
        n.is_read = True
        db.commit()
    return {"ok": True}


@router.post("/mark-all-read")
def mark_all_read(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.query(Notification).filter(
        Notification.workspace_id == user.workspace_id,
        Notification.is_read.is_(False),
    ).update({"is_read": True})
    db.commit()
    return {"ok": True}
