"""Audit logging and DPDP Act 2023 compliance helpers."""

from __future__ import annotations

from fastapi import Request
from sqlalchemy.orm import Session

from backend.models import AuditLog


def log_audit(
    db: Session,
    *,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    workspace_id: str | None = None,
    user_id: str | None = None,
    user_email: str | None = None,
    details: str | None = None,
    request: Request | None = None,
) -> None:
    """Record an immutable audit log entry for security and DPDP compliance."""
    ip_addr = None
    if request and request.client:
        ip_addr = request.client.host
    entry = AuditLog(
        workspace_id=workspace_id,
        user_id=user_id,
        user_email=user_email,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        details=details,
        ip_address=ip_addr,
    )
    db.add(entry)
    db.commit()
