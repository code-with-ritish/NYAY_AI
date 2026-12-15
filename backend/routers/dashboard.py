"""Dashboard KPIs, analytics charts, and recent activity scoped strictly to the advocate's workspace."""

from __future__ import annotations

from collections import Counter
from datetime import date, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import Case, Client, Hearing, Notification, TaskReminder, User
from backend.security import get_current_user
from backend.services.calendar_service import run_reminder_notification_sweep

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])


@router.get("")
def get_dashboard(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    wid = user.workspace_id
    today = date.today()
    run_reminder_notification_sweep(db, wid)

    cases = db.query(Case).filter(Case.workspace_id == wid).all()
    clients_count = db.query(Client).filter(Client.workspace_id == wid).count()
    hearings = db.query(Hearing).filter(Hearing.workspace_id == wid).all()
    tasks = db.query(TaskReminder).filter(TaskReminder.workspace_id == wid).all()
    notifications = (
        db.query(Notification)
        .filter(Notification.workspace_id == wid)
        .order_by(Notification.created_at.desc())
        .limit(8)
        .all()
    )

    disposed_cases = [c for c in cases if c.case_status.lower() == "disposed"]
    pending_cases = [c for c in cases if c.case_status.lower() != "disposed"]
    active_cases = [c for c in cases if c.case_status.lower() in {"active", "hearing scheduled", "pending"}]

    todays_hearings = [h for h in hearings if h.hearing_date == today and h.event_type == "court_hearing"]
    upcoming_hearings = sorted(
        [h for h in hearings if h.hearing_date >= today and h.event_type == "court_hearing"],
        key=lambda x: x.hearing_date,
    )
    overdue_tasks = [t for t in tasks if t.status == "Pending" and t.due_date < today]

    recently_updated = sorted(cases, key=lambda c: c.updated_at or c.created_at, reverse=True)[:5]

    # Chart 1: Cases by Court
    court_counts = Counter(
        (c.court_name.split(",")[0].strip() if c.court_name else "Unspecified") for c in cases
    )
    # Chart 2: Cases by Status
    status_counts = Counter(c.case_status or "Pending" for c in cases)
    # Chart 3: Monthly Case Activity (last 6 months by filing/hearing/updates)
    monthly_labels = []
    monthly_counts = []
    for offset in range(5, -1, -1):
        m_date = (today.replace(day=1) - timedelta(days=offset * 28)).replace(day=1)
        ym = m_date.strftime("%Y-%m")
        label = m_date.strftime("%b %y")
        cnt = sum(
            1 for c in cases
            if (c.filing_date and c.filing_date.strftime("%Y-%m") == ym)
            or (c.next_hearing_date and c.next_hearing_date.strftime("%Y-%m") == ym)
            or (c.updated_at and c.updated_at.strftime("%Y-%m") == ym)
        )
        monthly_labels.append(label)
        monthly_counts.append(cnt)

    # Chart 4: Upcoming Hearing Schedule (next 14 days grouped by date)
    upcoming_schedule_counts: dict[str, int] = {}
    for h in upcoming_hearings:
        if h.hearing_date <= today + timedelta(days=21):
            d_str = h.hearing_date.strftime("%d %b")
            upcoming_schedule_counts[d_str] = upcoming_schedule_counts.get(d_str, 0) + 1

    return {
        "kpis": {
            "total_cases": len(cases),
            "active_cases": len(active_cases),
            "pending_cases": len(pending_cases),
            "disposed_cases": len(disposed_cases),
            "total_clients": clients_count,
            "todays_hearings": len(todays_hearings),
            "upcoming_hearings": len(upcoming_hearings),
            "overdue_tasks": len(overdue_tasks),
            "unread_notifications": sum(1 for n in notifications if not n.is_read),
        },
        "todays_hearings_list": [
            {
                "id": h.id,
                "case_id": h.case_id,
                "title": h.title,
                "hearing_date": h.hearing_date.isoformat(),
                "hearing_time": h.hearing_time,
                "court_room": h.court_room,
                "purpose": h.purpose,
            }
            for h in todays_hearings
        ],
        "upcoming_hearings_list": [
            {
                "id": h.id,
                "case_id": h.case_id,
                "title": h.title,
                "hearing_date": h.hearing_date.isoformat(),
                "hearing_time": h.hearing_time,
                "court_room": h.court_room,
            }
            for h in upcoming_hearings[:6]
        ],
        "overdue_tasks_list": [
            {
                "id": t.id,
                "case_id": t.case_id,
                "title": t.title,
                "due_date": t.due_date.isoformat(),
                "priority": t.priority,
            }
            for t in overdue_tasks[:6]
        ],
        "recently_updated_cases": [
            {
                "id": c.id,
                "case_title": c.case_title,
                "case_number": c.case_number,
                "cnr_number": c.cnr_number,
                "court_name": c.court_name,
                "case_status": c.case_status,
                "next_hearing_date": c.next_hearing_date.isoformat() if c.next_hearing_date else None,
            }
            for c in recently_updated
        ],
        "notifications": [
            {
                "id": n.id,
                "title": n.title,
                "message": n.message,
                "category": n.category,
                "is_read": n.is_read,
                "created_at": n.created_at.isoformat(),
            }
            for n in notifications
        ],
        "charts": {
            "cases_by_court": [{"label": k, "value": v} for k, v in court_counts.most_common(6)],
            "cases_by_status": [{"label": k, "value": v} for k, v in status_counts.items()],
            "monthly_activity": [{"label": l, "value": v} for l, v in zip(monthly_labels, monthly_counts)],
            "upcoming_schedule": [{"label": k, "value": v} for k, v in upcoming_schedule_counts.items()],
        },
    }
