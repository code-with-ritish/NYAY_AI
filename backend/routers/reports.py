"""Practice Reports, Audit Logs, and Integration Status."""

from __future__ import annotations

from collections import Counter

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.config import settings
from backend.database import get_db
from backend.models import AuditLog, Case, Client, Document, LegalDraft, User
from backend.security import get_current_user, require_permission

router = APIRouter(prefix="/api/reports", tags=["Reports & Audit"])


@router.get("/practice")
def practice_report(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    wid = user.workspace_id
    cases = db.query(Case).filter(Case.workspace_id == wid).all()
    clients = db.query(Client).filter(Client.workspace_id == wid).all()
    docs = db.query(Document).filter(Document.workspace_id == wid).all()
    drafts = db.query(LegalDraft).filter(LegalDraft.workspace_id == wid).all()

    total_agreed = sum(float(c.total_fee_agreed or 0) for c in clients)
    total_paid = sum(float(c.fee_paid or 0) for c in clients)
    cat_counts = Counter(c.case_category for c in cases)
    doc_counts = Counter(d.category for d in docs)

    return {
        "summary": {
            "total_cases": len(cases),
            "disposed_cases": sum(1 for c in cases if c.case_status.lower() == "disposed"),
            "total_clients": len(clients),
            "total_documents": len(docs),
            "total_drafts": len(drafts),
            "approved_drafts": sum(1 for d in drafts if d.status == "approved_by_advocate"),
            "total_fee_agreed": round(total_agreed, 2),
            "total_fee_paid": round(total_paid, 2),
            "total_fee_outstanding": round(max(0.0, total_agreed - total_paid), 2),
        },
        "cases_by_category": [{"label": k, "value": v} for k, v in cat_counts.items()],
        "documents_by_category": [{"label": k, "value": v} for k, v in doc_counts.items()],
        "integrations_status": {
            "database_backend": "PostgreSQL" if settings.database_url.startswith("postgresql") else "SQLite (Local Zero-Config)",
            "openai_configured": bool(settings.openai_api_key),
            "gemini_configured": bool(settings.gemini_api_key),
            "ecourts_api_configured": bool(settings.ecourts_api_key and settings.ecourts_api_base_url),
            "india_kanoon_configured": bool(settings.india_kanoon_api_token),
            "smtp_configured": bool(settings.smtp_host),
            "twilio_configured": bool(settings.twilio_account_sid),
            "google_calendar_oauth_configured": bool(settings.google_calendar_client_id),
            "external_ai_training_allowed": settings.allow_external_ai_training,
        },
    }


@router.get("/audit-logs")
def get_audit_logs(
    user: User = Depends(require_permission("view_audit")),
    db: Session = Depends(get_db),
):
    logs = (
        db.query(AuditLog)
        .filter(AuditLog.workspace_id == user.workspace_id)
        .order_by(AuditLog.created_at.desc())
        .limit(100)
        .all()
    )
    return [
        {
            "id": l.id,
            "user_email": l.user_email,
            "action": l.action,
            "resource_type": l.resource_type,
            "resource_id": l.resource_id,
            "details": l.details,
            "ip_address": l.ip_address,
            "created_at": l.created_at.isoformat(),
        }
        for l in logs
    ]
