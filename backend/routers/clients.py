"""Client Management with encrypted sensitive ID/notes and fee tracking."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import Case, Client, ClientMeeting, Document, User
from backend.schemas import ClientCreateUpdate, ClientMeetingCreate
from backend.security import (
    decrypt_sensitive,
    encrypt_sensitive,
    get_current_user,
    mask_identifier,
    require_permission,
)
from backend.services.audit_service import log_audit

router = APIRouter(prefix="/api/clients", tags=["Clients"])


def _get_owned_client(db: Session, workspace_id: str, client_id: str) -> Client:
    cl = db.query(Client).filter(Client.id == client_id, Client.workspace_id == workspace_id).first()
    if not cl:
        raise HTTPException(status_code=404, detail="Client not found in your workspace.")
    return cl


def _serialize_client(cl: Client, *, reveal_sensitive: bool = False) -> dict:
    raw_id = decrypt_sensitive(cl.encrypted_id_details)
    raw_notes = decrypt_sensitive(cl.encrypted_notes)
    outstanding = max(0.0, float(cl.total_fee_agreed or 0.0) - float(cl.fee_paid or 0.0))
    return {
        "id": cl.id,
        "full_name": cl.full_name,
        "mobile": cl.mobile,
        "email": cl.email,
        "address": cl.address,
        "id_type": cl.id_type,
        "id_number": raw_id if reveal_sensitive else mask_identifier(raw_id),
        "notes": raw_notes,
        "total_fee_agreed": float(cl.total_fee_agreed or 0.0),
        "fee_paid": float(cl.fee_paid or 0.0),
        "outstanding_fee": round(outstanding, 2),
        "payment_notes": cl.payment_notes,
        "dpdp_consent_obtained": cl.dpdp_consent_obtained,
        "created_at": cl.created_at.isoformat() if cl.created_at else None,
    }


@router.get("")
def list_clients(search: str | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    clients = db.query(Client).filter(Client.workspace_id == user.workspace_id).order_by(Client.full_name.asc()).all()
    if search:
        s = search.lower().strip()
        clients = [
            cl for cl in clients
            if s in (cl.full_name or "").lower()
            or s in (cl.mobile or "").lower()
            or s in (cl.email or "").lower()
        ]
    case_counts: dict[str, int] = {}
    for c in db.query(Case).filter(Case.workspace_id == user.workspace_id).all():
        if c.client_id:
            case_counts[c.client_id] = case_counts.get(c.client_id, 0) + 1
    out = []
    for cl in clients:
        item = _serialize_client(cl, reveal_sensitive=False)
        item["case_count"] = case_counts.get(cl.id, 0)
        out.append(item)
    return out


@router.post("", status_code=status.HTTP_201_CREATED)
def create_client(
    req: ClientCreateUpdate,
    request: Request,
    user: User = Depends(require_permission("write")),
    db: Session = Depends(get_db),
):
    cl = Client(
        workspace_id=user.workspace_id,
        full_name=req.full_name.strip(),
        mobile=req.mobile.strip(),
        email=req.email,
        address=req.address,
        id_type=req.id_type,
        encrypted_id_details=encrypt_sensitive(req.id_number),
        encrypted_notes=encrypt_sensitive(req.notes),
        total_fee_agreed=req.total_fee_agreed,
        fee_paid=req.fee_paid,
        payment_notes=req.payment_notes,
        dpdp_consent_obtained=req.dpdp_consent_obtained,
        created_by=user.id,
    )
    db.add(cl)
    db.commit()
    log_audit(db, action="CREATE_CLIENT", resource_type="client", resource_id=cl.id, workspace_id=user.workspace_id, user_id=user.id, user_email=user.email, request=request)
    return _serialize_client(cl, reveal_sensitive=True)


@router.get("/{client_id}")
def get_client_detail(client_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    cl = _get_owned_client(db, user.workspace_id, client_id)
    cases = db.query(Case).filter(Case.workspace_id == user.workspace_id, Case.client_id == cl.id).all()
    docs = db.query(Document).filter(Document.workspace_id == user.workspace_id, Document.client_id == cl.id).all()
    meetings = (
        db.query(ClientMeeting)
        .filter(ClientMeeting.workspace_id == user.workspace_id, ClientMeeting.client_id == cl.id)
        .order_by(ClientMeeting.created_at.desc())
        .all()
    )
    reveal = user.role in {"advocate", "admin", "associate"}
    return {
        "client": _serialize_client(cl, reveal_sensitive=reveal),
        "cases": [
            {
                "id": c.id,
                "case_title": c.case_title,
                "case_number": c.case_number,
                "cnr_number": c.cnr_number,
                "court_name": c.court_name,
                "case_status": c.case_status,
                "next_hearing_date": c.next_hearing_date.isoformat() if c.next_hearing_date else None,
            }
            for c in cases
        ],
        "documents": [
            {"id": d.id, "filename": d.filename, "category": d.category, "created_at": d.created_at.isoformat()}
            for d in docs
        ],
        "meetings": [
            {"id": m.id, "meeting_date": m.meeting_date, "summary": m.summary, "action_items": m.action_items}
            for m in meetings
        ],
    }


@router.put("/{client_id}")
def update_client(
    client_id: str,
    req: ClientCreateUpdate,
    request: Request,
    user: User = Depends(require_permission("write")),
    db: Session = Depends(get_db),
):
    cl = _get_owned_client(db, user.workspace_id, client_id)
    cl.full_name = req.full_name.strip()
    cl.mobile = req.mobile.strip()
    cl.email = req.email
    cl.address = req.address
    cl.id_type = req.id_type
    if req.id_number and "*" not in req.id_number:
        cl.encrypted_id_details = encrypt_sensitive(req.id_number)
    if req.notes is not None:
        cl.encrypted_notes = encrypt_sensitive(req.notes)
    cl.total_fee_agreed = req.total_fee_agreed
    cl.fee_paid = req.fee_paid
    cl.payment_notes = req.payment_notes
    cl.dpdp_consent_obtained = req.dpdp_consent_obtained
    db.commit()
    log_audit(db, action="UPDATE_CLIENT", resource_type="client", resource_id=cl.id, workspace_id=user.workspace_id, user_id=user.id, user_email=user.email, request=request)
    return _serialize_client(cl, reveal_sensitive=True)


@router.delete("/{client_id}")
def delete_client(
    client_id: str,
    request: Request,
    user: User = Depends(require_permission("delete")),
    db: Session = Depends(get_db),
):
    cl = _get_owned_client(db, user.workspace_id, client_id)
    db.delete(cl)
    db.commit()
    log_audit(db, action="DELETE_CLIENT", resource_type="client", resource_id=client_id, workspace_id=user.workspace_id, user_id=user.id, user_email=user.email, request=request)
    return {"message": "Client deleted."}


@router.post("/{client_id}/meetings", status_code=status.HTTP_201_CREATED)
def add_client_meeting(
    client_id: str,
    req: ClientMeetingCreate,
    user: User = Depends(require_permission("write")),
    db: Session = Depends(get_db),
):
    cl = _get_owned_client(db, user.workspace_id, client_id)
    m = ClientMeeting(
        workspace_id=user.workspace_id,
        client_id=cl.id,
        meeting_date=req.meeting_date,
        summary=req.summary,
        action_items=req.action_items,
        created_by=user.id,
    )
    db.add(m)
    db.commit()
    return {"id": m.id, "meeting_date": m.meeting_date, "summary": m.summary, "action_items": m.action_items}
