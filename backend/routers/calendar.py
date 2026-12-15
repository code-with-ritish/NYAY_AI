"""Court Calendar, Tasks & Reminders, and Google Calendar / ICS export."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import Case, Hearing, TaskReminder, User
from backend.schemas import HearingCreate, TaskCreateUpdate
from backend.security import get_current_user, require_permission
from backend.services.calendar_service import (
    build_ics_calendar,
    ensure_hearing_reminders,
    google_calendar_event_url,
    run_reminder_notification_sweep,
)

router = APIRouter(prefix="/api/calendar", tags=["Calendar & Tasks"])


@router.get("/events")
def list_calendar_events(
    month: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    hearings = (
        db.query(Hearing)
        .filter(Hearing.workspace_id == user.workspace_id)
        .order_by(Hearing.hearing_date.asc())
        .all()
    )
    case_map = {c.id: c for c in db.query(Case).filter(Case.workspace_id == user.workspace_id).all()}
    events = []
    for h in hearings:
        if month and not h.hearing_date.isoformat().startswith(month):
            continue
        c = case_map.get(h.case_id) if h.case_id else None
        gcal = google_calendar_event_url(
            f"{h.title}" + (f" ({c.case_number})" if c else ""),
            h.hearing_date,
            h.purpose or "",
            h.court_room or (c.court_name if c else ""),
        )
        events.append(
            {
                "id": h.id,
                "case_id": h.case_id,
                "case_number": c.case_number if c else None,
                "case_title": c.case_title if c else None,
                "event_type": h.event_type,
                "title": h.title,
                "hearing_date": h.hearing_date.isoformat(),
                "hearing_time": h.hearing_time,
                "court_room": h.court_room,
                "purpose": h.purpose,
                "outcome_notes": h.outcome_notes,
                "source": h.source,
                "is_completed": h.is_completed,
                "google_calendar_url": gcal,
            }
        )
    return events


@router.post("/events", status_code=status.HTTP_201_CREATED)
def create_calendar_event(
    req: HearingCreate,
    user: User = Depends(require_permission("write")),
    db: Session = Depends(get_db),
):
    case = None
    if req.case_id:
        case = db.query(Case).filter(Case.id == req.case_id, Case.workspace_id == user.workspace_id).first()
        if not case:
            raise HTTPException(status_code=404, detail="Case not found in your workspace.")
    h = Hearing(
        workspace_id=user.workspace_id,
        case_id=req.case_id or None,
        event_type=req.event_type,
        title=req.title,
        hearing_date=req.hearing_date,
        hearing_time=req.hearing_time,
        court_room=req.court_room or (case.court_name if case else None),
        purpose=req.purpose,
        outcome_notes=req.outcome_notes,
        source="Manual Calendar Entry",
    )
    db.add(h)
    if case and req.event_type == "court_hearing" and req.hearing_date >= date.today():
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
            title_prefix=case.case_number if case else req.title,
        )
    return {"id": h.id, "title": h.title, "hearing_date": h.hearing_date.isoformat()}


@router.patch("/events/{event_id}/toggle")
def toggle_event_completed(
    event_id: str,
    user: User = Depends(require_permission("write")),
    db: Session = Depends(get_db),
):
    h = db.query(Hearing).filter(Hearing.id == event_id, Hearing.workspace_id == user.workspace_id).first()
    if not h:
        raise HTTPException(status_code=404, detail="Calendar event not found.")
    h.is_completed = not h.is_completed
    db.commit()
    return {"id": h.id, "is_completed": h.is_completed}


@router.get("/export.ics")
def export_ics(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    hearings = db.query(Hearing).filter(Hearing.workspace_id == user.workspace_id).all()
    case_map = {c.id: c for c in db.query(Case).filter(Case.workspace_id == user.workspace_id).all()}
    items = []
    for h in hearings:
        c = case_map.get(h.case_id) if h.case_id else None
        items.append(
            {
                "id": h.id,
                "date": h.hearing_date,
                "title": f"{h.title}" + (f" [{c.case_number}]" if c else ""),
                "description": h.purpose or "",
                "location": h.court_room or (c.court_name if c else ""),
            }
        )
    ics_text = build_ics_calendar(items)
    return Response(
        content=ics_text,
        media_type="text/calendar",
        headers={"Content-Disposition": 'attachment; filename="nyayai_court_calendar.ics"'},
    )


@router.get("/tasks")
def list_tasks(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    run_reminder_notification_sweep(db, user.workspace_id)
    tasks = (
        db.query(TaskReminder)
        .filter(TaskReminder.workspace_id == user.workspace_id)
        .order_by(TaskReminder.due_date.asc())
        .all()
    )
    case_map = {c.id: c for c in db.query(Case).filter(Case.workspace_id == user.workspace_id).all()}
    today = date.today()
    return [
        {
            "id": t.id,
            "case_id": t.case_id,
            "case_number": case_map[t.case_id].case_number if (t.case_id and t.case_id in case_map) else None,
            "title": t.title,
            "description": t.description,
            "due_date": t.due_date.isoformat(),
            "priority": t.priority,
            "reminder_offset": t.reminder_offset,
            "status": t.status,
            "is_overdue": t.status == "Pending" and t.due_date < today,
        }
        for t in tasks
    ]


@router.post("/tasks", status_code=status.HTTP_201_CREATED)
def create_task(
    req: TaskCreateUpdate,
    user: User = Depends(require_permission("write")),
    db: Session = Depends(get_db),
):
    if req.case_id:
        case = db.query(Case).filter(Case.id == req.case_id, Case.workspace_id == user.workspace_id).first()
        if not case:
            raise HTTPException(status_code=404, detail="Case not found.")
    t = TaskReminder(
        workspace_id=user.workspace_id,
        case_id=req.case_id or None,
        title=req.title,
        description=req.description,
        due_date=req.due_date,
        priority=req.priority,
        status=req.status,
        assigned_to=user.id,
    )
    db.add(t)
    db.commit()
    return {"id": t.id, "title": t.title, "due_date": t.due_date.isoformat(), "status": t.status}


@router.patch("/tasks/{task_id}/toggle")
def toggle_task_status(
    task_id: str,
    user: User = Depends(require_permission("write")),
    db: Session = Depends(get_db),
):
    t = db.query(TaskReminder).filter(TaskReminder.id == task_id, TaskReminder.workspace_id == user.workspace_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Task not found.")
    t.status = "Completed" if t.status == "Pending" else "Pending"
    db.commit()
    return {"id": t.id, "status": t.status}


@router.delete("/tasks/{task_id}")
def delete_task(
    task_id: str,
    user: User = Depends(require_permission("delete")),
    db: Session = Depends(get_db),
):
    t = db.query(TaskReminder).filter(TaskReminder.id == task_id, TaskReminder.workspace_id == user.workspace_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Task not found.")
    db.delete(t)
    db.commit()
    return {"message": "Task deleted."}
