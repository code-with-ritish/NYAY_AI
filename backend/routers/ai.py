"""AI Legal Assistant endpoints (strictly workspace-isolated)."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import AIConversation, Case, Document, Hearing, User
from backend.schemas import AIQueryRequest
from backend.security import get_current_user
from backend.services.ai_assistant import answer_legal_query
from backend.services.audit_service import log_audit

router = APIRouter(prefix="/api/ai", tags=["AI Legal Assistant"])


@router.post("/ask")
async def ask_ai_assistant(
    req: AIQueryRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    case = None
    docs: list[Document] = []
    hearings: list[Hearing] = []

    if req.case_id:
        case = db.query(Case).filter(Case.id == req.case_id, Case.workspace_id == user.workspace_id).first()
        if not case:
            raise HTTPException(status_code=404, detail="Selected case not found in your workspace.")
        docs = db.query(Document).filter(Document.workspace_id == user.workspace_id, Document.case_id == case.id).all()
        hearings = (
            db.query(Hearing)
            .filter(Hearing.workspace_id == user.workspace_id, Hearing.case_id == case.id)
            .order_by(Hearing.hearing_date.desc())
            .all()
        )

    db.add(
        AIConversation(
            workspace_id=user.workspace_id,
            case_id=case.id if case else None,
            user_id=user.id,
            role="user",
            message_text=req.question,
        )
    )

    result = await answer_legal_query(
        question=req.question,
        case=case,
        docs=docs,
        hearings=hearings,
        language=req.language or getattr(user, "preferred_language", "en"),
    )

    db.add(
        AIConversation(
            workspace_id=user.workspace_id,
            case_id=case.id if case else None,
            user_id=user.id,
            role="assistant",
            message_text=result["answer_markdown"],
            structured_json=json.dumps(result),
        )
    )
    db.commit()

    log_audit(
        db,
        action="AI_ASSISTANT_QUERY",
        resource_type="ai_assistant",
        resource_id=case.id if case else None,
        workspace_id=user.workspace_id,
        user_id=user.id,
        user_email=user.email,
        details=f"Provider: {result['provider_mode']}",
        request=request,
    )
    return result


@router.get("/history")
def get_ai_history(
    case_id: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(AIConversation).filter(AIConversation.workspace_id == user.workspace_id)
    if case_id:
        q = q.filter(AIConversation.case_id == case_id)
    rows = q.order_by(AIConversation.created_at.asc()).limit(50).all()
    out = []
    for r in rows:
        structured = None
        if r.structured_json:
            try:
                structured = json.loads(r.structured_json)
            except Exception:
                structured = None
        out.append(
            {
                "id": r.id,
                "case_id": r.case_id,
                "role": r.role,
                "message_text": r.message_text,
                "structured": structured,
                "created_at": r.created_at.isoformat(),
            }
        )
    return out
