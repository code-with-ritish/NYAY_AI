"""Court calendar, 7/3/1/0-day automatic reminders, notifications sweep, and ICS/Google Calendar export."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from urllib.parse import quote

from sqlalchemy.orm import Session

from backend.models import Case, Hearing, Notification, TaskReminder

REMINDER_OFFSETS = [
    (7, "7 days before hearing", "Medium"),
    (3, "3 days before hearing", "High"),
    (1, "1 day before hearing", "High"),
    (0, "Today — Court Hearing Day", "High"),
]


def ensure_hearing_reminders(
    db: Session,
    *,
    workspace_id: str,
    case: Case | None,
    hearing: Hearing | None,
    hearing_date: date,
    title_prefix: str,
) -> list[TaskReminder]:
    """Create 7-day, 3-day, 1-day, and 0-day reminders for a scheduled court hearing."""
    today = date.today()
    created: list[TaskReminder] = []
    for offset, label, priority in REMINDER_OFFSETS:
        due = hearing_date - timedelta(days=offset)
        if due < today - timedelta(days=1):
            continue
        existing = (
            db.query(TaskReminder)
            .filter(
                TaskReminder.workspace_id == workspace_id,
                TaskReminder.case_id == (case.id if case else None),
                TaskReminder.due_date == due,
                TaskReminder.reminder_offset == offset,
            )
            .first()
        )
        if existing:
            continue
        task = TaskReminder(
            workspace_id=workspace_id,
            case_id=case.id if case else None,
            hearing_id=hearing.id if hearing else None,
            title=f"[{label}] {title_prefix}",
            description=(
                f"Automated court reminder ({label}) for hearing on {hearing_date.isoformat()}"
                + (f" at {case.court_name}" if case else "")
            ),
            due_date=due,
            priority=priority,
            reminder_offset=offset,
            status="Pending",
        )
        db.add(task)
        created.append(task)
    db.commit()
    return created


def run_reminder_notification_sweep(db: Session, workspace_id: str | None = None) -> int:
    """Check due reminders (<= today) and generate in-app notifications if not yet sent."""
    today = date.today()
    q = db.query(TaskReminder).filter(
        TaskReminder.status == "Pending",
        TaskReminder.due_date <= today,
        TaskReminder.notified_at.is_(None),
    )
    if workspace_id:
        q = q.filter(TaskReminder.workspace_id == workspace_id)

    due_tasks = q.all()
    count = 0
    now = datetime.now(timezone.utc)
    for task in due_tasks:
        notif = Notification(
            workspace_id=task.workspace_id,
            case_id=task.case_id,
            category="hearing_reminder" if task.reminder_offset is not None else "task_due",
            title=task.title,
            message=task.description or f"Due on {task.due_date.isoformat()} (Priority: {task.priority}).",
            is_read=False,
            channel="in_app",
        )
        db.add(notif)
        task.notified_at = now
        count += 1
    if count:
        db.commit()
    return count


def build_ics_calendar(events: list[dict]) -> str:
    """Generate RFC 5545 .ics calendar file compatible with Google Calendar, Outlook, and Apple Calendar."""
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//NyayAI Smart Legal Assistant//IN",
        "CALSCALE:GREGORIAN",
    ]
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    for ev in events:
        d: date = ev["date"]
        dt_str = d.strftime("%Y%m%d")
        summary = str(ev.get("title", "Court Hearing")).replace("\n", " ")
        desc = str(ev.get("description", "")).replace("\n", "\\n")
        loc = str(ev.get("location", "")).replace("\n", " ")
        lines.extend(
            [
                "BEGIN:VEVENT",
                f"UID:{ev['id']}@nyayai.local",
                f"DTSTAMP:{stamp}",
                f"DTSTART;VALUE=DATE:{dt_str}",
                f"DTEND;VALUE=DATE:{(d + timedelta(days=1)).strftime('%Y%m%d')}",
                f"SUMMARY:{summary}",
                f"DESCRIPTION:{desc}",
                f"LOCATION:{loc}",
                "END:VEVENT",
            ]
        )
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"


def google_calendar_event_url(title: str, event_date: date, details: str = "", location: str = "") -> str:
    """Build a Google Calendar 'Add Event' URL (works with zero OAuth setup)."""
    start = event_date.strftime("%Y%m%d")
    end = (event_date + timedelta(days=1)).strftime("%Y%m%d")
    return (
        "https://calendar.google.com/calendar/render?action=TEMPLATE"
        f"&text={quote(title)}"
        f"&dates={start}/{end}"
        f"&details={quote(details)}"
        f"&location={quote(location)}"
    )
