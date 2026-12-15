"""Document Management: upload, case-wise organization, OCR/entity extraction, preview, download, AI summary."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import Case, Document, User
from backend.schemas import DocumentNoteUpdate
from backend.security import get_current_user, require_permission
from backend.services.audit_service import log_audit
from backend.services.document_service import (
    extract_legal_entities,
    extract_text_and_ocr,
    save_uploaded_file,
    summarize_document_text,
)

router = APIRouter(prefix="/api/documents", tags=["Documents"])


def _get_owned_doc(db: Session, workspace_id: str, doc_id: str) -> Document:
    doc = db.query(Document).filter(Document.id == doc_id, Document.workspace_id == workspace_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found in your workspace.")
    return doc


def _serialize_doc(d: Document, case_map: dict[str, Case] | None = None) -> dict:
    entities = {}
    if d.extracted_entities_json:
        try:
            entities = json.loads(d.extracted_entities_json)
        except Exception:
            entities = {}
    linked_case = case_map.get(d.case_id) if (case_map and d.case_id) else None
    return {
        "id": d.id,
        "case_id": d.case_id,
        "case_number": linked_case.case_number if linked_case else None,
        "case_title": linked_case.case_title if linked_case else None,
        "client_id": d.client_id,
        "filename": d.filename,
        "mime_type": d.mime_type,
        "file_size_bytes": d.file_size_bytes,
        "sha256_checksum": d.sha256_checksum,
        "category": d.category,
        "notes": d.notes,
        "extracted_text": d.extracted_text,
        "extracted_entities": entities,
        "ai_summary": d.ai_summary,
        "created_at": d.created_at.isoformat() if d.created_at else None,
    }


@router.get("")
def list_documents(
    case_id: str | None = None,
    category: str | None = None,
    search: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Document).filter(Document.workspace_id == user.workspace_id)
    if case_id:
        q = q.filter(Document.case_id == case_id)
    if category and category != "All":
        q = q.filter(Document.category == category)
    docs = q.order_by(Document.created_at.desc()).all()
    if search:
        s = search.lower().strip()
        docs = [
            d for d in docs
            if s in (d.filename or "").lower()
            or s in (d.category or "").lower()
            or s in (d.notes or "").lower()
            or s in (d.extracted_text or "").lower()
            or s in (d.ai_summary or "").lower()
        ]
    case_map = {c.id: c for c in db.query(Case).filter(Case.workspace_id == user.workspace_id).all()}
    return [_serialize_doc(d, case_map) for d in docs]


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_document(
    request: Request,
    file: UploadFile = File(...),
    category: str = Form("Other"),
    case_id: str | None = Form(None),
    client_id: str | None = Form(None),
    notes: str | None = Form(None),
    ocr_language: str | None = Form(None),
    user: User = Depends(require_permission("write")),
    db: Session = Depends(get_db),
):
    if case_id:
        case = db.query(Case).filter(Case.id == case_id, Case.workspace_id == user.workspace_id).first()
        if not case:
            raise HTTPException(status_code=404, detail="Target case not found in your workspace.")
        if not client_id and case.client_id:
            client_id = case.client_id

    raw_bytes = await file.read()
    try:
        stored_path, checksum, size = save_uploaded_file(user.workspace_id, file.filename or "document.bin", raw_bytes)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    text, _method = extract_text_and_ocr(
        stored_path,
        file.content_type,
        language=ocr_language or getattr(user, "preferred_language", "en"),
    )
    entities = extract_legal_entities(text)
    summary = summarize_document_text(file.filename or "document", category, text, entities)

    doc = Document(
        workspace_id=user.workspace_id,
        case_id=case_id or None,
        client_id=client_id or None,
        filename=file.filename or stored_path.name,
        stored_path=str(stored_path),
        mime_type=file.content_type,
        file_size_bytes=size,
        sha256_checksum=checksum,
        category=category,
        notes=notes,
        extracted_text=text,
        extracted_entities_json=json.dumps(entities),
        ai_summary=summary,
        uploaded_by=user.id,
    )
    db.add(doc)
    db.commit()
    log_audit(db, action="UPLOAD_DOCUMENT", resource_type="document", resource_id=doc.id, workspace_id=user.workspace_id, user_id=user.id, user_email=user.email, details=f"Uploaded {doc.filename} ({category})", request=request)
    return _serialize_doc(doc)


@router.get("/{doc_id}/preview")
def preview_document(doc_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    doc = _get_owned_doc(db, user.workspace_id, doc_id)
    path = Path(doc.stored_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Stored file missing on disk.")
    return FileResponse(
        path=path,
        media_type=doc.mime_type or "application/octet-stream",
        headers={"Content-Disposition": f'inline; filename="{doc.filename}"'},
    )


@router.get("/{doc_id}/download")
def download_document(doc_id: str, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    doc = _get_owned_doc(db, user.workspace_id, doc_id)
    path = Path(doc.stored_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Stored file missing on disk.")
    log_audit(db, action="DOWNLOAD_DOCUMENT", resource_type="document", resource_id=doc.id, workspace_id=user.workspace_id, user_id=user.id, user_email=user.email, request=request)
    return FileResponse(path=path, media_type=doc.mime_type or "application/octet-stream", filename=doc.filename)


@router.put("/{doc_id}")
def update_document_meta(
    doc_id: str,
    req: DocumentNoteUpdate,
    user: User = Depends(require_permission("write")),
    db: Session = Depends(get_db),
):
    doc = _get_owned_doc(db, user.workspace_id, doc_id)
    if req.category is not None:
        doc.category = req.category
    if req.notes is not None:
        doc.notes = req.notes
    db.commit()
    return _serialize_doc(doc)


@router.delete("/{doc_id}")
def delete_document(
    doc_id: str,
    request: Request,
    user: User = Depends(require_permission("delete")),
    db: Session = Depends(get_db),
):
    doc = _get_owned_doc(db, user.workspace_id, doc_id)
    path = Path(doc.stored_path)
    if path.exists():
        path.unlink(missing_ok=True)
    db.delete(doc)
    db.commit()
    log_audit(db, action="DELETE_DOCUMENT", resource_type="document", resource_id=doc_id, workspace_id=user.workspace_id, user_id=user.id, user_email=user.email, request=request)
    return {"message": "Document deleted."}
