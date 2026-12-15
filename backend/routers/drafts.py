"""AI Legal Document Generator, Advocate Approval Workflow, and DOCX/PDF Export."""

from __future__ import annotations

import re
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import Case, Client, LegalDraft, User, Workspace
from backend.schemas import DraftGenerateRequest, DraftUpdateRequest
from backend.security import ROLE_PERMISSIONS, get_current_user, require_permission
from backend.services.audit_service import log_audit
from backend.services.draft_generator import (
    DRAFT_TEMPLATES,
    export_draft_to_docx,
    export_draft_to_pdf,
    generate_draft_content,
)

router = APIRouter(prefix="/api/drafts", tags=["Drafts"])


def _serialize_draft(d: LegalDraft) -> dict:
    return {
        "id": d.id,
        "case_id": d.case_id,
        "template_type": d.template_type,
        "template_label": DRAFT_TEMPLATES.get(d.template_type, d.template_type),
        "title": d.title,
        "content_markdown": d.content_markdown,
        "status": d.status,
        "approved_by": d.approved_by,
        "approved_at": d.approved_at.isoformat() if d.approved_at else None,
        "created_at": d.created_at.isoformat() if d.created_at else None,
        "updated_at": d.updated_at.isoformat() if d.updated_at else None,
    }


@router.get("/templates")
def list_templates(user: User = Depends(get_current_user)):
    return [{"key": k, "label": v} for k, v in DRAFT_TEMPLATES.items()]


@router.get("")
def list_drafts(case_id: str | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(LegalDraft).filter(LegalDraft.workspace_id == user.workspace_id)
    if case_id:
        q = q.filter(LegalDraft.case_id == case_id)
    drafts = q.order_by(LegalDraft.updated_at.desc()).all()
    return [_serialize_draft(d) for d in drafts]


@router.post("/generate", status_code=status.HTTP_201_CREATED)
def generate_draft(
    req: DraftGenerateRequest,
    request: Request,
    user: User = Depends(require_permission("write")),
    db: Session = Depends(get_db),
):
    if req.template_type not in DRAFT_TEMPLATES:
        raise HTTPException(status_code=400, detail="Unsupported template type.")
    case = None
    client = None
    if req.case_id:
        case = db.query(Case).filter(Case.id == req.case_id, Case.workspace_id == user.workspace_id).first()
        if not case:
            raise HTTPException(status_code=404, detail="Case not found in your workspace.")
        if case.client_id:
            client = db.query(Client).filter(Client.id == case.client_id, Client.workspace_id == user.workspace_id).first()
    ws = db.query(Workspace).filter(Workspace.id == user.workspace_id).first()

    title, body = generate_draft_content(
        template_type=req.template_type,
        case=case,
        client=client,
        user=user,
        workspace=ws,
        custom_instructions=req.custom_instructions,
        language=req.language or getattr(user, "preferred_language", "en"),
    )
    draft = LegalDraft(
        workspace_id=user.workspace_id,
        case_id=case.id if case else None,
        template_type=req.template_type,
        title=req.title or title,
        content_markdown=body,
        status="draft_pending_review",
        created_by=user.id,
    )
    db.add(draft)
    db.commit()
    log_audit(db, action="GENERATE_DRAFT", resource_type="legal_draft", resource_id=draft.id, workspace_id=user.workspace_id, user_id=user.id, user_email=user.email, details=req.template_type, request=request)
    return _serialize_draft(draft)


@router.put("/{draft_id}")
def update_draft(
    draft_id: str,
    req: DraftUpdateRequest,
    request: Request,
    user: User = Depends(require_permission("write")),
    db: Session = Depends(get_db),
):
    draft = db.query(LegalDraft).filter(LegalDraft.id == draft_id, LegalDraft.workspace_id == user.workspace_id).first()
    if not draft:
        raise HTTPException(status_code=404, detail="Draft not found.")
    if req.title is not None:
        draft.title = req.title
    if req.content_markdown is not None:
        draft.content_markdown = req.content_markdown
        # Any content edit resets approval until advocate explicitly re-approves
        if req.approve is not True:
            draft.status = "draft_pending_review"
            draft.approved_by = None
            draft.approved_at = None
    if req.approve is True:
        if "approve_draft" not in ROLE_PERMISSIONS.get(user.role, set()):
            raise HTTPException(status_code=403, detail="Only Advocates, Associates, or Admins may approve drafts.")
        draft.status = "approved_by_advocate"
        draft.approved_by = user.id
        draft.approved_at = datetime.now(timezone.utc)
    elif req.approve is False:
        draft.status = "draft_pending_review"
        draft.approved_by = None
        draft.approved_at = None
    db.commit()
    log_audit(db, action="UPDATE_DRAFT", resource_type="legal_draft", resource_id=draft.id, workspace_id=user.workspace_id, user_id=user.id, user_email=user.email, details=f"Status: {draft.status}", request=request)
    return _serialize_draft(draft)


@router.get("/{draft_id}/export/{fmt}")
def export_draft(
    draft_id: str,
    fmt: str,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    draft = db.query(LegalDraft).filter(LegalDraft.id == draft_id, LegalDraft.workspace_id == user.workspace_id).first()
    if not draft:
        raise HTTPException(status_code=404, detail="Draft not found.")
    safe_base = re.sub(r"[^A-Za-z0-9_-]+", "_", draft.title)[:50].strip("_") or "nyayai_draft"
    fmt_low = fmt.lower()
    if fmt_low == "docx":
        raw = export_draft_to_docx(draft.title, draft.content_markdown)
        media = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    elif fmt_low == "pdf":
        raw = export_draft_to_pdf(draft.title, draft.content_markdown)
        media = "application/pdf"
    else:
        raise HTTPException(status_code=400, detail="Export format must be 'docx' or 'pdf'.")
    log_audit(db, action="EXPORT_DRAFT", resource_type="legal_draft", resource_id=draft.id, workspace_id=user.workspace_id, user_id=user.id, user_email=user.email, details=f"Exported {fmt_low}", request=request)
    return Response(
        content=raw,
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="{safe_base}.{fmt_low}"'},
    )


@router.delete("/{draft_id}")
def delete_draft(
    draft_id: str,
    user: User = Depends(require_permission("delete")),
    db: Session = Depends(get_db),
):
    draft = db.query(LegalDraft).filter(LegalDraft.id == draft_id, LegalDraft.workspace_id == user.workspace_id).first()
    if not draft:
        raise HTTPException(status_code=404, detail="Draft not found.")
    db.delete(draft)
    db.commit()
    return {"message": "Draft deleted."}
