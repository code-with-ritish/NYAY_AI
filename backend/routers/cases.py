"""Case Management, Authorized Court Retrieval, Hearing History, and AI Case Analysis."""

from __future__ import annotations

import json
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import Case, CaseAnalysis, Document, Hearing, LegalDraft, User
from backend.schemas import CaseCreateUpdate, CaseRetrievalRequest, HearingCreate
from backend.security import get_current_user, require_permission
from backend.services.ai_assistant import generate_case_analysis
from backend.services.audit_service import log_audit
from backend.services.calendar_service import ensure_hearing_reminders
from backend.services.court_retrieval import parse_cnr_number, retrieve_case_information

router = APIRouter(prefix="/api/cases", tags=["Cases"])


def _get_owned_case(db: Session, workspace_id: str, case_id: str) -> Case:
    case = db.query(Case).filter(Case.id == case_id, Case.workspace_id == workspace_id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found in your workspace.")
    return case


def _serialize_case(c: Case) -> dict:
    return {
        "id": c.id,
        "client_id": c.client_id,
        "case_title": c.case_title,
        "case_number": c.case_number,
        "cnr_number": c.cnr_number,
        "case_type": c.case_type,
        "court_name": c.court_name,
        "court_location": c.court_location,
        "judge_name": c.judge_name,
        "petitioner_name": c.petitioner_name,
        "respondent_name": c.respondent_name,
        "client_name": c.client_name,
        "opposite_party_name": c.opposite_party_name,
        "advocate_name": c.advocate_name,
        "filing_date": c.filing_date.isoformat() if c.filing_date else None,
        "next_hearing_date": c.next_hearing_date.isoformat() if c.next_hearing_date else None,
        "previous_hearing_date": c.previous_hearing_date.isoformat() if c.previous_hearing_date else None,
        "case_status": c.case_status,
        "case_category": c.case_category,
        "relevant_sections": c.relevant_sections,
        "case_description": c.case_description,
        "important_notes": c.important_notes,
        "retrieval_source": c.retrieval_source,
        "retrieved_at": c.retrieved_at.isoformat() if c.retrieved_at else None,
        "is_sample_demo": c.is_sample_demo,
        "created_at": c.created_at.isoformat() if c.created_at else None,
        "updated_at": c.updated_at.isoformat() if c.updated_at else None,
    }


@router.get("")
def list_cases(
    status_filter: str | None = None,
    category: str | None = None,
    search: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Case).filter(Case.workspace_id == user.workspace_id)
    if status_filter and status_filter != "All":
        q = q.filter(Case.case_status == status_filter)
    if category and category != "All":
        q = q.filter(Case.case_category == category)
    cases = q.order_by(Case.updated_at.desc()).all()
    if search:
        s = search.lower().strip()
        cases = [
            c for c in cases
            if s in (c.case_title or "").lower()
            or s in (c.case_number or "").lower()
            or s in (c.cnr_number or "").lower()
            or s in (c.court_name or "").lower()
            or s in (c.client_name or "").lower()
            or s in (c.relevant_sections or "").lower()
        ]
    return [_serialize_case(c) for c in cases]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_case(
    req: CaseCreateUpdate,
    request: Request,
    user: User = Depends(require_permission("write")),
    db: Session = Depends(get_db),
):
    cnr = req.cnr_number.strip().upper() if req.cnr_number else None
    case = Case(
        workspace_id=user.workspace_id,
        client_id=req.client_id or None,
        case_title=req.case_title.strip(),
        case_number=req.case_number.strip(),
        cnr_number=cnr,
        case_type=req.case_type.strip(),
        court_name=req.court_name.strip(),
        court_location=req.court_location,
        judge_name=req.judge_name,
        petitioner_name=req.petitioner_name.strip(),
        respondent_name=req.respondent_name.strip(),
        client_name=req.client_name.strip(),
        opposite_party_name=req.opposite_party_name,
        advocate_name=req.advocate_name.strip(),
        filing_date=req.filing_date,
        next_hearing_date=req.next_hearing_date,
        previous_hearing_date=req.previous_hearing_date,
        case_status=req.case_status,
        case_category=req.case_category,
        relevant_sections=req.relevant_sections,
        case_description=req.case_description,
        important_notes=req.important_notes,
        created_by=user.id,
    )
    db.add(case)
    db.flush()

    if req.next_hearing_date:
        h = Hearing(
            workspace_id=user.workspace_id,
            case_id=case.id,
            event_type="court_hearing",
            title=f"Hearing: {case.case_number}",
            hearing_date=req.next_hearing_date,
            court_room=case.court_name,
            purpose=case.case_status,
            source="Case Creation",
        )
        db.add(h)
        db.flush()
        ensure_hearing_reminders(
            db,
            workspace_id=user.workspace_id,
            case=case,
            hearing=h,
            hearing_date=req.next_hearing_date,
            title_prefix=case.case_number,
        )
    else:
        db.commit()

    log_audit(
        db,
        action="CREATE_CASE",
        resource_type="case",
        resource_id=case.id,
        workspace_id=user.workspace_id,
        user_id=user.id,
        user_email=user.email,
        details=f"Created {case.case_number} ({case.cnr_number or 'No CNR'})",
        request=request,
    )
    return _serialize_case(case)


@router.post("/retrieve-court-info")
async def retrieve_court_info(
    req: CaseRetrievalRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    result = await retrieve_case_information(
        cnr_number=req.cnr_number,
        case_number=req.case_number,
        court_name=req.court_name,
        court_level=req.court_level,
        year=req.year,
    )

    # If linked to an existing case and structured case_data was retrieved, attach verified provenance
    if req.case_id:
        case = _get_owned_case(db, user.workspace_id, req.case_id)
        case.retrieval_source = result["source"]
        case.retrieved_at = datetime.now(timezone.utc)
        case.retrieved_payload_json = json.dumps(result)
        case_data = result.get("case_data")
        if case_data:
            if case_data.get("case_status"):
                case.case_status = case_data["case_status"]
            if case_data.get("judge_name"):
                case.judge_name = case_data["judge_name"]
            if case_data.get("next_hearing_date"):
                try:
                    new_dt = date.fromisoformat(case_data["next_hearing_date"])
                    case.next_hearing_date = new_dt
                    ensure_hearing_reminders(
                        db,
                        workspace_id=user.workspace_id,
                        case=case,
                        hearing=None,
                        hearing_date=new_dt,
                        title_prefix=case.case_number,
                    )
                except ValueError:
                    pass
        db.commit()

    log_audit(
        db,
        action="RETRIEVE_COURT_INFO",
        resource_type="court_lookup",
        resource_id=req.cnr_number or req.case_number,
        workspace_id=user.workspace_id,
        user_id=user.id,
        user_email=user.email,
        details=f"Status: {result['status']} | Source: {result['source']}",
        request=request,
    )
    return result


@router.get("/parse-cnr/{cnr}")
def parse_cnr(cnr: str, user: User = Depends(get_current_user)):
    return parse_cnr_number(cnr)


@router.get("/{case_id}")
def get_case_detail(case_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    case = _get_owned_case(db, user.workspace_id, case_id)
    hearings = (
        db.query(Hearing)
        .filter(Hearing.workspace_id == user.workspace_id, Hearing.case_id == case.id)
        .order_by(Hearing.hearing_date.desc())
        .all()
    )
    docs = (
        db.query(Document)
        .filter(Document.workspace_id == user.workspace_id, Document.case_id == case.id)
        .order_by(Document.created_at.desc())
        .all()
    )
    analyses = (
        db.query(CaseAnalysis)
        .filter(CaseAnalysis.workspace_id == user.workspace_id, CaseAnalysis.case_id == case.id)
        .order_by(CaseAnalysis.version_no.desc())
        .all()
    )
    drafts = (
        db.query(LegalDraft)
        .filter(LegalDraft.workspace_id == user.workspace_id, LegalDraft.case_id == case.id)
        .order_by(LegalDraft.updated_at.desc())
        .all()
    )

    retrieved_payload = None
    if case.retrieved_payload_json:
        try:
            retrieved_payload = json.loads(case.retrieved_payload_json)
        except Exception:
            retrieved_payload = None

    return {
        "case": _serialize_case(case),
        "cnr_metadata": parse_cnr_number(case.cnr_number) if case.cnr_number else None,
        "retrieved_payload": retrieved_payload,
        "hearings": [
            {
                "id": h.id,
                "event_type": h.event_type,
                "title": h.title,
                "hearing_date": h.hearing_date.isoformat(),
                "hearing_time": h.hearing_time,
                "court_room": h.court_room,
                "purpose": h.purpose,
                "outcome_notes": h.outcome_notes,
                "source": h.source,
                "is_completed": h.is_completed,
            }
            for h in hearings
        ],
        "documents": [
            {
                "id": d.id,
                "filename": d.filename,
                "category": d.category,
                "mime_type": d.mime_type,
                "file_size_bytes": d.file_size_bytes,
                "ai_summary": d.ai_summary,
                "notes": d.notes,
                "created_at": d.created_at.isoformat(),
            }
            for d in docs
        ],
        "analyses": [
            {
                "id": a.id,
                "version_no": a.version_no,
                "provider_mode": a.provider_mode,
                "created_at": a.created_at.isoformat(),
                "analysis": json.loads(a.analysis_json),
            }
            for a in analyses
        ],
        "drafts": [
            {
                "id": dr.id,
                "title": dr.title,
                "template_type": dr.template_type,
                "status": dr.status,
                "updated_at": dr.updated_at.isoformat(),
            }
            for dr in drafts
        ],
    }


@router.put("/{case_id}")
def update_case(
    case_id: str,
    req: CaseCreateUpdate,
    request: Request,
    user: User = Depends(require_permission("write")),
    db: Session = Depends(get_db),
):
    case = _get_owned_case(db, user.workspace_id, case_id)
    old_next = case.next_hearing_date
    for field, value in req.model_dump().items():
        if field == "cnr_number" and value:
            value = value.strip().upper()
        setattr(case, field, value)
    db.commit()

    if req.next_hearing_date and req.next_hearing_date != old_next:
        h = Hearing(
            workspace_id=user.workspace_id,
            case_id=case.id,
            event_type="court_hearing",
            title=f"Hearing: {case.case_number}",
            hearing_date=req.next_hearing_date,
            court_room=case.court_name,
            purpose=case.case_status,
            source="Case Update",
        )
        db.add(h)
        db.flush()
        ensure_hearing_reminders(
            db,
            workspace_id=user.workspace_id,
            case=case,
            hearing=h,
            hearing_date=req.next_hearing_date,
            title_prefix=case.case_number,
        )

    log_audit(db, action="UPDATE_CASE", resource_type="case", resource_id=case.id, workspace_id=user.workspace_id, user_id=user.id, user_email=user.email, request=request)
    return _serialize_case(case)


@router.delete("/{case_id}")
def delete_case(
    case_id: str,
    request: Request,
    user: User = Depends(require_permission("delete")),
    db: Session = Depends(get_db),
):
    case = _get_owned_case(db, user.workspace_id, case_id)
    db.delete(case)
    db.commit()
    log_audit(db, action="DELETE_CASE", resource_type="case", resource_id=case_id, workspace_id=user.workspace_id, user_id=user.id, user_email=user.email, request=request)
    return {"message": "Case deleted."}


@router.post("/{case_id}/hearings", status_code=status.HTTP_201_CREATED)
def add_case_hearing(
    case_id: str,
    req: HearingCreate,
    user: User = Depends(require_permission("write")),
    db: Session = Depends(get_db),
):
    case = _get_owned_case(db, user.workspace_id, case_id)
    h = Hearing(
        workspace_id=user.workspace_id,
        case_id=case.id,
        event_type=req.event_type,
        title=req.title,
        hearing_date=req.hearing_date,
        hearing_time=req.hearing_time,
        court_room=req.court_room or case.court_name,
        purpose=req.purpose,
        outcome_notes=req.outcome_notes,
        source="Manual Entry",
    )
    db.add(h)
    if req.event_type == "court_hearing" and req.hearing_date >= date.today():
        case.previous_hearing_date = case.next_hearing_date
        case.next_hearing_date = req.hearing_date
    db.commit()
    if req.event_type == "court_hearing":
        ensure_hearing_reminders(
            db,
            workspace_id=user.workspace_id,
            case=case,
            hearing=h,
            hearing_date=req.hearing_date,
            title_prefix=case.case_number,
        )
    return {"id": h.id, "title": h.title, "hearing_date": h.hearing_date.isoformat()}


@router.post("/{case_id}/analyze")
async def analyze_case_endpoint(
    case_id: str,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    case = _get_owned_case(db, user.workspace_id, case_id)
    docs = db.query(Document).filter(Document.workspace_id == user.workspace_id, Document.case_id == case.id).all()
    hearings = (
        db.query(Hearing)
        .filter(Hearing.workspace_id == user.workspace_id, Hearing.case_id == case.id)
        .order_by(Hearing.hearing_date.desc())
        .all()
    )
    analysis_dict, provider_mode = await generate_case_analysis(
        case=case,
        docs=docs,
        hearings=hearings,
        language=getattr(user, "preferred_language", "en"),
    )

    last_ver = (
        db.query(CaseAnalysis)
        .filter(CaseAnalysis.workspace_id == user.workspace_id, CaseAnalysis.case_id == case.id)
        .order_by(CaseAnalysis.version_no.desc())
        .first()
    )
    next_ver = (last_ver.version_no + 1) if last_ver else 1

    rec = CaseAnalysis(
        workspace_id=user.workspace_id,
        case_id=case.id,
        version_no=next_ver,
        provider_mode=provider_mode,
        analysis_json=json.dumps(analysis_dict),
        created_by=user.id,
    )
    db.add(rec)
    db.commit()
    log_audit(db, action="AI_CASE_ANALYSIS", resource_type="case", resource_id=case.id, workspace_id=user.workspace_id, user_id=user.id, user_email=user.email, details=f"Version {next_ver} via {provider_mode}", request=request)
    return {
        "id": rec.id,
        "version_no": rec.version_no,
        "provider_mode": rec.provider_mode,
        "created_at": rec.created_at.isoformat(),
        "analysis": analysis_dict,
    }
