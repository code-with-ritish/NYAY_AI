"""Global Search across Cases, Clients, CNRs, Courts, Documents, Hearings, Statutes, and Judgments."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import Case, Client, Document, Hearing, User
from backend.security import get_current_user
from backend.services.legal_research import VERIFIED_JUDGMENTS, VERIFIED_STATUTES

router = APIRouter(prefix="/api/search", tags=["Global Search"])


@router.get("")
def global_search(q: str = "", user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    query = q.strip().lower()
    if not query:
        return {"cases": [], "clients": [], "documents": [], "hearings": [], "statutes": [], "judgments": []}

    wid = user.workspace_id
    cases = [
        {
            "id": c.id,
            "case_title": c.case_title,
            "case_number": c.case_number,
            "cnr_number": c.cnr_number,
            "court_name": c.court_name,
            "case_status": c.case_status,
            "next_hearing_date": c.next_hearing_date.isoformat() if c.next_hearing_date else None,
        }
        for c in db.query(Case).filter(Case.workspace_id == wid).all()
        if any(
            query in (val or "").lower()
            for val in [
                c.case_title,
                c.case_number,
                c.cnr_number,
                c.court_name,
                c.client_name,
                c.relevant_sections,
                c.next_hearing_date.isoformat() if c.next_hearing_date else "",
            ]
        )
    ]

    clients = [
        {"id": cl.id, "full_name": cl.full_name, "mobile": cl.mobile, "email": cl.email}
        for cl in db.query(Client).filter(Client.workspace_id == wid).all()
        if query in (cl.full_name or "").lower() or query in (cl.mobile or "").lower() or query in (cl.email or "").lower()
    ]

    documents = [
        {"id": d.id, "case_id": d.case_id, "filename": d.filename, "category": d.category}
        for d in db.query(Document).filter(Document.workspace_id == wid).all()
        if query in (d.filename or "").lower()
        or query in (d.category or "").lower()
        or query in (d.extracted_text or "").lower()
        or query in (d.notes or "").lower()
    ]

    hearings = [
        {
            "id": h.id,
            "case_id": h.case_id,
            "title": h.title,
            "hearing_date": h.hearing_date.isoformat(),
            "court_room": h.court_room,
        }
        for h in db.query(Hearing).filter(Hearing.workspace_id == wid).all()
        if query in (h.title or "").lower()
        or query in h.hearing_date.isoformat()
        or query in (h.court_room or "").lower()
    ]

    statutes = [
        s for s in VERIFIED_STATUTES
        if query in s["act_name"].lower() or query in s["section"].lower() or query in s["title"].lower() or any(query in k for k in s["keywords"])
    ]
    judgments = [
        j for j in VERIFIED_JUDGMENTS
        if query in j["case_name"].lower() or query in j["citation"].lower() or query in j["legal_principle"].lower() or any(query in k for k in j["keywords"])
    ]

    return {
        "cases": cases[:10],
        "clients": clients[:10],
        "documents": documents[:10],
        "hearings": hearings[:10],
        "statutes": statutes[:8],
        "judgments": judgments[:8],
    }
