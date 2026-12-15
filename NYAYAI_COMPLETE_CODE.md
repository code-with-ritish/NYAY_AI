# NyayAI – Smart Legal Assistant: Complete Source Code

## `.env.example`
```
# ==============================================================================
# NyayAI – Smart Legal Assistant | Environment Configuration
# Copy this file to .env and configure values for your environment.
# NEVER commit .env or expose secrets in frontend code.
# ==============================================================================

# Application
APP_NAME="NyayAI – Smart Legal Assistant"
APP_ENV=development
APP_HOST=127.0.0.1
APP_PORT=8000
SESSION_EXPIRE_MINUTES=120

# Security & Encryption (Generate strong random keys for production!)
# Leave empty in local development to use auto-generated persistent local keys in .nyayai_keys
JWT_SECRET_KEY=
FIELD_ENCRYPTION_KEY=

# Database
# Local default uses SQLite (zero-config): sqlite:///./nyayai.db
# Production PostgreSQL + pgvector example:
# DATABASE_URL=postgresql+psycopg://nyayai:password@localhost:5432/nyayai_db
DATABASE_URL=sqlite:///./nyayai.db

# AI / LLM Provider (Optional - local verified RAG fallback runs if unset)
OPENAI_API_KEY=
OPENAI_MODEL=gpt-4o-mini
GEMINI_API_KEY=
LLM_BASE_URL=
# Privacy safeguard (DPDP Act 2023): never allow external training by default
ALLOW_EXTERNAL_AI_TRAINING=false

# Authorized Indian Legal & Court Integrations (Optional)
ECOURTS_API_KEY=
ECOURTS_API_BASE_URL=
INDIA_KANOON_API_TOKEN=
INDIA_KANOON_BASE_URL=https://api.indiankanoon.org

# Notifications & Calendar Integrations (Optional)
SMTP_HOST=
SMTP_PORT=587
SMTP_USER=
SMTP_PASSWORD=
TWILIO_ACCOUNT_SID=
TWILIO_AUTH_TOKEN=
WHATSAPP_FROM_NUMBER=
GOOGLE_CALENDAR_CLIENT_ID=
GOOGLE_CALENDAR_CLIENT_SECRET=

```

## `backend/__init__.py`
```python
"""NyayAI – Smart Legal Assistant backend package."""

```

## `backend/config.py`
```python
"""Application configuration loaded from environment variables with safe local defaults."""

from __future__ import annotations

import json
import os
import secrets
from dataclasses import dataclass
from pathlib import Path

from cryptography.fernet import Fernet

BASE_DIR = Path(__file__).resolve().parent.parent
UPLOAD_DIR = BASE_DIR / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
KEY_FILE = BASE_DIR / ".nyayai_keys.json"


def _load_or_create_local_keys() -> dict[str, str]:
    """Load persistent local dev keys so sessions and encrypted fields survive restarts."""
    if KEY_FILE.exists():
        try:
            data = json.loads(KEY_FILE.read_text(encoding="utf-8"))
            if data.get("jwt_secret") and data.get("fernet_key"):
                return data
        except Exception:
            pass
    data = {
        "jwt_secret": secrets.token_urlsafe(48),
        "fernet_key": Fernet.generate_key().decode("ascii"),
    }
    KEY_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return data


_LOCAL_KEYS = _load_or_create_local_keys()


@dataclass(frozen=True)
class Settings:
    app_name: str = os.getenv("APP_NAME", "NyayAI – Smart Legal Assistant")
    app_env: str = os.getenv("APP_ENV", "development")
    database_url: str = os.getenv("DATABASE_URL", f"sqlite:///{(BASE_DIR / 'nyayai.db').as_posix()}")
    jwt_secret_key: str = os.getenv("JWT_SECRET_KEY") or _LOCAL_KEYS["jwt_secret"]
    field_encryption_key: str = os.getenv("FIELD_ENCRYPTION_KEY") or _LOCAL_KEYS["fernet_key"]
    session_expire_minutes: int = int(os.getenv("SESSION_EXPIRE_MINUTES", "120"))

    # AI / LLM settings (optional — never expose in frontend)
    openai_api_key: str = os.getenv("OPENAI_API_KEY", "")
    openai_model: str = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "")
    llm_base_url: str = os.getenv("LLM_BASE_URL", "")
    allow_external_ai_training: bool = os.getenv("ALLOW_EXTERNAL_AI_TRAINING", "false").lower() == "true"

    # Authorized Indian judicial & legal research integrations
    ecourts_api_key: str = os.getenv("ECOURTS_API_KEY", "")
    ecourts_api_base_url: str = os.getenv("ECOURTS_API_BASE_URL", "")
    india_kanoon_api_token: str = os.getenv("INDIA_KANOON_API_TOKEN", "")
    india_kanoon_base_url: str = os.getenv("INDIA_KANOON_BASE_URL", "https://api.indiankanoon.org")

    # Optional Notification / Calendar integrations
    smtp_host: str = os.getenv("SMTP_HOST", "")
    twilio_account_sid: str = os.getenv("TWILIO_ACCOUNT_SID", "")
    google_calendar_client_id: str = os.getenv("GOOGLE_CALENDAR_CLIENT_ID", "")


settings = Settings()

```

## `backend/database.py`
```python
"""SQLAlchemy database engine and session management (SQLite local + PostgreSQL production)."""

from __future__ import annotations

from sqlalchemy import create_engine, event
from sqlalchemy.orm import declarative_base, sessionmaker

from backend.config import settings

connect_args = {}
if settings.database_url.startswith("sqlite"):
    connect_args = {"check_same_thread": False}

engine = create_engine(
    settings.database_url,
    connect_args=connect_args,
    future=True,
    pool_pre_ping=True,
)

if settings.database_url.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON;")
        cursor.close()


SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
Base = declarative_base()


def get_db():
    """FastAPI dependency yielding a scoped database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

```

## `backend/main.py`
```python
"""FastAPI application entry point for NyayAI – Smart Legal Assistant."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.config import BASE_DIR, settings
from backend.database import Base, SessionLocal, engine
from backend.routers import (
    ai,
    auth,
    calendar,
    cases,
    clients,
    dashboard,
    documents,
    drafts,
    notifications,
    reports,
    research,
    search,
)
from backend.seed_data import seed_demo_data
from backend.services.calendar_service import run_reminder_notification_sweep
from backend.services.i18n_service import list_supported_languages

FRONTEND_DIR = BASE_DIR / "frontend"


async def _reminder_background_worker():
    """Periodic background job sweeping due hearing reminders into notifications."""
    while True:
        try:
            with SessionLocal() as db:
                run_reminder_notification_sweep(db)
        except Exception:
            pass
        await asyncio.sleep(300)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    if settings.database_url.startswith("sqlite"):
        with engine.connect() as conn:
            cols = [r[1] for r in conn.exec_driver_sql("PRAGMA table_info(users);").fetchall()]
            if "preferred_language" not in cols:
                conn.exec_driver_sql("ALTER TABLE users ADD COLUMN preferred_language VARCHAR(10) DEFAULT 'en';")
                conn.commit()
    with SessionLocal() as db:
        seed_demo_data(db)
        run_reminder_notification_sweep(db)
    task = asyncio.create_task(_reminder_background_worker())
    try:
        yield
    finally:
        task.cancel()


app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description="AI-Powered Advocate Case Management & Indian Legal Research Assistant",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for router_mod in [
    auth.router,
    dashboard.router,
    cases.router,
    clients.router,
    documents.router,
    calendar.router,
    ai.router,
    research.router,
    drafts.router,
    notifications.router,
    search.router,
    reports.router,
]:
    app.include_router(router_mod)


@app.get("/api/health")
def health():
    return {"status": "ok", "app": settings.app_name}


@app.get("/api/i18n/languages")
def get_languages():
    return list_supported_languages()


if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.get("/", include_in_schema=False)
def serve_spa():
    index_path = FRONTEND_DIR / "index.html"
    if index_path.exists():
        return FileResponse(str(index_path))
    return {"message": "NyayAI API is running. Frontend index.html not found."}

```

## `backend/models.py`
```python
"""SQLAlchemy 2.0 ORM models for NyayAI – Smart Legal Assistant."""

from __future__ import annotations

import uuid
from datetime import date, datetime, timezone

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.database import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Workspace(Base):
    __tablename__ = "workspaces"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    workspace_type: Mapped[str] = mapped_column(String(30), default="individual")  # individual | law_firm
    firm_reg_number: Mapped[str | None] = mapped_column(String(100))
    bar_council_id: Mapped[str | None] = mapped_column(String(100))
    primary_court: Mapped[str | None] = mapped_column(String(200))
    address: Mapped[str | None] = mapped_column(Text)
    dpdp_consent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ai_training_opt_in: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), index=True)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    email: Mapped[str] = mapped_column(String(200), unique=True, nullable=False, index=True)
    mobile: Mapped[str] = mapped_column(String(20), nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    role: Mapped[str] = mapped_column(String(20), default="advocate")  # advocate | associate | clerk | admin
    bar_enrolment_no: Mapped[str | None] = mapped_column(String(100))
    specialization: Mapped[str | None] = mapped_column(String(200))
    courts_practiced: Mapped[str | None] = mapped_column(Text)
    email_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    mobile_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    preferred_language: Mapped[str] = mapped_column(String(10), default="en")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    workspace: Mapped[Workspace] = relationship("Workspace")


class RevokedToken(Base):
    __tablename__ = "revoked_tokens"

    jti: Mapped[str] = mapped_column(String(64), primary_key=True)
    expires_at: Mapped[int] = mapped_column(Integer, nullable=False)


class VerificationToken(Base):
    __tablename__ = "verification_tokens"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True)
    purpose: Mapped[str] = mapped_column(String(30), nullable=False)  # email_verify | mobile_verify | password_reset
    token_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class Client(Base):
    __tablename__ = "clients"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), index=True)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    mobile: Mapped[str] = mapped_column(String(25), nullable=False)
    email: Mapped[str | None] = mapped_column(String(200))
    address: Mapped[str | None] = mapped_column(Text)
    id_type: Mapped[str | None] = mapped_column(String(50))
    encrypted_id_details: Mapped[str | None] = mapped_column(Text)
    encrypted_notes: Mapped[str | None] = mapped_column(Text)
    total_fee_agreed: Mapped[float] = mapped_column(Float, default=0.0)
    fee_paid: Mapped[float] = mapped_column(Float, default=0.0)
    payment_notes: Mapped[str | None] = mapped_column(Text)
    dpdp_consent_obtained: Mapped[bool] = mapped_column(Boolean, default=True)
    created_by: Mapped[str | None] = mapped_column(String(36))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class ClientMeeting(Base):
    __tablename__ = "client_meetings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), index=True)
    client_id: Mapped[str] = mapped_column(String(36), ForeignKey("clients.id", ondelete="CASCADE"), index=True)
    meeting_date: Mapped[str] = mapped_column(String(40), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    action_items: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[str | None] = mapped_column(String(36))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class Case(Base):
    __tablename__ = "cases"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), index=True)
    client_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("clients.id", ondelete="SET NULL"), index=True)
    case_title: Mapped[str] = mapped_column(String(300), nullable=False)
    case_number: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    cnr_number: Mapped[str | None] = mapped_column(String(32), index=True)
    case_type: Mapped[str] = mapped_column(String(100), nullable=False)
    court_name: Mapped[str] = mapped_column(String(250), nullable=False)
    court_location: Mapped[str | None] = mapped_column(String(200))
    judge_name: Mapped[str | None] = mapped_column(String(150))
    petitioner_name: Mapped[str] = mapped_column(String(250), nullable=False)
    respondent_name: Mapped[str] = mapped_column(String(250), nullable=False)
    client_name: Mapped[str] = mapped_column(String(200), nullable=False)
    opposite_party_name: Mapped[str | None] = mapped_column(String(250))
    advocate_name: Mapped[str] = mapped_column(String(200), nullable=False)
    filing_date: Mapped[date | None] = mapped_column(Date)
    next_hearing_date: Mapped[date | None] = mapped_column(Date, index=True)
    previous_hearing_date: Mapped[date | None] = mapped_column(Date)
    case_status: Mapped[str] = mapped_column(String(60), default="Pending")  # Active | Pending | Hearing Scheduled | Reserved for Order | Disposed
    case_category: Mapped[str] = mapped_column(String(100), default="Civil")
    relevant_sections: Mapped[str | None] = mapped_column(Text)
    case_description: Mapped[str | None] = mapped_column(Text)
    important_notes: Mapped[str | None] = mapped_column(Text)
    retrieval_source: Mapped[str | None] = mapped_column(String(200))
    retrieved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    retrieved_payload_json: Mapped[str | None] = mapped_column(Text)
    is_sample_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    created_by: Mapped[str | None] = mapped_column(String(36))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class Hearing(Base):
    __tablename__ = "hearings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), index=True)
    case_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("cases.id", ondelete="CASCADE"), index=True)
    event_type: Mapped[str] = mapped_column(String(40), default="court_hearing")  # court_hearing | filing_deadline | client_meeting | personal_task
    title: Mapped[str] = mapped_column(String(250), nullable=False)
    hearing_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    hearing_time: Mapped[str | None] = mapped_column(String(20))
    court_room: Mapped[str | None] = mapped_column(String(120))
    purpose: Mapped[str | None] = mapped_column(Text)
    outcome_notes: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(120), default="Manual Entry")
    is_completed: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class TaskReminder(Base):
    __tablename__ = "tasks_reminders"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), index=True)
    case_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("cases.id", ondelete="CASCADE"), index=True)
    hearing_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("hearings.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(250), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    due_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    priority: Mapped[str] = mapped_column(String(20), default="Medium")  # High | Medium | Low
    reminder_offset: Mapped[int | None] = mapped_column(Integer)  # 7, 3, 1, 0
    status: Mapped[str] = mapped_column(String(20), default="Pending")  # Pending | Completed
    notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    assigned_to: Mapped[str | None] = mapped_column(String(36))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), index=True)
    case_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("cases.id", ondelete="CASCADE"), index=True)
    client_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("clients.id", ondelete="SET NULL"))
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_path: Mapped[str] = mapped_column(Text, nullable=False)
    mime_type: Mapped[str | None] = mapped_column(String(120))
    file_size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    sha256_checksum: Mapped[str | None] = mapped_column(String(64))
    category: Mapped[str] = mapped_column(String(80), default="Other")
    notes: Mapped[str | None] = mapped_column(Text)
    extracted_text: Mapped[str | None] = mapped_column(Text)
    extracted_entities_json: Mapped[str | None] = mapped_column(Text)
    ai_summary: Mapped[str | None] = mapped_column(Text)
    uploaded_by: Mapped[str | None] = mapped_column(String(36))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class CaseAnalysis(Base):
    __tablename__ = "case_analyses"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), index=True)
    case_id: Mapped[str] = mapped_column(String(36), ForeignKey("cases.id", ondelete="CASCADE"), index=True)
    version_no: Mapped[int] = mapped_column(Integer, default=1)
    provider_mode: Mapped[str] = mapped_column(String(80), default="Local Verified Legal RAG")
    analysis_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_by: Mapped[str | None] = mapped_column(String(36))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class AIConversation(Base):
    __tablename__ = "ai_conversations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), index=True)
    case_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("cases.id", ondelete="SET NULL"), index=True)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"))
    role: Mapped[str] = mapped_column(String(20), nullable=False)  # user | assistant
    message_text: Mapped[str] = mapped_column(Text, nullable=False)
    structured_json: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class LegalDraft(Base):
    __tablename__ = "legal_drafts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), index=True)
    case_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("cases.id", ondelete="SET NULL"), index=True)
    template_type: Mapped[str] = mapped_column(String(100), nullable=False)
    title: Mapped[str] = mapped_column(String(250), nullable=False)
    content_markdown: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(40), default="draft_pending_review")  # draft_pending_review | approved_by_advocate
    approved_by: Mapped[str | None] = mapped_column(String(36))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[str | None] = mapped_column(String(36))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[str | None] = mapped_column(String(36))
    case_id: Mapped[str | None] = mapped_column(String(36))
    category: Mapped[str] = mapped_column(String(60), default="hearing_reminder")
    title: Mapped[str] = mapped_column(String(250), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)
    channel: Mapped[str] = mapped_column(String(30), default="in_app")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    workspace_id: Mapped[str | None] = mapped_column(String(36), index=True)
    user_id: Mapped[str | None] = mapped_column(String(36))
    user_email: Mapped[str | None] = mapped_column(String(200))
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(80), nullable=False)
    resource_id: Mapped[str | None] = mapped_column(String(100))
    details: Mapped[str | None] = mapped_column(Text)
    ip_address: Mapped[str | None] = mapped_column(String(60))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

```

## `backend/routers/__init__.py`
```python
"""API routers for NyayAI."""

```

## `backend/routers/ai.py`
```python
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

```

## `backend/routers/auth.py`
```python
"""Authentication, verification, RBAC, profile, and DPDP Act 2023 compliance endpoints."""

from __future__ import annotations

import json
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from backend.config import settings
from backend.database import get_db
from backend.models import (
    AuditLog,
    Case,
    Client,
    Document,
    LegalDraft,
    RevokedToken,
    User,
    VerificationToken,
    Workspace,
)
from backend.schemas import (
    ForgotPasswordRequest,
    LoginRequest,
    ProfileUpdateRequest,
    RegisterRequest,
    ResetPasswordRequest,
    TeamMemberCreateRequest,
    VerifyOTPRequest,
)
from backend.security import (
    ROLE_PERMISSIONS,
    create_access_token,
    get_current_user,
    hash_otp,
    hash_password,
    require_permission,
    verify_password,
)
from backend.services.audit_service import log_audit

router = APIRouter(prefix="/api/auth", tags=["Authentication & Security"])


def _serialize_user(user: User, ws: Workspace) -> dict:
    return {
        "id": user.id,
        "workspace_id": user.workspace_id,
        "full_name": user.full_name,
        "email": user.email,
        "mobile": user.mobile,
        "role": user.role,
        "permissions": sorted(ROLE_PERMISSIONS.get(user.role, set())),
        "bar_enrolment_no": user.bar_enrolment_no,
        "specialization": user.specialization,
        "courts_practiced": user.courts_practiced,
        "email_verified": user.email_verified,
        "mobile_verified": user.mobile_verified,
        "preferred_language": getattr(user, "preferred_language", "en") or "en",
        "workspace": {
            "id": ws.id,
            "name": ws.name,
            "workspace_type": ws.workspace_type,
            "firm_reg_number": ws.firm_reg_number,
            "bar_council_id": ws.bar_council_id,
            "primary_court": ws.primary_court,
            "address": ws.address,
            "ai_training_opt_in": ws.ai_training_opt_in,
            "dpdp_consent_at": ws.dpdp_consent_at.isoformat() if ws.dpdp_consent_at else None,
        },
    }


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(req: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    email_norm = req.email.strip().lower()
    if db.query(User).filter(User.email == email_norm).first():
        raise HTTPException(status_code=400, detail="An account with this email already exists.")
    if req.role not in {"advocate", "associate", "clerk", "admin"}:
        raise HTTPException(status_code=400, detail="Invalid role selected.")
    if not req.dpdp_consent:
        raise HTTPException(status_code=400, detail="DPDP Act 2023 consent is required to create a workspace.")

    now = datetime.now(timezone.utc)
    ws = Workspace(
        name=req.workspace_name.strip(),
        workspace_type="law_firm" if req.workspace_type == "law_firm" else "individual",
        firm_reg_number=req.firm_reg_number,
        bar_council_id=req.bar_enrolment_no,
        primary_court=req.courts_practiced,
        dpdp_consent_at=now,
        ai_training_opt_in=False,
    )
    db.add(ws)
    db.flush()

    user = User(
        workspace_id=ws.id,
        full_name=req.full_name.strip(),
        email=email_norm,
        mobile=req.mobile.strip(),
        password_hash=hash_password(req.password),
        role=req.role,
        bar_enrolment_no=req.bar_enrolment_no,
        specialization=req.specialization,
        courts_practiced=req.courts_practiced,
        preferred_language=(req.preferred_language or "en")[:10],
        email_verified=False,
        mobile_verified=False,
        last_login_at=now,
    )
    db.add(user)
    db.flush()

    # Generate initial email & mobile verification OTPs
    email_otp = f"{secrets.randbelow(900000) + 100000}"
    mobile_otp = f"{secrets.randbelow(900000) + 100000}"
    db.add_all([
        VerificationToken(
            user_id=user.id,
            purpose="email_verify",
            token_hash=hash_otp(email_otp),
            expires_at=now + timedelta(minutes=30),
        ),
        VerificationToken(
            user_id=user.id,
            purpose="mobile_verify",
            token_hash=hash_otp(mobile_otp),
            expires_at=now + timedelta(minutes=30),
        ),
    ])
    db.commit()

    token, exp = create_access_token(user.id, ws.id, user.role)
    log_audit(
        db,
        action="REGISTER_WORKSPACE",
        resource_type="workspace",
        resource_id=ws.id,
        workspace_id=ws.id,
        user_id=user.id,
        user_email=user.email,
        details=f"Registered {ws.workspace_type} workspace ({user.role})",
        request=request,
    )
    resp = {
        "access_token": token,
        "expires_at": exp,
        "user": _serialize_user(user, ws),
        "verification_notice": "Email & mobile OTP generated. Configure SMTP/Twilio in .env for live delivery.",
    }
    if settings.app_env != "production":
        resp["dev_otp_preview"] = {"email_otp": email_otp, "mobile_otp": mobile_otp}
    return resp


@router.post("/login")
def login(req: LoginRequest, request: Request, db: Session = Depends(get_db)):
    email_norm = req.email.strip().lower()
    user = db.query(User).filter(User.email == email_norm, User.is_active.is_(True)).first()
    if not user or not verify_password(req.password, user.password_hash):
        log_audit(
            db,
            action="LOGIN_FAILED",
            resource_type="auth",
            user_email=email_norm,
            details="Invalid credentials",
            request=request,
        )
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")

    user.last_login_at = datetime.now(timezone.utc)
    db.commit()
    ws = db.query(Workspace).filter(Workspace.id == user.workspace_id).first()
    token, exp = create_access_token(user.id, user.workspace_id, user.role)
    log_audit(
        db,
        action="LOGIN_SUCCESS",
        resource_type="auth",
        resource_id=user.id,
        workspace_id=user.workspace_id,
        user_id=user.id,
        user_email=user.email,
        request=request,
    )
    return {"access_token": token, "expires_at": exp, "user": _serialize_user(user, ws)}


@router.post("/logout")
def logout(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    jti = getattr(request.state, "token_jti", None)
    exp = getattr(request.state, "token_exp", 0)
    if jti and not db.query(RevokedToken).filter(RevokedToken.jti == jti).first():
        db.add(RevokedToken(jti=jti, expires_at=int(exp)))
        db.commit()
    log_audit(
        db,
        action="LOGOUT",
        resource_type="auth",
        resource_id=user.id,
        workspace_id=user.workspace_id,
        user_id=user.id,
        user_email=user.email,
        request=request,
    )
    return {"message": "Logged out securely."}


@router.post("/forgot-password")
def forgot_password(req: ForgotPasswordRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == req.email.strip().lower()).first()
    if not user:
        return {"message": "If an account exists for that email, a reset OTP has been issued."}
    code = f"{secrets.randbelow(900000) + 100000}"
    db.add(
        VerificationToken(
            user_id=user.id,
            purpose="password_reset",
            token_hash=hash_otp(code),
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=20),
        )
    )
    db.commit()
    out = {"message": "Password reset OTP generated."}
    if settings.app_env != "production":
        out["dev_otp_preview"] = code
    return out


@router.post("/reset-password")
def reset_password(req: ResetPasswordRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == req.email.strip().lower()).first()
    if not user:
        raise HTTPException(status_code=400, detail="Invalid email or OTP.")
    now = datetime.now(timezone.utc)
    rec = (
        db.query(VerificationToken)
        .filter(
            VerificationToken.user_id == user.id,
            VerificationToken.purpose == "password_reset",
            VerificationToken.used_at.is_(None),
        )
        .order_by(VerificationToken.created_at.desc())
        .first()
    )
    if not rec or rec.token_hash != hash_otp(req.otp_code.strip()) or rec.expires_at.replace(tzinfo=timezone.utc) < now:
        raise HTTPException(status_code=400, detail="Invalid or expired OTP.")
    rec.used_at = now
    user.password_hash = hash_password(req.new_password)
    db.commit()
    log_audit(db, action="PASSWORD_RESET", resource_type="user", resource_id=user.id, workspace_id=user.workspace_id, user_id=user.id, user_email=user.email)
    return {"message": "Password updated successfully. You may now log in."}


@router.post("/send-otp")
def send_verification_otp(purpose: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if purpose not in {"email_verify", "mobile_verify"}:
        raise HTTPException(status_code=400, detail="Purpose must be email_verify or mobile_verify.")
    code = f"{secrets.randbelow(900000) + 100000}"
    db.add(
        VerificationToken(
            user_id=user.id,
            purpose=purpose,
            token_hash=hash_otp(code),
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=20),
        )
    )
    db.commit()
    out = {"message": f"Verification OTP dispatched for {purpose}."}
    if settings.app_env != "production":
        out["dev_otp_preview"] = code
    return out


@router.post("/verify-otp")
def verify_otp(req: VerifyOTPRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if req.purpose not in {"email_verify", "mobile_verify"}:
        raise HTTPException(status_code=400, detail="Invalid verification purpose.")
    now = datetime.now(timezone.utc)
    rec = (
        db.query(VerificationToken)
        .filter(
            VerificationToken.user_id == user.id,
            VerificationToken.purpose == req.purpose,
            VerificationToken.used_at.is_(None),
        )
        .order_by(VerificationToken.created_at.desc())
        .first()
    )
    if not rec or rec.token_hash != hash_otp(req.otp_code.strip()) or rec.expires_at.replace(tzinfo=timezone.utc) < now:
        raise HTTPException(status_code=400, detail="Invalid or expired OTP code.")
    rec.used_at = now
    if req.purpose == "email_verify":
        user.email_verified = True
    else:
        user.mobile_verified = True
    db.commit()
    ws = db.query(Workspace).filter(Workspace.id == user.workspace_id).first()
    return {"message": "Verification successful.", "user": _serialize_user(user, ws)}


@router.get("/me")
def get_profile(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ws = db.query(Workspace).filter(Workspace.id == user.workspace_id).first()
    return _serialize_user(user, ws)


@router.put("/me")
def update_profile(req: ProfileUpdateRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ws = db.query(Workspace).filter(Workspace.id == user.workspace_id).first()
    for field in ["full_name", "mobile", "bar_enrolment_no", "specialization", "courts_practiced", "preferred_language"]:
        val = getattr(req, field)
        if val is not None:
            setattr(user, field, val)
    if user.role in {"advocate", "admin"}:
        if req.workspace_name is not None:
            ws.name = req.workspace_name
        if req.workspace_type in {"individual", "law_firm"}:
            ws.workspace_type = req.workspace_type
        if req.firm_reg_number is not None:
            ws.firm_reg_number = req.firm_reg_number
        if req.primary_court is not None:
            ws.primary_court = req.primary_court
        if req.address is not None:
            ws.address = req.address
        if req.ai_training_opt_in is not None:
            ws.ai_training_opt_in = req.ai_training_opt_in
    db.commit()
    log_audit(db, action="UPDATE_PROFILE", resource_type="user", resource_id=user.id, workspace_id=user.workspace_id, user_id=user.id, user_email=user.email)
    return _serialize_user(user, ws)


@router.get("/team")
def list_team_members(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    members = db.query(User).filter(User.workspace_id == user.workspace_id).order_by(User.created_at.asc()).all()
    return [
        {
            "id": m.id,
            "full_name": m.full_name,
            "email": m.email,
            "mobile": m.mobile,
            "role": m.role,
            "bar_enrolment_no": m.bar_enrolment_no,
            "email_verified": m.email_verified,
            "mobile_verified": m.mobile_verified,
            "is_active": m.is_active,
        }
        for m in members
    ]


@router.post("/team", status_code=status.HTTP_201_CREATED)
def add_team_member(
    req: TeamMemberCreateRequest,
    user: User = Depends(require_permission("manage_users")),
    db: Session = Depends(get_db),
):
    email_norm = req.email.strip().lower()
    if db.query(User).filter(User.email == email_norm).first():
        raise HTTPException(status_code=400, detail="Email already registered.")
    if req.role not in {"advocate", "associate", "clerk", "admin"}:
        raise HTTPException(status_code=400, detail="Invalid role.")
    member = User(
        workspace_id=user.workspace_id,
        full_name=req.full_name.strip(),
        email=email_norm,
        mobile=req.mobile.strip(),
        password_hash=hash_password(req.password),
        role=req.role,
        bar_enrolment_no=req.bar_enrolment_no,
    )
    db.add(member)
    db.commit()
    log_audit(db, action="ADD_TEAM_MEMBER", resource_type="user", resource_id=member.id, workspace_id=user.workspace_id, user_id=user.id, user_email=user.email, details=f"Added {member.email} as {member.role}")
    return {"id": member.id, "full_name": member.full_name, "email": member.email, "role": member.role}


@router.get("/dpdp-export")
def export_workspace_backup(
    user: User = Depends(require_permission("export_dpdp")),
    db: Session = Depends(get_db),
):
    """DPDP Act 2023 compliant workspace data backup & portability export (JSON)."""
    ws = db.query(Workspace).filter(Workspace.id == user.workspace_id).first()
    cases = db.query(Case).filter(Case.workspace_id == user.workspace_id).all()
    clients = db.query(Client).filter(Client.workspace_id == user.workspace_id).all()
    docs = db.query(Document).filter(Document.workspace_id == user.workspace_id).all()
    drafts = db.query(LegalDraft).filter(LegalDraft.workspace_id == user.workspace_id).all()
    payload = {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "compliance_standard": "Digital Personal Data Protection Act, 2023 (India)",
        "workspace": {"id": ws.id, "name": ws.name, "type": ws.workspace_type},
        "cases": [{"id": c.id, "case_number": c.case_number, "cnr_number": c.cnr_number, "case_title": c.case_title, "court_name": c.court_name, "case_status": c.case_status} for c in cases],
        "clients": [{"id": cl.id, "full_name": cl.full_name, "mobile": cl.mobile, "email": cl.email, "dpdp_consent_obtained": cl.dpdp_consent_obtained} for cl in clients],
        "documents": [{"id": d.id, "filename": d.filename, "category": d.category, "sha256_checksum": d.sha256_checksum} for d in docs],
        "drafts": [{"id": dr.id, "title": dr.title, "template_type": dr.template_type, "status": dr.status} for dr in drafts],
    }
    log_audit(db, action="DPDP_DATA_EXPORT", resource_type="workspace", resource_id=ws.id, workspace_id=ws.id, user_id=user.id, user_email=user.email)
    return JSONResponse(
        content=payload,
        headers={"Content-Disposition": f'attachment; filename="nyayai_backup_{ws.id[:8]}.json"'},
    )

```

## `backend/routers/calendar.py`
```python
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

```

## `backend/routers/cases.py`
```python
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

```

## `backend/routers/clients.py`
```python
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

```

## `backend/routers/dashboard.py`
```python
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

```

## `backend/routers/documents.py`
```python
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

```

## `backend/routers/drafts.py`
```python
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

```

## `backend/routers/notifications.py`
```python
"""Notification Center endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import Notification, User
from backend.security import get_current_user
from backend.services.calendar_service import run_reminder_notification_sweep

router = APIRouter(prefix="/api/notifications", tags=["Notifications"])


@router.get("")
def list_notifications(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    run_reminder_notification_sweep(db, user.workspace_id)
    rows = (
        db.query(Notification)
        .filter(Notification.workspace_id == user.workspace_id)
        .order_by(Notification.created_at.desc())
        .limit(40)
        .all()
    )
    return [
        {
            "id": n.id,
            "case_id": n.case_id,
            "category": n.category,
            "title": n.title,
            "message": n.message,
            "is_read": n.is_read,
            "channel": n.channel,
            "created_at": n.created_at.isoformat(),
        }
        for n in rows
    ]


@router.patch("/{notif_id}/read")
def mark_read(notif_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    n = db.query(Notification).filter(Notification.id == notif_id, Notification.workspace_id == user.workspace_id).first()
    if n:
        n.is_read = True
        db.commit()
    return {"ok": True}


@router.post("/mark-all-read")
def mark_all_read(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.query(Notification).filter(
        Notification.workspace_id == user.workspace_id,
        Notification.is_read.is_(False),
    ).update({"is_read": True})
    db.commit()
    return {"ok": True}

```

## `backend/routers/reports.py`
```python
"""Practice Reports, Audit Logs, and Integration Status."""

from __future__ import annotations

from collections import Counter

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.config import settings
from backend.database import get_db
from backend.models import AuditLog, Case, Client, Document, LegalDraft, User
from backend.security import get_current_user, require_permission

router = APIRouter(prefix="/api/reports", tags=["Reports & Audit"])


@router.get("/practice")
def practice_report(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    wid = user.workspace_id
    cases = db.query(Case).filter(Case.workspace_id == wid).all()
    clients = db.query(Client).filter(Client.workspace_id == wid).all()
    docs = db.query(Document).filter(Document.workspace_id == wid).all()
    drafts = db.query(LegalDraft).filter(LegalDraft.workspace_id == wid).all()

    total_agreed = sum(float(c.total_fee_agreed or 0) for c in clients)
    total_paid = sum(float(c.fee_paid or 0) for c in clients)
    cat_counts = Counter(c.case_category for c in cases)
    doc_counts = Counter(d.category for d in docs)

    return {
        "summary": {
            "total_cases": len(cases),
            "disposed_cases": sum(1 for c in cases if c.case_status.lower() == "disposed"),
            "total_clients": len(clients),
            "total_documents": len(docs),
            "total_drafts": len(drafts),
            "approved_drafts": sum(1 for d in drafts if d.status == "approved_by_advocate"),
            "total_fee_agreed": round(total_agreed, 2),
            "total_fee_paid": round(total_paid, 2),
            "total_fee_outstanding": round(max(0.0, total_agreed - total_paid), 2),
        },
        "cases_by_category": [{"label": k, "value": v} for k, v in cat_counts.items()],
        "documents_by_category": [{"label": k, "value": v} for k, v in doc_counts.items()],
        "integrations_status": {
            "database_backend": "PostgreSQL" if settings.database_url.startswith("postgresql") else "SQLite (Local Zero-Config)",
            "openai_configured": bool(settings.openai_api_key),
            "gemini_configured": bool(settings.gemini_api_key),
            "ecourts_api_configured": bool(settings.ecourts_api_key and settings.ecourts_api_base_url),
            "india_kanoon_configured": bool(settings.india_kanoon_api_token),
            "smtp_configured": bool(settings.smtp_host),
            "twilio_configured": bool(settings.twilio_account_sid),
            "google_calendar_oauth_configured": bool(settings.google_calendar_client_id),
            "external_ai_training_allowed": settings.allow_external_ai_training,
        },
    }


@router.get("/audit-logs")
def get_audit_logs(
    user: User = Depends(require_permission("view_audit")),
    db: Session = Depends(get_db),
):
    logs = (
        db.query(AuditLog)
        .filter(AuditLog.workspace_id == user.workspace_id)
        .order_by(AuditLog.created_at.desc())
        .limit(100)
        .all()
    )
    return [
        {
            "id": l.id,
            "user_email": l.user_email,
            "action": l.action,
            "resource_type": l.resource_type,
            "resource_id": l.resource_id,
            "details": l.details,
            "ip_address": l.ip_address,
            "created_at": l.created_at.isoformat(),
        }
        for l in logs
    ]

```

## `backend/routers/research.py`
```python
"""Indian Legal Research Engine API routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from backend.models import User
from backend.security import get_current_user
from backend.services.legal_research import search_indian_law

router = APIRouter(prefix="/api/research", tags=["Legal Research"])


@router.get("/search")
async def search_research(
    q: str = "",
    act_name: str = "",
    section: str = "",
    court_name: str = "",
    judge_name: str = "",
    year: int | None = None,
    citation: str = "",
    user: User = Depends(get_current_user),
):
    return await search_indian_law(
        query=q,
        act_name=act_name,
        section=section,
        court_name=court_name,
        judge_name=judge_name,
        year=year,
        citation=citation,
    )

```

## `backend/routers/search.py`
```python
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

```

## `backend/schemas.py`
```python
"""Pydantic v2 request and response schemas for NyayAI."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, Field


class RegisterRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=150)
    email: str = Field(..., min_length=5, max_length=200)
    mobile: str = Field(..., min_length=8, max_length=20)
    password: str = Field(..., min_length=8, max_length=128)
    workspace_name: str = Field(..., min_length=2, max_length=200)
    workspace_type: str = Field(default="individual")  # individual | law_firm
    role: str = Field(default="advocate")  # advocate | associate | clerk | admin
    bar_enrolment_no: str | None = None
    firm_reg_number: str | None = None
    specialization: str | None = None
    courts_practiced: str | None = None
    preferred_language: str = Field(default="en")
    dpdp_consent: bool = True


class LoginRequest(BaseModel):
    email: str
    password: str


class ForgotPasswordRequest(BaseModel):
    email: str


class ResetPasswordRequest(BaseModel):
    email: str
    otp_code: str
    new_password: str = Field(..., min_length=8, max_length=128)


class VerifyOTPRequest(BaseModel):
    purpose: str  # email_verify | mobile_verify
    otp_code: str


class ProfileUpdateRequest(BaseModel):
    full_name: str | None = None
    mobile: str | None = None
    bar_enrolment_no: str | None = None
    specialization: str | None = None
    courts_practiced: str | None = None
    preferred_language: str | None = None
    workspace_name: str | None = None
    workspace_type: str | None = None
    firm_reg_number: str | None = None
    primary_court: str | None = None
    address: str | None = None
    ai_training_opt_in: bool | None = None


class TeamMemberCreateRequest(BaseModel):
    full_name: str
    email: str
    mobile: str
    password: str = Field(..., min_length=8)
    role: str = Field(default="associate")
    bar_enrolment_no: str | None = None


class CaseCreateUpdate(BaseModel):
    client_id: str | None = None
    case_title: str = Field(..., min_length=2, max_length=300)
    case_number: str = Field(..., min_length=1, max_length=100)
    cnr_number: str | None = None
    case_type: str = Field(..., min_length=1, max_length=100)
    court_name: str = Field(..., min_length=2, max_length=250)
    court_location: str | None = None
    judge_name: str | None = None
    petitioner_name: str = Field(..., min_length=1, max_length=250)
    respondent_name: str = Field(..., min_length=1, max_length=250)
    client_name: str = Field(..., min_length=1, max_length=200)
    opposite_party_name: str | None = None
    advocate_name: str = Field(..., min_length=1, max_length=200)
    filing_date: date | None = None
    next_hearing_date: date | None = None
    previous_hearing_date: date | None = None
    case_status: str = Field(default="Pending")
    case_category: str = Field(default="Civil")
    relevant_sections: str | None = None
    case_description: str | None = None
    important_notes: str | None = None


class CaseRetrievalRequest(BaseModel):
    cnr_number: str | None = None
    case_number: str | None = None
    court_name: str | None = None
    court_level: str = Field(default="district")  # district | high_court | supreme_court | ecourts | india_kanoon
    year: int | None = None
    case_id: str | None = None


class ClientCreateUpdate(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=200)
    mobile: str = Field(..., min_length=8, max_length=25)
    email: str | None = None
    address: str | None = None
    id_type: str | None = None
    id_number: str | None = None
    notes: str | None = None
    total_fee_agreed: float = 0.0
    fee_paid: float = 0.0
    payment_notes: str | None = None
    dpdp_consent_obtained: bool = True


class ClientMeetingCreate(BaseModel):
    meeting_date: str
    summary: str
    action_items: str | None = None


class HearingCreate(BaseModel):
    case_id: str | None = None
    event_type: str = Field(default="court_hearing")
    title: str
    hearing_date: date
    hearing_time: str | None = None
    court_room: str | None = None
    purpose: str | None = None
    outcome_notes: str | None = None


class TaskCreateUpdate(BaseModel):
    case_id: str | None = None
    title: str
    description: str | None = None
    due_date: date
    priority: str = Field(default="Medium")
    status: str = Field(default="Pending")


class AIQueryRequest(BaseModel):
    case_id: str | None = None
    question: str = Field(..., min_length=2)
    language: str | None = None


class DraftGenerateRequest(BaseModel):
    case_id: str | None = None
    template_type: str
    title: str | None = None
    custom_instructions: str | None = None
    language: str | None = None


class DraftUpdateRequest(BaseModel):
    title: str | None = None
    content_markdown: str | None = None
    approve: bool | None = None


class DocumentNoteUpdate(BaseModel):
    category: str | None = None
    notes: str | None = None

```

## `backend/security.py`
```python
"""Security primitives: password hashing, JWT session tokens, Fernet encryption, and RBAC."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from typing import Any

from cryptography.fernet import Fernet, InvalidToken
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from backend.config import settings
from backend.database import get_db

_fernet = Fernet(settings.field_encryption_key.encode("ascii"))
_bearer = HTTPBearer(auto_error=False)

# Role capability matrix
ROLE_PERMISSIONS: dict[str, set[str]] = {
    "admin": {"read", "write", "delete", "approve_draft", "manage_users", "view_audit", "export_dpdp"},
    "advocate": {"read", "write", "delete", "approve_draft", "manage_users", "view_audit", "export_dpdp"},
    "associate": {"read", "write", "approve_draft"},
    "clerk": {"read", "write"},
}


def hash_password(password: str) -> str:
    """Hash password with PBKDF2-HMAC-SHA256 and random 16-byte salt."""
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 210_000)
    return f"pbkdf2_sha256$210000${base64.b64encode(salt).decode()}${base64.b64encode(dk).decode()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify password against stored PBKDF2 hash in constant time."""
    try:
        scheme, iter_str, salt_b64, dk_b64 = stored_hash.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(dk_b64)
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, int(iter_str))
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(val: str) -> bytes:
    padding = "=" * (-len(val) % 4)
    return base64.urlsafe_b64decode(val + padding)


def create_access_token(user_id: str, workspace_id: str, role: str, session_jti: str | None = None) -> tuple[str, int]:
    """Create a signed HS256 JWT with automatic session expiration."""
    now = int(time.time())
    exp = now + settings.session_expire_minutes * 60
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "sub": user_id,
        "wid": workspace_id,
        "role": role,
        "jti": session_jti or secrets.token_hex(12),
        "iat": now,
        "exp": exp,
    }
    signing_input = f"{_b64url_encode(json.dumps(header).encode())}.{_b64url_encode(json.dumps(payload).encode())}"
    sig = hmac.new(settings.jwt_secret_key.encode("utf-8"), signing_input.encode("ascii"), hashlib.sha256).digest()
    return f"{signing_input}.{_b64url_encode(sig)}", exp


def decode_access_token(token: str) -> dict[str, Any]:
    """Validate JWT signature and expiry."""
    try:
        parts = token.split(".")
        if len(parts) != 3:
            raise ValueError("Malformed token")
        signing_input = f"{parts[0]}.{parts[1]}"
        expected_sig = hmac.new(
            settings.jwt_secret_key.encode("utf-8"),
            signing_input.encode("ascii"),
            hashlib.sha256,
        ).digest()
        actual_sig = _b64url_decode(parts[2])
        if not hmac.compare_digest(expected_sig, actual_sig):
            raise ValueError("Invalid signature")
        payload = json.loads(_b64url_decode(parts[1]).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            raise ValueError("Session expired")
        return payload
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Authentication failed: {exc}",
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token",
        ) from exc


def encrypt_sensitive(value: str | None) -> str | None:
    """Encrypt sensitive client/case fields (PAN, Aadhaar, confidential notes) using Fernet AES."""
    if not value:
        return None
    return _fernet.encrypt(value.encode("utf-8")).decode("ascii")


def decrypt_sensitive(token: str | None) -> str | None:
    """Decrypt sensitive fields safely."""
    if not token:
        return None
    try:
        return _fernet.decrypt(token.encode("ascii")).decode("utf-8")
    except InvalidToken:
        return "[Encrypted value — key mismatch]"


def mask_identifier(value: str | None) -> str | None:
    """Mask sensitive ID numbers (e.g. ABCDE1234F -> ******234F) for safe display."""
    if not value:
        return None
    cleaned = value.strip()
    if len(cleaned) <= 4:
        return "*" * len(cleaned)
    return ("*" * (len(cleaned) - 4)) + cleaned[-4:]


def hash_otp(code: str) -> str:
    return hashlib.sha256(f"{code}:{settings.jwt_secret_key}".encode("utf-8")).hexdigest()


def get_current_user(
    request: Request,
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
):
    """Resolve authenticated active user and enforce revoked-token & workspace checks."""
    from backend.models import RevokedToken, User

    token = creds.credentials if creds else request.query_params.get("token")
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing authentication token")
    payload = decode_access_token(token)
    jti = payload.get("jti")
    if jti and db.query(RevokedToken).filter(RevokedToken.jti == jti).first():
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session has been logged out")

    user = db.query(User).filter(User.id == payload["sub"], User.is_active.is_(True)).first()
    if not user or user.workspace_id != payload.get("wid"):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid user or workspace")
    request.state.token_jti = jti
    request.state.token_exp = payload.get("exp")
    return user


def require_permission(permission: str):
    """Dependency enforcing role-based authorization."""
    def _checker(user=Depends(get_current_user)):
        allowed = ROLE_PERMISSIONS.get(user.role, set())
        if permission not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{user.role}' lacks '{permission}' permission",
            )
        return user
    return _checker

```

## `backend/seed_data.py`
```python
"""Realistic, clearly marked [SAMPLE DEMO] initial data for testing NyayAI."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from sqlalchemy.orm import Session

from backend.models import (
    Case,
    Client,
    ClientMeeting,
    Hearing,
    LegalDraft,
    Notification,
    TaskReminder,
    User,
    Workspace,
)
from backend.security import encrypt_sensitive, hash_password
from backend.services.calendar_service import ensure_hearing_reminders


def seed_demo_data(db: Session) -> None:
    """Seed sample workspace & demo data once on an empty database."""
    if db.query(User).first() is not None:
        return

    today = date.today()
    now = datetime.now(timezone.utc)

    # Workspace 1: Primary Demo Advocate Chamber
    ws1 = Workspace(
        name="Sharma & Associates Law Chambers [SAMPLE DEMO]",
        workspace_type="law_firm",
        firm_reg_number="DL/FIRM/2019/0482",
        bar_council_id="D/2145/2014",
        primary_court="High Court of Delhi & District Courts",
        address="Chamber 412, Lawyers Chambers Block-II, Delhi High Court, New Delhi - 110003",
        dpdp_consent_at=now,
        ai_training_opt_in=False,
    )
    db.add(ws1)
    db.flush()

    adv1 = User(
        workspace_id=ws1.id,
        full_name="Adv. Vikramaditya Sharma",
        email="advocate@nyayai.in",
        mobile="+91-9811001122",
        password_hash=hash_password("NyayAI@2026"),
        role="advocate",
        bar_enrolment_no="D/2145/2014",
        specialization="Commercial Litigation, Criminal Bail & Constitutional Writs",
        courts_practiced="Supreme Court of India, High Court of Delhi, Tis Hazari & Saket Courts",
        email_verified=True,
        mobile_verified=True,
    )
    assoc1 = User(
        workspace_id=ws1.id,
        full_name="Adv. Ananya Iyer (Associate)",
        email="associate@nyayai.in",
        mobile="+91-9811003344",
        password_hash=hash_password("NyayAI@2026"),
        role="associate",
        bar_enrolment_no="D/5890/2021",
        specialization="NI Act 138, Civil Injunctions & Legal Research",
        courts_practiced="District Courts Delhi, NCLT New Delhi",
        email_verified=True,
        mobile_verified=True,
    )
    db.add_all([adv1, assoc1])
    db.flush()

    # Workspace 2: Completely Isolated Second Advocate (for multi-tenant privacy testing)
    ws2 = Workspace(
        name="Deshmukh Legal Practice [ISOLATED TEST WORKSPACE]",
        workspace_type="individual",
        bar_council_id="MAH/3912/2017",
        primary_court="Bombay High Court",
        address="Fort, Mumbai - 400001",
        dpdp_consent_at=now,
    )
    db.add(ws2)
    db.flush()
    adv2 = User(
        workspace_id=ws2.id,
        full_name="Adv. Rohan Deshmukh",
        email="advocate2@nyayai.in",
        mobile="+91-9820009988",
        password_hash=hash_password("NyayAI@2026"),
        role="advocate",
        bar_enrolment_no="MAH/3912/2017",
        specialization="Property & Arbitration",
        courts_practiced="High Court of Bombay",
        email_verified=True,
        mobile_verified=True,
    )
    db.add(adv2)
    db.flush()

    # Clients in Workspace 1
    c1 = Client(
        workspace_id=ws1.id,
        full_name="Apex Precision Components Pvt. Ltd. [SAMPLE DEMO]",
        mobile="+91-9818123456",
        email="legal@apexprecision.example.in",
        address="Plot 44, Okhla Industrial Estate Phase-III, New Delhi",
        id_type="PAN / CIN",
        encrypted_id_details=encrypt_sensitive("AABCA9876K / U29100DL2018PTC334120"),
        encrypted_notes=encrypt_sensitive("Retainer client; authorized signatory Sh. Arvind Kapoor (Director)."),
        total_fee_agreed=185000.0,
        fee_paid=125000.0,
        payment_notes="2nd tranche received via NEFT; final balance due on interim injunction order.",
        created_by=adv1.id,
    )
    c2 = Client(
        workspace_id=ws1.id,
        full_name="Mehta Textiles & Exports [SAMPLE DEMO]",
        mobile="+91-9820445566",
        email="rajesh@mehtatextiles.example.in",
        address="302 Kalbadevi Road, Mumbai - 400002",
        id_type="PAN",
        encrypted_id_details=encrypt_sensitive("AFZPM4412Q"),
        encrypted_notes=encrypt_sensitive("Original dishonoured cheques & return memos in chamber locker File #19."),
        total_fee_agreed=95000.0,
        fee_paid=70000.0,
        payment_notes="Balance Rs. 25,000 payable at final arguments.",
        created_by=adv1.id,
    )
    c3 = Client(
        workspace_id=ws1.id,
        full_name="Smt. Kavita Verma [SAMPLE DEMO]",
        mobile="+91-9910778899",
        email="kavita.verma@example.in",
        address="B-18, Greater Kailash Part-I, New Delhi",
        id_type="Aadhaar (Last 4)",
        encrypted_id_details=encrypt_sensitive("XXXX-XXXX-8421"),
        encrypted_notes=encrypt_sensitive("Sensitive family & property partition matter; keep strictly confidential."),
        total_fee_agreed=120000.0,
        fee_paid=120000.0,
        payment_notes="Full professional fee settled.",
        created_by=adv1.id,
    )
    db.add_all([c1, c2, c3])
    db.flush()

    db.add(
        ClientMeeting(
            workspace_id=ws1.id,
            client_id=c1.id,
            meeting_date=(today - timedelta(days=5)).isoformat(),
            summary="Reviewed purchase orders, ledger reconciliation, and WhatsApp delivery acknowledgments.",
            action_items="Prepare BSA Section 63 certificate for electronic invoices before next hearing.",
            created_by=adv1.id,
        )
    )

    # Cases in Workspace 1
    case1 = Case(
        workspace_id=ws1.id,
        client_id=c1.id,
        case_title="Apex Precision Components Pvt. Ltd. v. Horizon InfraTech LLP [SAMPLE DEMO]",
        case_number="CS (COMM) 412/2025",
        cnr_number="DLCT010045122025",
        case_type="Commercial Suit",
        court_name="District Judge (Commercial Court-02), Tis Hazari Courts",
        court_location="New Delhi",
        judge_name="Sh. R.K. Malhotra, DHJS",
        petitioner_name="Apex Precision Components Pvt. Ltd.",
        respondent_name="Horizon InfraTech LLP",
        client_name="Apex Precision Components Pvt. Ltd.",
        opposite_party_name="Horizon InfraTech LLP",
        advocate_name="Adv. Vikramaditya Sharma",
        filing_date=date(2025, 4, 18),
        previous_hearing_date=today - timedelta(days=14),
        next_hearing_date=today + timedelta(days=3),
        case_status="Hearing Scheduled",
        case_category="Commercial",
        relevant_sections="Order XXXIX Rules 1 & 2 CPC; Indian Contract Act Sec 73; Commercial Courts Act Sec 12A; BSA Sec 63",
        case_description=(
            "Suit for recovery of Rs. 48,60,000/- towards industrial machinery supplied under PO dated 12.01.2025 "
            "along with pendente lite interest and interim injunction restraining alienation of hypothecated plant assets."
        ),
        important_notes="[SAMPLE DEMO] File BSA Sec 63(4) certificate along with email confirmation compilation.",
        retrieval_source="NyayAI Sample Demo Registry",
        retrieved_at=now,
        is_sample_demo=True,
        created_by=adv1.id,
    )

    case2 = Case(
        workspace_id=ws1.id,
        client_id=c2.id,
        case_title="Mehta Textiles & Exports v. Siddharth Garments Pvt. Ltd. [SAMPLE DEMO]",
        case_number="C.C. No. 8931/SS/2024",
        cnr_number="MHMM020089312024",
        case_type="NI Act 138 Complaint",
        court_name="Metropolitan Magistrate Court, Ballard Pier",
        court_location="Mumbai",
        judge_name="Ms. Priya Deshmukh, MM",
        petitioner_name="Mehta Textiles & Exports",
        respondent_name="Siddharth Garments Pvt. Ltd.",
        client_name="Mehta Textiles & Exports",
        opposite_party_name="Siddharth Garments Pvt. Ltd.",
        advocate_name="Adv. Vikramaditya Sharma",
        filing_date=date(2024, 6, 22),
        previous_hearing_date=today - timedelta(days=10),
        next_hearing_date=today,  # Today's hearing!
        case_status="Active",
        case_category="Criminal / NI Act",
        relevant_sections="Negotiable Instruments Act 1881 Sec 138, Sec 141, Sec 143A",
        case_description=(
            "Cheque dishonour complaint for Rs. 14,50,000/- returned with memo 'Funds Insufficient'. "
            "Statutory demand notice served within 30 days; 20% interim compensation awarded under Sec 143A."
        ),
        important_notes="[SAMPLE DEMO] CW-1 cross-examination scheduled today at 11:30 AM.",
        retrieval_source="NyayAI Sample Demo Registry",
        retrieved_at=now,
        is_sample_demo=True,
        created_by=adv1.id,
    )

    case3 = Case(
        workspace_id=ws1.id,
        client_id=c3.id,
        case_title="Kavita Verma v. State (NCT of Delhi) & Anr. [SAMPLE DEMO]",
        case_number="BAIL APPLN. 1904/2026",
        cnr_number="DLHC010019042026",
        case_type="Anticipatory Bail",
        court_name="High Court of Delhi",
        court_location="New Delhi",
        judge_name="Hon'ble Mr. Justice S.N. Khanna",
        petitioner_name="Smt. Kavita Verma",
        respondent_name="State (NCT of Delhi) & Ors.",
        client_name="Smt. Kavita Verma",
        opposite_party_name="State (NCT of Delhi) / Complainant",
        advocate_name="Adv. Vikramaditya Sharma",
        filing_date=today - timedelta(days=25),
        previous_hearing_date=today - timedelta(days=6),
        next_hearing_date=today + timedelta(days=7),
        case_status="Pending",
        case_category="Criminal",
        relevant_sections="BNSS Sec 482 (Anticipatory Bail); BNS Sec 318(4), Sec 316; BNSS Sec 35; Article 21",
        case_description=(
            "Pre-arrest bail application arising out of commercial property MoU dispute converted into criminal FIR. "
            "Interim protection granted subject to joining investigation."
        ),
        important_notes="[SAMPLE DEMO] Rely on Sushila Aggarwal (2020) 5 SCC 1 and Arnesh Kumar / BNSS Sec 35 compliance.",
        is_sample_demo=True,
        created_by=adv1.id,
    )

    case4 = Case(
        workspace_id=ws1.id,
        client_id=c3.id,
        case_title="Kavita Verma v. Rajeev Malhotra [SAMPLE DEMO]",
        case_number="RFA 218/2024",
        cnr_number="DLHC010002182024",
        case_type="Regular First Appeal",
        court_name="High Court of Delhi",
        court_location="New Delhi",
        judge_name="Hon'ble Division Bench",
        petitioner_name="Smt. Kavita Verma",
        respondent_name="Rajeev Malhotra",
        client_name="Smt. Kavita Verma",
        opposite_party_name="Rajeev Malhotra",
        advocate_name="Adv. Vikramaditya Sharma",
        filing_date=date(2024, 2, 10),
        previous_hearing_date=today - timedelta(days=30),
        next_hearing_date=None,
        case_status="Disposed",
        case_category="Property / Civil",
        relevant_sections="Transfer of Property Act Sec 54; Specific Relief Act Sec 10; CPC Order XLI",
        case_description="Appeal concerning unregistered Agreement to Sell vs registered Sale Deed; disposed in client's favour relying on Suraj Lamp.",
        important_notes="[SAMPLE DEMO] Certified copy of final decree obtained.",
        is_sample_demo=True,
        created_by=adv1.id,
    )
    db.add_all([case1, case2, case3, case4])
    db.flush()

    # Isolated case in Workspace 2 (must NEVER leak to Workspace 1)
    db.add(
        Case(
            workspace_id=ws2.id,
            case_title="Confidential Matter — Deshmukh Chamber Only",
            case_number="ARB.P. 77/2026",
            cnr_number="MHHC010000772026",
            case_type="Arbitration Petition",
            court_name="High Court of Bombay",
            court_location="Mumbai",
            petitioner_name="Confidential Client A",
            respondent_name="Confidential Party B",
            client_name="Confidential Client A",
            advocate_name="Adv. Rohan Deshmukh",
            case_status="Active",
            case_category="Arbitration",
            relevant_sections="Arbitration & Conciliation Act Sec 11",
            is_sample_demo=True,
            created_by=adv2.id,
        )
    )

    # Hearings
    h1 = Hearing(
        workspace_id=ws1.id,
        case_id=case1.id,
        event_type="court_hearing",
        title="Arguments on Order XXXIX Rules 1 & 2 CPC",
        hearing_date=today + timedelta(days=3),
        hearing_time="10:30 AM",
        court_room="Room 204, Tis Hazari",
        purpose="Interim injunction & BSA Sec 63 compilation",
        source="Manual Entry [SAMPLE DEMO]",
    )
    h2 = Hearing(
        workspace_id=ws1.id,
        case_id=case2.id,
        event_type="court_hearing",
        title="Cross-Examination of CW-1 (NI Act Sec 138)",
        hearing_date=today,
        hearing_time="11:30 AM",
        court_room="Court No. 14, Ballard Pier",
        purpose="Complainant evidence & original cheque verification",
        source="Manual Entry [SAMPLE DEMO]",
    )
    h3 = Hearing(
        workspace_id=ws1.id,
        case_id=case3.id,
        event_type="court_hearing",
        title="Final Hearing on Anticipatory Bail (BNSS 482)",
        hearing_date=today + timedelta(days=7),
        hearing_time="02:15 PM",
        court_room="Court No. 28, Delhi High Court",
        purpose="Status report by IO & arguments on interim protection confirmation",
        source="Manual Entry [SAMPLE DEMO]",
    )
    h_past = Hearing(
        workspace_id=ws1.id,
        case_id=case1.id,
        event_type="court_hearing",
        title="Replication & Admission/Denial of Documents",
        hearing_date=today - timedelta(days=14),
        hearing_time="10:30 AM",
        court_room="Room 204, Tis Hazari",
        purpose="Completion of pleadings",
        outcome_notes="Replication taken on record; matter posted for interim stay arguments.",
        is_completed=True,
        source="Manual Entry [SAMPLE DEMO]",
    )
    db.add_all([h1, h2, h3, h_past])
    db.flush()

    # Auto reminders (7/3/1/0 days) + 1 overdue personal task
    ensure_hearing_reminders(db, workspace_id=ws1.id, case=case1, hearing=h1, hearing_date=h1.hearing_date, title_prefix=case1.case_number)
    ensure_hearing_reminders(db, workspace_id=ws1.id, case=case2, hearing=h2, hearing_date=h2.hearing_date, title_prefix=case2.case_number)
    ensure_hearing_reminders(db, workspace_id=ws1.id, case=case3, hearing=h3, hearing_date=h3.hearing_date, title_prefix=case3.case_number)

    db.add(
        TaskReminder(
            workspace_id=ws1.id,
            case_id=case1.id,
            title="File BSA Section 63(4) Electronic Evidence Certificate [SAMPLE DEMO]",
            description="Obtain signed certificate from IT Manager of Apex Precision for email invoices.",
            due_date=today - timedelta(days=1),
            priority="High",
            status="Pending",
        )
    )

    db.add(
        LegalDraft(
            workspace_id=ws1.id,
            case_id=case1.id,
            template_type="written_arguments",
            title="Written Submissions on Order XXXIX CPC — CS (COMM) 412/2025 [SAMPLE DEMO]",
            content_markdown=(
                "# IN THE COURT OF DISTRICT JUDGE (COMMERCIAL COURT-02), TIS HAZARI COURTS\n"
                "**CS (COMM) 412/2025** | CNR: `DLCT010045122025`\n\n"
                "## WRITTEN SUBMISSIONS ON BEHALF OF PLAINTIFF\n\n"
                "1. Plaintiff has established a strong *prima facie* case through signed Purchase Orders and GST invoices.\n"
                "2. Balance of convenience and irreparable injury favour preserving hypothecated assets pending trial "
                "(relying on *Wander Ltd. v. Antox India P. Ltd.*, 1990 Supp SCC 727).\n"
            ),
            status="draft_pending_review",
            created_by=adv1.id,
        )
    )

    db.add(
        Notification(
            workspace_id=ws1.id,
            case_id=case2.id,
            category="hearing_reminder",
            title="Today's Court Hearing: C.C. No. 8931/SS/2024",
            message="Cross-Examination of CW-1 at Metropolitan Magistrate Court, Ballard Pier (11:30 AM). [SAMPLE DEMO]",
            is_read=False,
        )
    )
    db.commit()

```

## `backend/services/__init__.py`
```python
"""Backend domain services for NyayAI."""

```

## `backend/services/ai_assistant.py`
```python
"""AI Legal Assistant & Case Analysis/Strategy Engine for Indian Advocates.

Principles:
1. Workspace-isolated: only reads cases/documents belonging to the requesting advocate's workspace.
2. Distinguishes explicitly between Verified Law, Legal Interpretation, and Suggested Strategy.
3. Never fabricates case citations, judgment names, or statutory provisions.
4. Supports OpenAI / Gemini APIs when configured, with a grounded Local Verified Indian Legal RAG fallback.
"""

from __future__ import annotations

import json
from typing import Any

import httpx

from backend.config import settings
from backend.models import Case, Document, Hearing
from backend.services.i18n_service import get_language_meta, get_regional_labels, normalize_lang
from backend.services.legal_research import VERIFIED_JUDGMENTS, VERIFIED_STATUTES, search_indian_law

MANDATORY_LEGAL_DISCLAIMER = (
    "AI Research Assistance Notice: This output is generated solely as legal research assistance for review "
    "and approval by a qualified advocate enrolled under the Advocates Act, 1961. It is not a substitute for "
    "independent professional legal judgment or verification of official court records."
)


def _gather_case_context(case: Case | None, docs: list[Document], hearings: list[Hearing]) -> str:
    if not case:
        return "No specific case selected (general Indian legal research mode)."
    doc_snippets = []
    for d in docs[:6]:
        excerpt = (d.extracted_text or "")[:600].replace("\n", " ")
        doc_snippets.append(f"- [{d.category}] {d.filename}: {excerpt}")
    hearing_lines = [
        f"- {h.hearing_date.isoformat()} ({h.event_type}): {h.title} | {h.purpose or ''} | Outcome: {h.outcome_notes or 'Pending'}"
        for h in hearings[:8]
    ]
    return (
        f"Case Title: {case.case_title}\n"
        f"Case Number: {case.case_number} | CNR: {case.cnr_number or 'Not provided'}\n"
        f"Category / Type: {case.case_category} / {case.case_type}\n"
        f"Court: {case.court_name} ({case.court_location or 'India'})\n"
        f"Judge: {case.judge_name or 'Not recorded'}\n"
        f"Petitioner: {case.petitioner_name} | Respondent: {case.respondent_name}\n"
        f"Client Represented: {case.client_name} | Opposite Party: {case.opposite_party_name or 'N/A'}\n"
        f"Status: {case.case_status}\n"
        f"Filing Date: {case.filing_date} | Previous Hearing: {case.previous_hearing_date} | Next Hearing: {case.next_hearing_date}\n"
        f"Relevant Sections: {case.relevant_sections or 'Not specified'}\n"
        f"Facts & Description: {case.case_description or 'Not provided'}\n"
        f"Advocate Notes: {case.important_notes or 'None'}\n"
        f"Hearing History:\n{chr(10).join(hearing_lines) if hearing_lines else 'None recorded'}\n"
        f"Uploaded Documents:\n{chr(10).join(doc_snippets) if doc_snippets else 'None uploaded'}"
    )


def _match_relevant_law(query_text: str, case: Case | None) -> tuple[list[dict], list[dict]]:
    corpus_q = " ".join(
        x for x in [
            query_text,
            case.case_category if case else "",
            case.case_type if case else "",
            case.relevant_sections if case else "",
            case.case_description if case else "",
        ] if x
    )
    q_low = corpus_q.lower()

    scored_statutes = []
    for s in VERIFIED_STATUTES:
        score = sum(3 for kw in s["keywords"] if kw in q_low)
        if s["section"].lower() in q_low or s["act_name"].split("(")[0].strip().lower() in q_low:
            score += 6
        if case and case.case_category.lower() in s["category"].lower():
            score += 2
        if score > 0:
            scored_statutes.append((score, s))
    scored_statutes.sort(key=lambda x: x[0], reverse=True)

    scored_judgments = []
    for j in VERIFIED_JUDGMENTS:
        score = sum(3 for kw in j["keywords"] if kw in q_low)
        if case and case.case_category.lower() in j["category"].lower():
            score += 2
        if score > 0:
            scored_judgments.append((score, j))
    scored_judgments.sort(key=lambda x: x[0], reverse=True)

    return [x[1] for x in scored_statutes[:4]], [x[1] for x in scored_judgments[:4]]


def _detect_intent(question: str) -> str:
    q = question.lower()
    if any(k in q for k in ["cross-exam", "cross exam", "questions for witness", "questionnaire"]):
        return "cross_examination"
    if any(k in q for k in ["strength", "weakness", "analyze", "swot", "merits"]):
        return "strengths_weaknesses"
    if any(k in q for k in ["defense", "defence", "counter", "rebut"]):
        return "defenses"
    if any(k in q for k in ["bail", "anticipatory", "custody", "arrest"]):
        return "bail"
    if any(k in q for k in ["document", "evidence", "required", "checklist"]):
        return "documents_required"
    if any(k in q for k in ["summarize", "summary", "history", "chronology"]):
        return "summary"
    if any(k in q for k in ["argument", "submission", "hearing"]):
        return "arguments"
    if any(k in q for k in ["judgment", "precedent", "citation", "supreme court", "high court"]):
        return "judgments"
    return "next_step"


async def _try_live_llm(system_prompt: str, user_prompt: str) -> tuple[str | None, str]:
    """Call OpenAI or Gemini API if configured, respecting zero-training privacy safeguards."""
    if settings.openai_api_key:
        base_url = (settings.llm_base_url or "https://api.openai.com/v1").rstrip("/")
        try:
            async with httpx.AsyncClient(timeout=25.0) as client:
                resp = await client.post(
                    f"{base_url}/chat/completions",
                    headers={"Authorization": f"Bearer {settings.openai_api_key}"},
                    json={
                        "model": settings.openai_model,
                        "temperature": 0.2,
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                    },
                )
                if resp.status_code == 200:
                    content = resp.json()["choices"][0]["message"]["content"]
                    return content, f"OpenAI ({settings.openai_model})"
        except Exception:
            pass

    if settings.gemini_api_key:
        try:
            url = (
                "https://generativelanguage.googleapis.com/v1beta/models/"
                f"gemini-2.0-flash:generateContent?key={settings.gemini_api_key}"
            )
            async with httpx.AsyncClient(timeout=25.0) as client:
                resp = await client.post(
                    url,
                    json={
                        "contents": [{"parts": [{"text": f"{system_prompt}\n\n{user_prompt}"}]}],
                        "generationConfig": {"temperature": 0.2},
                    },
                )
                if resp.status_code == 200:
                    data = resp.json()
                    text = data["candidates"][0]["content"]["parts"][0]["text"]
                    return text, "Google Gemini API"
        except Exception:
            pass

    return None, "Local Verified Indian Legal RAG"


async def answer_legal_query(
    *,
    question: str,
    case: Case | None,
    docs: list[Document],
    hearings: list[Hearing],
    language: str = "en",
) -> dict[str, Any]:
    """Answer an advocate's natural-language query with structured legal grounding."""
    lang_code = normalize_lang(language)
    lang_meta = get_language_meta(lang_code)
    case_context = _gather_case_context(case, docs, hearings)
    statutes, judgments = _match_relevant_law(question, case)

    system_prompt = (
        "You are NyayAI, a senior Indian legal research assistant for enrolled Advocates in India. "
        "Analyze the provided case context and verified legal references. "
        f"LANGUAGE INSTRUCTION: {lang_meta['llm_instruction']} "
        "STRICT RULES: (1) NEVER invent or guess fake case citations, judgment names, or statutory sections. "
        "(2) Distinguish explicitly between: [VERIFIED LAW], [LEGAL INTERPRETATION], and [SUGGESTED STRATEGY]. "
        "(3) Distinguish BNS/BNSS/BSA 2023 (from 1 July 2024) vs IPC/CrPC/IEA (pre-1 July 2024). "
        "(4) Include possible counterarguments and practical next steps. "
        "(5) State clearly if any facts or documents are missing."
    )
    verified_refs_text = json.dumps({"statutes": statutes, "judgments": judgments}, indent=2)
    user_prompt = (
        f"ADVOCATE QUESTION:\n{question}\n\n"
        f"WORKSPACE CASE CONTEXT:\n{case_context}\n\n"
        f"VERIFIED INDIAN STATUTES & PRECEDENTS:\n{verified_refs_text}"
    )

    llm_text, provider_mode = await _try_live_llm(system_prompt, user_prompt)
    intent = _detect_intent(question)

    # Build structured recommendations grounded in matched statutes & judgments
    recommendations = []
    for idx, st in enumerate(statutes):
        linked_judg = judgments[idx] if idx < len(judgments) else (judgments[0] if judgments else None)
        recommendations.append(
            {
                "classification": "Verified Law + Legal Interpretation",
                "relevant_provision": st["section"],
                "applicable_statute": f"{st['act_name']} ({st['law_status']})",
                "relevant_case_law": linked_judg["case_name"] if linked_judg else "No direct SC/HC precedent matched in local verified index",
                "court_and_judgment_details": (
                    f"{linked_judg['court']} ({linked_judg['year']}) — {linked_judg['judges']}"
                    if linked_judg else "Verify via India Kanoon / Official Court Repository"
                ),
                "citation": linked_judg["citation"] if linked_judg else "Not available in local corpus",
                "source_link": linked_judg["source_url"] if linked_judg else st["source_url"],
                "why_it_applies": (
                    f"{st['summary']}"
                    + (f" Precedent principle: {linked_judg['legal_principle']}" if linked_judg else "")
                ),
                "possible_counterarguments": (
                    "Opposite party may dispute factual applicability, limitation, jurisdiction, or statutory notice/procedural compliance."
                ),
                "practical_next_steps": _intent_next_steps(intent, case, st),
            }
        )

    if not recommendations:
        recommendations.append(
            {
                "classification": "Verified Law Limitation Notice",
                "relevant_provision": case.relevant_sections if case and case.relevant_sections else "Not matched in local statutory index",
                "applicable_statute": "Requires targeted lookup in India Kanoon / IndiaCode",
                "relevant_case_law": "No verified judgment matched automatically for this specific query.",
                "court_and_judgment_details": "External repository search recommended",
                "citation": "Unavailable without external search",
                "source_link": "https://indiankanoon.org/",
                "why_it_applies": "NyayAI does not fabricate citations when a direct verified precedent is not in the local index.",
                "possible_counterarguments": "Verify exact statutory wording and State amendments applicable to the court's territorial jurisdiction.",
                "practical_next_steps": _intent_next_steps(intent, case, None),
            }
        )

    if llm_text:
        narrative = llm_text
    else:
        narrative = _build_grounded_narrative(question, intent, case, docs, hearings, statutes, judgments, lang_code)

    reg_labels = get_regional_labels(lang_code)
    return {
        "language": lang_code,
        "language_name": lang_meta["native_name"],
        "provider_mode": provider_mode,
        "intent": intent,
        "answer_markdown": narrative,
        "structured_recommendations": recommendations,
        "epistemic_breakdown": {
            "verified_law": [f"{s['act_name']} — {s['section']} ({s['law_status']})" for s in statutes],
            "verified_precedents": [f"{j['case_name']}, {j['citation']} ({j['court']})" for j in judgments],
            "legal_interpretation": (
                f"Applied to {case.case_title} ({case.case_status})" if case else "General Indian procedural & substantive framework"
            ),
            "suggested_strategy": _intent_next_steps(intent, case, statutes[0] if statutes else None),
        },
        "limitations": (
            None
            if llm_text
            else "Running in Local Verified Indian Legal RAG mode (no external OpenAI/Gemini API key configured). "
                 "Citations shown are strictly from the verified local Indian statute & SC precedent index; "
                 "configure OPENAI_API_KEY or INDIA_KANOON_API_TOKEN for broader live research."
        ),
        "disclaimer": reg_labels["disclaimer"] if reg_labels else MANDATORY_LEGAL_DISCLAIMER,
    }


def _intent_next_steps(intent: str, case: Case | None, statute: dict | None) -> str:
    sec = f" under {statute['section']}" if statute else ""
    next_dt = case.next_hearing_date.isoformat() if case and case.next_hearing_date else "the next hearing date"
    mapping = {
        "cross_examination": f"Prepare a chronological contradiction matrix from pleadings, FIR/notice, and electronic records{sec}; frame closed-ended leading questions on dates, delivery/service, and authorization.",
        "strengths_weaknesses": "Audit documentary proof, limitation period, mandatory pre-litigation compliance (Sec 80 CPC / Sec 12A Commercial Courts / Sec 138 notice timelines), and BSA Sec 63 / IEA Sec 65B certificates.",
        "defenses": "Examine maintainability, territorial/pecuniary jurisdiction, suppression of material facts, lack of mens rea or civil nature of dispute (Bhajan Lal criteria), and statutory limitation.",
        "bail": "Compile custody/arrest compliance checklist (BNSS Sec 35 / Arnesh Kumar & Satender Antil guidelines), medical/family ties, absence of flight risk or witness tampering, and sureties.",
        "documents_required": "Assemble indexed compilation: Vakalatnama, certified orders, pleadings, statutory notices with postal receipts/tracking, bank/ledger statements, and BSA Sec 63 electronic certificate.",
        "summary": "Review filing chronology, past orders, pending interlocutory applications, and compliance directions before the next date.",
        "arguments": f"Prepare 1-page written synopsis + convenience compilation of verified SC/HC judgments for {next_dt}; lead with threshold legal issues followed by documentary admissions.",
        "judgments": "Download official certified/India Kanoon copies of cited judgments, highlight headnotes & para numbers, and keep copies for opposing counsel and Bench.",
        "next_step": f"Verify compliance with last court order, confirm readiness of pleadings/evidence before {next_dt}, and obtain client instructions on any settlement/interim relief.",
    }
    return mapping.get(intent, mapping["next_step"])


def _build_grounded_narrative(
    question: str,
    intent: str,
    case: Case | None,
    docs: list[Document],
    hearings: list[Hearing],
    statutes: list[dict],
    judgments: list[dict],
    language: str = "en",
) -> str:
    reg = get_regional_labels(language)
    lines = []
    if reg:
        lines.append(f"### {reg['memo_heading']}")
    if case:
        lines.append(f"### Case Context: {case.case_title} (`{case.case_number}`)")
        lines.append(
            f"- **Court:** {case.court_name} | **Status:** {case.case_status} | "
            f"**Next Hearing:** {case.next_hearing_date or 'Not scheduled'}"
        )
        lines.append(f"- **Client:** {case.client_name} | **Uploaded Docs Reviewed:** {len(docs)}")
    elif not reg:
        lines.append("### General Indian Legal Research Memorandum")

    lines.append(f"\n#### {reg['verified_law'] if reg else '1. Verified Law (Statutes & Provisions)'}")
    if statutes:
        for s in statutes:
            trans = f" *(Replaces {s['replaces']})*" if s.get("replaces") else ""
            trans2 = f" *(Replaced by {s['replaced_by']})*" if s.get("replaced_by") else ""
            lines.append(f"- **{s['act_name']} — {s['section']}** [{s['law_status']}]{trans}{trans2}: {s['summary']}")
    else:
        lines.append("- No exact statutory match in the local verified index; verify exact Act & Section in IndiaCode.")

    lines.append(f"\n#### {reg['precedents'] if reg else '2. Verified Judicial Precedents'}")
    if judgments:
        for j in judgments:
            lines.append(f"- **{j['case_name']}**, `{j['citation']}` ({j['court']}, {j['year']}): {j['legal_principle']} [Source]({j['source_url']})")
    else:
        lines.append("- No direct SC/HC precedent matched in the local verified index (NyayAI never invents citations).")

    lines.append(f"\n#### {reg['interpretation'] if reg else '3. Legal Interpretation & Analysis'}")
    if intent == "cross_examination":
        lines.extend([
            "Focus cross-examination on testing witness credibility, documentary contradictions, and statutory prerequisites:",
            "1. Confront the witness with dates and sequences in the pleadings vs. prior statements/notices.",
            "2. Question the source, custody, and BSA Sec 63 / IEA Sec 65B certificate for any WhatsApp, email, CCTV, or accounting printout.",
            "3. Elicit admissions regarding jurisdiction, authorization/board resolution, or parallel civil remedies.",
        ])
    elif intent == "summary" and case:
        lines.append(f"**Chronology & Facts:** {case.case_description or 'No detailed case description entered yet.'}")
        if hearings:
            lines.append("**Recent Hearing Milestones:** " + "; ".join(f"{h.hearing_date}: {h.title}" for h in hearings[:5]))
    else:
        lines.append(
            f"Applying the above verified framework to your query (*\"{question}\"*): "
            "ensure strict adherence to procedural timelines, verify transitional applicability (pre- vs post-1 July 2024 for criminal matters under BNSS Sec 531), "
            "and corroborate oral assertions with primary documentary/electronic evidence."
        )

    lines.append(f"\n#### {reg['strategy'] if reg else '4. Suggested Strategy & Practical Next Steps *(For Advocate Review)*'}")
    lines.append(f"- **Recommended Action:** {_intent_next_steps(intent, case, statutes[0] if statutes else None)}")
    lines.append("- **Anticipated Counterarguments:** Opposite side may challenge limitation, locus standi, admissibility of uncertified electronic records, or non-joinder of necessary parties.")
    lines.append(f"\n> *{reg['disclaimer'] if reg else MANDATORY_LEGAL_DISCLAIMER}*")
    return "\n".join(lines)


async def generate_case_analysis(
    *,
    case: Case,
    docs: list[Document],
    hearings: list[Hearing],
    language: str = "en",
) -> tuple[dict[str, Any], str]:
    """Generate a structured 12-part Case Analysis & Strategy report for a case."""
    lang_code = normalize_lang(language)
    lang_meta = get_language_meta(lang_code)
    reg_labels = get_regional_labels(lang_code)
    statutes, judgments = _match_relevant_law(
        f"{case.case_title} {case.case_type} {case.case_category} {case.relevant_sections or ''} {case.case_description or ''}",
        case,
    )
    case_context = _gather_case_context(case, docs, hearings)

    # Check if live LLM can enrich facts/issues/SWOT while keeping verified statutes & judgments strict
    llm_summary = None
    provider_mode = "Local Verified Indian Legal RAG"
    if settings.openai_api_key or settings.gemini_api_key:
        prompt = (
            "Provide a concise analytical summary of facts, key legal issues, 3 strengths, 3 weaknesses, "
            "and 3 cross-examination/evidence gaps for this Indian legal case. Do NOT invent any case citations.\n\n"
            + case_context
        )
        llm_summary, provider_mode = await _try_live_llm(
            f"You are a senior Indian litigation strategist assisting an advocate. {lang_meta['llm_instruction']} Never fabricate citations.",
            prompt,
        )

    has_docs = len(docs) > 0
    has_cnr = bool(case.cnr_number)
    missing_evidence_questions = []
    if not has_docs:
        missing_evidence_questions.append("No primary pleadings, FIR, or orders uploaded yet — upload copies for OCR & clause analysis.")
    if not has_cnr:
        missing_evidence_questions.append("CNR number is missing — add the 16-digit CNR for accurate court tracking.")
    missing_evidence_questions.extend([
        "Are all digital/electronic records (emails, WhatsApp chats, bank PDFs, CCTV) backed by a BSA Sec 63 / IEA Sec 65B certificate?",
        "Have postal tracking receipts and statutory notice service proofs been placed on record?",
        "Is the suit/complaint/application strictly within statutory limitation and territorial jurisdiction?",
    ])

    supporting = [
        {
            "case_name": j["case_name"],
            "citation": j["citation"],
            "court": j["court"],
            "principle": j["legal_principle"],
            "source_url": j["source_url"],
        }
        for j in judgments[:3]
    ]

    analysis = {
        "case_summary": llm_summary or (
            f"{case.case_title} ({case.case_number}) is a {case.case_category} ({case.case_type}) matter pending before "
            f"{case.court_name}. Client {case.client_name} is represented by {case.advocate_name}. "
            f"Current stage: {case.case_status}."
        ),
        "facts_of_the_case": case.case_description or "Detailed factual narration not yet entered. Update Case Description or upload pleadings.",
        "issues_involved": [
            f"Whether the claim/charge under {case.relevant_sections or case.case_type} is maintainable on facts and law.",
            f"Whether procedural prerequisites, limitation, and evidentiary standards (including BSA Sec 63 / IEA Sec 65B) are satisfied.",
            f"What interim or final relief is warranted at the stage of '{case.case_status}'.",
        ],
        "applicable_laws": [
            f"{s['act_name']} — {s['section']} [{s['law_status']}]: {s['title']}" for s in statutes
        ] or ([case.relevant_sections] if case.relevant_sections else ["Specify applicable sections in Case Details."]),
        "strengths": [
            f"Clear party & court record established ({case.case_number} before {case.court_name}).",
            f"{len(docs)} case document(s) indexed in workspace repository for quick hearing reference." if has_docs else "Case registered cleanly with structured timeline tracking.",
            f"Grounded in verified statutory framework ({statutes[0]['section']} {statutes[0]['act_name']})." if statutes else "Clear procedural posture identified.",
        ],
        "weaknesses": [
            "Evidentiary gaps may arise if electronic records lack mandatory BSA Sec 63 / IEA Sec 65B certification.",
            "No documents uploaded yet — reliance currently rests solely on entered case summary." if not has_docs else "Ensure all opposing pleadings and latest interim orders are uploaded and cross-checked.",
            "Opposite party may raise technical objections on limitation, jurisdiction, or maintainability.",
        ],
        "supporting_judgments": supporting,
        "opposing_judgments": [
            {
                "note": "Anticipated opposing arguments: strict compliance with limitation, burden of proof on claimant/prosecution, and non-interference in purely civil disputes unless ingredients are strictly pleaded (see State of Haryana v. Bhajan Lal, 1992 Supp (1) SCC 335 for criminal quashing threshold)."
            }
        ],
        "possible_defenses": [
            "Challenge maintainability / territorial or pecuniary jurisdiction as a preliminary issue.",
            "Demonstrate absence of statutory ingredients or break in chain of documentary/electronic evidence.",
            "Plead bona fide conduct, pre-existing dispute, or non-service of mandatory statutory notice (where applicable).",
        ],
        "questions_requiring_further_evidence": missing_evidence_questions,
        "recommended_procedural_steps": [
            f"1. Verify last order compliance and prepare hearing synopsis prior to {case.next_hearing_date or 'next hearing'}.",
            "2. File indexed document compilation with certified copies and BSA Sec 63 affidavit where applicable.",
            "3. Serve advance copy of written submissions/applications on opposite counsel and keep receipt.",
        ],
        "next_hearing_checklist": [
            f"Case file & index ready for {case.case_number} (CNR: {case.cnr_number or 'N/A'})",
            "Vakalatnama & Memo of Appearance verified on court record",
            "Copies of cited SC/HC judgments printed & highlighted",
            "Client briefing & fee/instruction confirmation completed",
            "Previous hearing order & compliance proof attached",
        ],
        "disclaimer": reg_labels["disclaimer"] if reg_labels else MANDATORY_LEGAL_DISCLAIMER,
    }
    return analysis, provider_mode

```

## `backend/services/audit_service.py`
```python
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

```

## `backend/services/calendar_service.py`
```python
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

```

## `backend/services/court_retrieval.py`
```python
"""Authorized Indian Court Case Information Retrieval (eCourts / High Court / SC / India Kanoon).

IMPORTANT SECURITY & COMPLIANCE RULE:
- Uses only authorized APIs or permitted public metadata parsing.
- NEVER bypasses CAPTCHAs, authentication gates, or portal security controls.
- NEVER invents missing case data.
- Clearly marks retrieval source, timestamp, and any sample/demo records.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

import httpx

from backend.config import settings

# Standard 2-letter Indian State/UT codes used in 16-character CNR numbers
CNR_STATE_CODES: dict[str, str] = {
    "AP": "Andhra Pradesh",
    "AR": "Arunachal Pradesh",
    "AS": "Assam",
    "BR": "Bihar",
    "CG": "Chhattisgarh",
    "CH": "Chandigarh",
    "DD": "Dadra & Nagar Haveli and Daman & Diu",
    "DL": "Delhi",
    "GA": "Goa",
    "GJ": "Gujarat",
    "HP": "Himachal Pradesh",
    "HR": "Haryana",
    "JH": "Jharkhand",
    "JK": "Jammu & Kashmir",
    "KA": "Karnataka",
    "KL": "Kerala",
    "LA": "Ladakh",
    "MH": "Maharashtra",
    "ML": "Meghalaya",
    "MN": "Manipur",
    "MP": "Madhya Pradesh",
    "MZ": "Mizoram",
    "NL": "Nagaland",
    "OD": "Odisha",
    "OR": "Odisha",
    "PB": "Punjab",
    "PY": "Puducherry",
    "RJ": "Rajasthan",
    "SK": "Sikkim",
    "TN": "Tamil Nadu",
    "TR": "Tripura",
    "TS": "Telangana",
    "UK": "Uttarakhand",
    "UP": "Uttar Pradesh",
    "WB": "West Bengal",
}

# Clearly labeled Sample Demonstration Registry (NOT real-time court scraping!)
SAMPLE_DEMO_COURTS: dict[str, dict[str, Any]] = {
    "DLCT010045122025": {
        "cnr_number": "DLCT010045122025",
        "case_number": "CS (COMM) 412/2025",
        "case_title": "Apex Precision Components Pvt. Ltd. v. Horizon InfraTech LLP",
        "case_type": "Commercial Suit",
        "court_name": "District Judge (Commercial Court-02), Tis Hazari Courts, Delhi",
        "court_location": "Central Delhi, Tis Hazari",
        "judge_name": "Sh. R.K. Malhotra, DHJS",
        "petitioner_name": "Apex Precision Components Pvt. Ltd.",
        "respondent_name": "Horizon InfraTech LLP",
        "filing_date": "2025-04-18",
        "previous_hearing_date": "2026-11-12",
        "next_hearing_date": "2026-12-10",
        "case_status": "Pending - Arguments on Order XXXIX Rules 1 & 2 CPC",
        "relevant_sections": "Commercial Courts Act 2015 Sec 12A; CPC Order XXXIX Rules 1 & 2; Indian Contract Act Sec 73",
        "hearing_history": [
            {"date": "2025-04-18", "purpose": "Fresh Suit Registration & Summons Issued", "order": "Summons returnable on 2025-07-09"},
            {"date": "2025-07-09", "purpose": "Appearance & Written Statement", "order": "Defendant appeared; 30 days granted for WS"},
            {"date": "2026-11-12", "purpose": "Replication & Interim Injunction", "order": "Adjourned for final arguments on interim stay"},
        ],
        "orders": [
            {"date": "2025-07-09", "title": "Notice & Status Quo Order (Sample Demo Record)", "url": None}
        ],
    },
    "MHMM020089312024": {
        "cnr_number": "MHMM020089312024",
        "case_number": "C.C. No. 8931/SS/2024",
        "case_title": "Mehta Textiles & Exports v. Siddharth Garments Pvt. Ltd.",
        "case_type": "NI Act 138 Complaint",
        "court_name": "Metropolitan Magistrate Court, Ballard Pier, Mumbai",
        "court_location": "Mumbai, Maharashtra",
        "judge_name": "Ms. Priya Deshmukh, MM",
        "petitioner_name": "Mehta Textiles & Exports (Proprietor: Rajesh Mehta)",
        "respondent_name": "Siddharth Garments Pvt. Ltd. & Ors.",
        "filing_date": "2024-06-22",
        "previous_hearing_date": "2026-11-20",
        "next_hearing_date": "2026-12-08",
        "case_status": "Pending - Cross-Examination of Complainant (CW-1)",
        "relevant_sections": "Negotiable Instruments Act 1881 Sec 138, Sec 141, Sec 143A; BSA Sec 63",
        "hearing_history": [
            {"date": "2024-06-22", "purpose": "Verification & Process Issued", "order": "Process issued u/s 138 NI Act"},
            {"date": "2025-09-14", "purpose": "Plea Recorded & Interim Compensation", "order": "Accused pleaded not guilty; 20% u/s 143A ordered"},
            {"date": "2026-11-20", "purpose": "Complainant Evidence (CW-1)", "order": "Part cross-examined; deferred to 2026-12-08"},
        ],
        "orders": [
            {"date": "2025-09-14", "title": "Order under Section 143A NI Act (Sample Demo Record)", "url": None}
        ],
    },
}


def parse_cnr_number(cnr: str) -> dict[str, Any]:
    """Decode structural metadata from a 16-character Indian eCourts CNR number."""
    cleaned = re.sub(r"[^A-Za-z0-9]", "", cnr or "").upper()
    if len(cleaned) != 16:
        return {
            "valid_format": False,
            "normalized_cnr": cleaned,
            "message": "Indian CNR numbers are 16 alphanumeric characters (e.g., DLCT010045122025).",
        }
    match = re.match(r"^([A-Z]{2})([A-Z]{2})([0-9]{2})([0-9]{6})([0-9]{4})$", cleaned)
    if not match:
        return {
            "valid_format": False,
            "normalized_cnr": cleaned,
            "message": "CNR does not match standard pattern [2-letter State][2-letter District][2-digit Court][6-digit Serial][4-digit Year].",
        }
    state_code, district_code, est_code, serial_no, year_str = match.groups()
    return {
        "valid_format": True,
        "normalized_cnr": cleaned,
        "state_code": state_code,
        "state_name": CNR_STATE_CODES.get(state_code, f"State Code {state_code}"),
        "district_code": district_code,
        "establishment_code": est_code,
        "serial_number": serial_no,
        "filing_year": int(year_str),
        "message": f"Valid CNR format ({CNR_STATE_CODES.get(state_code, state_code)}, Year {year_str}).",
    }


async def retrieve_case_information(
    *,
    cnr_number: str | None = None,
    case_number: str | None = None,
    court_name: str | None = None,
    court_level: str = "district",
    year: int | None = None,
) -> dict[str, Any]:
    """Attempt authorized retrieval from Indian judicial data sources without bypassing CAPTCHAs or security."""
    retrieved_at = datetime.now(timezone.utc).isoformat()
    cnr_info = parse_cnr_number(cnr_number or "") if cnr_number else None
    normalized_cnr = cnr_info["normalized_cnr"] if cnr_info else None

    official_portal_urls = {
        "district": "https://services.ecourts.gov.in/ecourtindia_v6/",
        "ecourts": "https://services.ecourts.gov.in/ecourtindia_v6/",
        "high_court": "https://hcservices.ecourts.gov.in/hcservices/",
        "supreme_court": "https://www.sci.gov.in/case-status-case-no/",
        "india_kanoon": "https://indiankanoon.org/",
    }
    portal_url = official_portal_urls.get(court_level, official_portal_urls["ecourts"])

    # 1. Check if authorized eCourts API credentials are configured
    if settings.ecourts_api_key and settings.ecourts_api_base_url and (normalized_cnr or case_number):
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(
                    f"{settings.ecourts_api_base_url.rstrip('/')}/cases/lookup",
                    headers={"Authorization": f"Bearer {settings.ecourts_api_key}"},
                    params={
                        "cnr": normalized_cnr or "",
                        "case_number": case_number or "",
                        "court_name": court_name or "",
                        "year": year or "",
                    },
                )
                if resp.status_code == 200:
                    data = resp.json()
                    return {
                        "status": "verified_live",
                        "is_sample_demo": False,
                        "source": f"Authorized eCourts API ({settings.ecourts_api_base_url})",
                        "retrieved_at": retrieved_at,
                        "portal_url": portal_url,
                        "cnr_metadata": cnr_info,
                        "case_data": data,
                        "notice": "Retrieved via authorized court data API.",
                    }
        except Exception as exc:
            # Never fabricate data on live failure; fall through cleanly
            api_error = f"Authorized eCourts API error: {type(exc).__name__}"
    else:
        api_error = None

    # 2. Check if India Kanoon API is configured for judgment/order search
    ik_matches: list[dict[str, Any]] = []
    if settings.india_kanoon_api_token and (case_number or court_name):
        try:
            q = " ".join(x for x in [case_number, court_name] if x)
            async with httpx.AsyncClient(timeout=8.0) as client:
                resp = await client.post(
                    f"{settings.india_kanoon_base_url.rstrip('/')}/search/",
                    headers={"Authorization": f"Token {settings.india_kanoon_api_token}"},
                    data={"formInput": q, "pagenum": 0},
                )
                if resp.status_code == 200:
                    for doc in (resp.json().get("docs") or [])[:3]:
                        tid = doc.get("tid")
                        ik_matches.append(
                            {
                                "title": doc.get("title"),
                                "court": doc.get("docsource"),
                                "url": f"https://indiankanoon.org/doc/{tid}/" if tid else None,
                            }
                        )
        except Exception:
            pass

    # 3. Check clearly-marked Sample Demo Registry (only for known demonstration CNRs)
    if normalized_cnr and normalized_cnr in SAMPLE_DEMO_COURTS:
        demo = SAMPLE_DEMO_COURTS[normalized_cnr]
        return {
            "status": "sample_demo",
            "is_sample_demo": True,
            "source": "NyayAI Sample Demo Registry (Simulated eCourts Structure — NOT Live Court Data)",
            "retrieved_at": retrieved_at,
            "portal_url": portal_url,
            "cnr_metadata": cnr_info,
            "case_data": demo,
            "related_judgments": ik_matches,
            "notice": (
                "Live eCourts/High Court portals enforce CAPTCHA verification and require authorized API partner "
                "credentials (ECOURTS_API_KEY). Displaying clearly marked SAMPLE DEMO case data for testing. "
                "Verify directly on the official portal or enter details manually."
            ),
        }

    # 4. Honest unavailability disclosure (no CAPTCHA bypass, no invented fields!)
    return {
        "status": "manual_required",
        "is_sample_demo": False,
        "source": f"Official Portal Reference ({portal_url})",
        "retrieved_at": retrieved_at,
        "portal_url": portal_url,
        "cnr_metadata": cnr_info,
        "case_data": None,
        "related_judgments": ik_matches,
        "notice": (
            (f"{api_error}. " if api_error else "")
            + "Automatic live scraping of eCourts, High Courts, and Supreme Court portals is restricted by "
            "CAPTCHA and portal access controls, which NyayAI strictly respects and never bypasses. "
            "Configure an authorized ECOURTS_API_KEY in .env for automated sync, or enter the case details "
            "manually / upload the court order PDF below."
        ),
    }

```

## `backend/services/document_service.py`
```python
"""Document management, secure upload, text/OCR extraction, entity parsing, and summarization."""

from __future__ import annotations

import hashlib
import re
import shutil
import subprocess
import uuid
from pathlib import Path
from typing import Any

from docx import Document as DocxDocument
from pypdf import PdfReader

from backend.config import UPLOAD_DIR
from backend.services.i18n_service import get_language_meta

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".doc", ".txt", ".png", ".jpg", ".jpeg", ".webp"}
MAX_FILE_BYTES = 25 * 1024 * 1024  # 25 MB


def save_uploaded_file(workspace_id: str, filename: str, raw_bytes: bytes) -> tuple[Path, str, int]:
    """Validate and save an uploaded file into the workspace's isolated upload folder."""
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError(f"Unsupported file type '{ext}'. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}")
    if len(raw_bytes) > MAX_FILE_BYTES:
        raise ValueError("File exceeds maximum allowed size of 25 MB.")

    ws_dir = UPLOAD_DIR / workspace_id
    ws_dir.mkdir(parents=True, exist_ok=True)
    safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", Path(filename).name)
    stored_path = ws_dir / f"{uuid.uuid4().hex[:12]}_{safe_name}"
    stored_path.write_bytes(raw_bytes)
    checksum = hashlib.sha256(raw_bytes).hexdigest()
    return stored_path, checksum, len(raw_bytes)


def extract_text_and_ocr(file_path: Path, mime_type: str | None = None, language: str = "en") -> tuple[str, str]:
    """Extract text from PDF, DOCX, TXT, or run Tesseract OCR on images if available."""
    ext = file_path.suffix.lower()
    try:
        if ext == ".pdf":
            reader = PdfReader(str(file_path))
            pages = [(page.extract_text() or "").strip() for page in reader.pages]
            text = "\n\n".join(p for p in pages if p)
            if text:
                return text, "pypdf_text_extraction"
            return "[Scanned PDF with no embedded text layer. Upload clear text PDF or configure Tesseract OCR for scanned pages.]", "pdf_no_text_layer"

        if ext == ".docx":
            doc = DocxDocument(str(file_path))
            parts = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
            for table in doc.tables:
                for row in table.rows:
                    row_txt = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                    if row_txt:
                        parts.append(row_txt)
            return "\n".join(parts), "python_docx_extraction"

        if ext == ".txt":
            return file_path.read_text(encoding="utf-8", errors="replace"), "plain_text"

        if ext in {".png", ".jpg", ".jpeg", ".webp"}:
            tesseract_bin = shutil.which("tesseract")
            ocr_lang = get_language_meta(language)["ocr_lang"]
            if tesseract_bin:
                proc = subprocess.run(
                    [tesseract_bin, str(file_path), "stdout", "-l", ocr_lang],
                    capture_output=True,
                    text=True,
                    timeout=20,
                )
                if proc.returncode == 0 and proc.stdout.strip():
                    return proc.stdout.strip(), "tesseract_ocr"
            return (
                "[Image uploaded securely. Local Tesseract OCR binary not installed on host; "
                "add manual notes or install Tesseract OCR for automatic image text extraction.]"
            ), "image_ocr_unavailable"

        return "[Legacy .doc format stored; convert to .docx or .pdf for automatic text extraction.]", "legacy_doc"
    except Exception as exc:
        return f"[Text extraction error: {type(exc).__name__}]", "extraction_error"


def extract_legal_entities(text: str) -> dict[str, Any]:
    """Extract Indian legal sections, CNR numbers, dates, and court/case references via regex."""
    if not text:
        return {"cnr_numbers": [], "dates": [], "sections": [], "case_numbers": [], "courts": []}

    cnr_numbers = sorted(set(re.findall(r"\b[A-Z]{4}[0-9]{12}\b", text.upper())))
    dates = sorted(
        set(
            re.findall(
                r"\b(?:\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}|\d{4}-\d{2}-\d{2}|\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{4})\b",
                text,
                flags=re.IGNORECASE,
            )
        )
    )
    sections = sorted(
        set(
            re.findall(
                r"\b(?:Section|Sec\.?|S\.?|Article|Art\.?|Order)\s+[A-Z0-9]+(?:\s*\([0-9a-zA-Z]+\))?(?:\s+of\s+(?:BNS|BNSS|BSA|IPC|CrPC|CPC|NI Act|Constitution|Contract Act|HMA|Specific Relief Act))?",
                text,
                flags=re.IGNORECASE,
            )
        )
    )
    case_numbers = sorted(
        set(
            re.findall(
                r"\b(?:CS\s*\(?COMM\)?|WP\s*\(?C\)?|CRL\.?M\.?C\.?|C\.?C\.?|FAO|RFA|SLP|Bail Appln\.?)\s*(?:No\.?)?\s*\d+/\d{4}\b",
                text,
                flags=re.IGNORECASE,
            )
        )
    )
    courts = sorted(
        set(
            re.findall(
                r"(?:Supreme Court of India|High Court of [A-Za-z &]+|District (?:& Sessions )?Judge[^,\n.]{0,50}|Metropolitan Magistrate[^,\n.]{0,40}|Tis Hazari Courts|Patiala House Courts|Saket Courts)",
                text,
                flags=re.IGNORECASE,
            )
        )
    )
    return {
        "cnr_numbers": cnr_numbers[:10],
        "dates": dates[:15],
        "sections": sections[:20],
        "case_numbers": case_numbers[:10],
        "courts": courts[:10],
    }


def summarize_document_text(filename: str, category: str, text: str, entities: dict[str, Any]) -> str:
    """Produce a concise, fact-grounded summary of an uploaded legal document."""
    cleaned = " ".join((text or "").split())
    if not cleaned or cleaned.startswith("["):
        return f"Document '{filename}' ({category}). {cleaned}"

    sentences = re.split(r"(?<=[.!?])\s+", cleaned)
    preview = " ".join(sentences[:4])[:650]
    parts = [f"**Document Summary ({category}):** {preview}"]
    if entities.get("sections"):
        parts.append(f"**Detected Legal References:** {', '.join(entities['sections'][:8])}")
    if entities.get("dates"):
        parts.append(f"**Detected Dates:** {', '.join(entities['dates'][:6])}")
    if entities.get("cnr_numbers"):
        parts.append(f"**Detected CNR:** {', '.join(entities['cnr_numbers'])}")
    return "\n".join(parts)

```

## `backend/services/draft_generator.py`
```python
"""AI Legal Document Generator & DOCX/PDF Exporter for Indian Legal Practice.

Supports 15 Indian legal templates populated from case/client/advocate data.
All generated documents remain in 'draft_pending_review' until explicitly approved by an Advocate.
"""

from __future__ import annotations

import io
from datetime import date
from pathlib import Path
from typing import Any

from docx import Document as DocxDocument
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

from backend.models import Case, Client, User, Workspace
from backend.services.i18n_service import get_language_meta, get_regional_labels, normalize_lang

DRAFT_TEMPLATES: dict[str, str] = {
    "legal_notice": "Legal Notice",
    "bail_application": "Regular Bail Application (BNSS Sec 483 / CrPC Sec 439)",
    "anticipatory_bail": "Anticipatory Bail Application (BNSS Sec 482 / CrPC Sec 438)",
    "civil_suit": "Civil Suit / Plaint (Order VII Rule 1 CPC)",
    "written_statement": "Written Statement (Order VIII Rule 1 CPC)",
    "affidavit": "Affidavit (Verification / Evidence)",
    "petition": "Writ / Criminal Miscellaneous Petition",
    "appeal": "Memorandum of Appeal",
    "revision": "Revision Petition",
    "complaint": "Criminal / NI Act Sec 138 Complaint",
    "application": "Interlocutory / Miscellaneous Application",
    "vakalatnama": "Vakalatnama Template",
    "case_summary": "Case Brief & Chronological Summary",
    "written_arguments": "Written Arguments / Submissions",
    "cross_examination": "Cross-Examination Questionnaire",
}


def generate_draft_content(
    *,
    template_type: str,
    case: Case | None,
    client: Client | None,
    user: User,
    workspace: Workspace,
    custom_instructions: str | None = None,
    language: str = "en",
) -> tuple[str, str]:
    """Generate a structured, editable Indian legal draft populated with real case metadata."""
    lang_code = normalize_lang(language)
    lang_meta = get_language_meta(lang_code)
    reg = get_regional_labels(lang_code)
    label = DRAFT_TEMPLATES.get(template_type, "Legal Draft")
    today_str = date.today().strftime("%d %B %Y")

    court = case.court_name if case else (workspace.primary_court or "[NAME OF THE HON'BLE COURT]")
    location = case.court_location if case and case.court_location else "[CITY / BENCH]"
    case_no = case.case_number if case else "[CASE NO. ____ / 20__]"
    cnr = case.cnr_number if case and case.cnr_number else "[CNR NO. IF ASSIGNED]"
    petitioner = case.petitioner_name if case else (client.full_name if client else "[PETITIONER / PLAINTIFF / COMPLAINANT]")
    respondent = case.respondent_name if case else (case.opposite_party_name if case and case.opposite_party_name else "[RESPONDENT / DEFENDANT / ACCUSED]")
    client_name = case.client_name if case else (client.full_name if client else "[CLIENT NAME]")
    sections = case.relevant_sections if case and case.relevant_sections else "[APPLICABLE STATUTORY PROVISIONS]"
    facts = case.case_description if case and case.case_description else "[SET OUT MATERIAL FACTS CHRONOLOGICALLY WITH DATES AND DOCUMENTARY REFERENCES]"
    adv_name = case.advocate_name if case else user.full_name
    enrolment = user.bar_enrolment_no or "[BAR COUNCIL ENROLMENT NO.]"
    firm_line = f"{workspace.name}" + (f" | {workspace.address}" if workspace.address else "")

    extra = f"\n\n### ADVOCATE CUSTOM INSTRUCTIONS INCORPORATED\n{custom_instructions}\n" if custom_instructions else ""

    if template_type == "legal_notice":
        heading = reg["draft_notice"] if reg else "LEGAL NOTICE"
        review_note = reg["draft_review_note"] if reg else "DRAFT FOR ADVOCATE REVIEW & APPROVAL ONLY — DO NOT DISPATCH WITHOUT FINAL SIGNATURE & VERIFICATION."
        title = f"{heading} — {client_name} to {respondent}"
        body = f"""# {heading}
**Language / भाषा:** {lang_meta['native_name']} ({lang_meta['name']}) | **Date:** {today_str}
**By Registered Post AD / Speed Post / Email**

**From (Advocate Chamber):**
{adv_name}, Advocate ({enrolment})
{firm_line}

**To:**
{respondent}
{case.court_location if case and case.court_location else "[RECIPIENT FULL ADDRESS]"}

**Subject:** Legal Notice on behalf of my client **{client_name}** regarding {case.case_title if case else "[DISPUTE SUBJECT]"} ({sections})

Sir / Madam,

Under instructions from and on behalf of my client **{client_name}**, I do hereby serve upon you the following Legal Notice:

1. **Background & Material Facts:**
   {facts}

2. **Legal Breach & Liability:**
   Your aforesaid acts and omissions constitute a clear breach of legal obligations attracting civil and/or statutory liability under **{sections}**.

3. **Demand:**
   You are hereby called upon to comply with the lawful demands of my client within **15 / 30 days** (as applicable under statute) from the date of receipt of this Notice, failing which my client shall be constrained to initiate appropriate legal proceedings before the competent Court at your sole risk, cost, and consequences.

4. **Preservation of Rights:**
   This Notice is issued without prejudice to all other rights and remedies available to my client in law and equity.

Yours faithfully,

**{adv_name}**
Advocate for {client_name}
Enrolment No.: {enrolment}
{extra}
---
*{review_note}*
"""
        return title, body

    if template_type in {"bail_application", "anticipatory_bail"}:
        sec_heading = "SECTION 482 OF THE BHARATIYA NAGARIK SURAKSHA SANHITA, 2023 (READ WITH SEC 438 CrPC WHERE TRANSITIONAL)" if template_type == "anticipatory_bail" else "SECTION 483 OF THE BHARATIYA NAGARIK SURAKSHA SANHITA, 2023 (READ WITH SEC 439 CrPC WHERE TRANSITIONAL)"
        bail_label = (reg["draft_abail"] if reg else "ANTICIPATORY BAIL APPLICATION") if template_type == "anticipatory_bail" else (reg["draft_bail"] if reg else "REGULAR BAIL APPLICATION")
        title = f"{bail_label.title()} — {case.case_title if case else client_name}"
        body = f"""# IN THE COURT OF {court.upper()}, {location.upper()}
**{case_no}** | CNR: `{cnr}`

**IN THE MATTER OF:**
{petitioner} ... **APPLICANT / ACCUSED**
VERSUS
{respondent} ... **RESPONDENT / STATE**

## APPLICATION FOR {bail_label} UNDER {sec_heading}

**MOST RESPECTFULLY SHOWETH:**

1. That the Applicant is a law-abiding citizen with deep roots in society and has been falsely implicated / apprehends arrest in connection with the present matter involving **{sections}**.
2. **Brief Facts:**
   {facts}
3. **Grounds for Grant of Bail:**
   a. That the allegations are predominantly documentary/civil in nature and custodial interrogation is wholly unnecessary.
   b. That in light of the Hon'ble Supreme Court's guidelines in *Arnesh Kumar v. State of Bihar*, (2014) 8 SCC 273 and *Satender Kumar Antil v. CBI*, (2022) 10 SCC 51 (and *Sushila Aggarwal v. State*, (2020) 5 SCC 1 for pre-arrest bail), liberty is the rule under Article 21 of the Constitution of India.
   c. That the Applicant undertakes to cooperate fully with investigation/trial, appear on every date fixed, and not tamper with evidence or influence witnesses.
4. That no similar bail application is pending before any other Court (or disclose prior application details truthfully).

**PRAYER:**
It is therefore most respectfully prayed that this Hon'ble Court may graciously be pleased to enlarge the Applicant on bail / grant anticipatory bail on such terms and conditions as this Hon'ble Court may deem fit and proper.

**Applicant**
Through Counsel: **{adv_name}**, Advocate ({enrolment})
Place: {location} | Date: {today_str}
{extra}
---
*DRAFT FOR ADVOCATE REVIEW & APPROVAL ONLY — VERIFY FIR/REMAND DATES & AFFIDAVIT BEFORE FILING.*
"""
        return title, body

    if template_type == "vakalatnama":
        v_head = reg["draft_vakalatnama"] if reg else "VAKALATNAMA"
        title = f"{v_head} — {client_name} ({case_no})"
        body = f"""# {v_head}
## IN THE COURT OF {court.upper()}, {location.upper()}
**Case No.:** {case_no} | **CNR:** {cnr}

**{petitioner}** ... Petitioner / Plaintiff / Appellant
**VERSUS**
**{respondent}** ... Respondent / Defendant

I / We, **{client_name}**, do hereby appoint and retain **{adv_name}**, Advocate (Enrolment No.: `{enrolment}`), of **{firm_line}**, to appear, act, plead, and represent me/us in the above-noted matter, and authorize him/her to file pleadings, applications, affidavits, compromises (with prior written instructions), withdraw sums/documents, and take all necessary steps in connection therewith.

Accepted by:
**{adv_name}** (Advocate) | Enrolment No.: `{enrolment}`

Executed by Client:
**{client_name}** | Date: {today_str} | Place: {location}
{extra}
"""
        return title, body

    if template_type == "cross_examination":
        title = f"Cross-Examination Questionnaire — {case.case_title if case else client_name}"
        body = f"""# CROSS-EXAMINATION QUESTIONNAIRE (CONFIDENTIAL WORK PRODUCT)
**Case:** {case.case_title if case else "[CASE TITLE]"} (`{case_no}`)
**Court:** {court}
**Representing:** {client_name} | **Provisions:** {sections}

## Factual Anchor
{facts}

## Part A: Identity, Authority & Competence
1. Is it correct that you have no personal knowledge of the underlying transaction/incident beyond office records?
2. Did you place any Board Resolution / Power of Attorney / authorization letter on record prior to deposing?

## Part B: Chronology & Statutory Compliance
3. Is it correct that no prior written communication/notice was issued before [KEY DATE]?
4. Please confirm the exact date on which the alleged notice/demand was dispatched and served.

## Part C: Electronic & Documentary Evidence (BSA Sec 63 / IEA Sec 65B)
5. Did you personally operate the computer/server/mobile device from which Exhibit [__] was printed?
6. Is it correct that the mandatory certificate under Section 63(4) BSA / Section 65B(4) IEA accompanying Exhibit [__] does not specify hash value / device serial details?

## Part D: Contradictions & Suggestions
7. I put it to you that the claim/allegation against {client_name} is an afterthought and contrary to contemporaneous records.
{extra}
---
*FOR ADVOCATE BRIEFING ONLY — CUSTOMIZE TO WITNESS DEPOSITION.*
"""
        return title, body

    # General structured Indian court pleading / petition / written statement / arguments / summary
    heading_map = {
        "civil_suit": "PLAINT UNDER ORDER VII RULE 1 OF THE CODE OF CIVIL PROCEDURE, 1908",
        "written_statement": "WRITTEN STATEMENT ON BEHALF OF THE DEFENDANT UNDER ORDER VIII RULE 1 CPC",
        "affidavit": "AFFIDAVIT IN SUPPORT OF PLEADINGS / EVIDENCE",
        "petition": "PETITION ON BEHALF OF THE PETITIONER",
        "appeal": "MEMORANDUM OF APPEAL",
        "revision": "REVISION PETITION",
        "complaint": f"COMPLAINT UNDER {sections}",
        "application": "INTERLOCUTORY APPLICATION",
        "case_summary": "CASE BRIEF & CHRONOLOGICAL SUMMARY",
        "written_arguments": "WRITTEN SUBMISSIONS / ARGUMENTS",
    }
    doc_heading = heading_map.get(template_type, label.upper())
    title = f"{label} — {case.case_title if case else client_name}"
    body = f"""# IN THE COURT OF {court.upper()}, {location.upper()}
**Case No.:** {case_no} | **CNR:** `{cnr}`

**IN THE MATTER OF:**
**{petitioner}** ... Petitioner / Plaintiff / Complainant
**VERSUS**
**{respondent}** ... Respondent / Defendant / Accused

## {doc_heading}

**MOST RESPECTFULLY SHOWETH:**

1. **Parties & Jurisdiction:**
   That the above-captioned proceedings arise under **{sections}** and lie within the territorial and pecuniary jurisdiction of this Hon'ble Court.

2. **Brief Facts of the Case:**
   {facts}

3. **Legal Grounds & Submissions:**
   a. That the rights and obligations of the parties are governed by **{sections}**.
   b. That the documentary and electronic evidence (certified under Section 63 BSA / Section 65B IEA, where applicable) establishes the case of **{client_name}**.
   c. That the balance of convenience, prima facie merits, and ends of justice favour the relief sought herein.

4. **Prayer / Relief Sought:**
   In view of the facts and circumstances stated above, it is most respectfully prayed that this Hon'ble Court may be pleased to pass appropriate orders in favour of **{client_name}** and grant such further relief as this Hon'ble Court deems fit and proper in the interest of justice.

**{client_name}**
Through Counsel:
**{adv_name}**, Advocate ({enrolment})
{firm_line}
Place: {location} | Date: {today_str}

---
### VERIFICATION
Verified at {location} on this {today_str} that the contents of paragraphs 1 to 3 above are true and correct to the best of my knowledge, information received from records, and legal advice believed to be true.

**DEPONENT / {client_name.upper()}**
{extra}
---
*GENERATED BY NYAYAI FOR ADVOCATE REVIEW & APPROVAL ONLY — NEVER AUTO-FILED.*
"""
    return title, body


def export_draft_to_docx(title: str, content_markdown: str) -> bytes:
    """Export an editable legal draft into a formatted Microsoft Word (.docx) file."""
    doc = DocxDocument()
    for raw_line in content_markdown.splitlines():
        line = raw_line.strip()
        if not line:
            doc.add_paragraph("")
            continue
        if line.startswith("# "):
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            run = p.add_run(line[2:].replace("**", ""))
            run.bold = True
            run.font.size = Pt(14)
        elif line.startswith("## "):
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            run = p.add_run(line[3:].replace("**", ""))
            run.bold = True
            run.font.size = Pt(12)
        elif line.startswith("### "):
            p = doc.add_paragraph()
            run = p.add_run(line[4:].replace("**", ""))
            run.bold = True
            run.font.size = Pt(11)
        else:
            clean = line.replace("**", "").replace("`", "")
            p = doc.add_paragraph(clean)
            p.paragraph_format.space_after = Pt(4)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def export_draft_to_pdf(title: str, content_markdown: str) -> bytes:
    """Export an editable legal draft into a cleanly typeset A4 PDF using ReportLab."""
    buf = io.BytesIO()
    pdf = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=54,
        rightMargin=54,
        topMargin=54,
        bottomMargin=54,
        title=title,
    )
    styles = getSampleStyleSheet()
    font_name = "Helvetica"
    nirmala_path = Path(r"C:\Windows\Fonts\Nirmala.ttc")
    if nirmala_path.exists():
        try:
            if "Nirmala" not in pdfmetrics.getRegisteredFontNames():
                pdfmetrics.registerFont(TTFont("Nirmala", str(nirmala_path), subfontIndex=0))
            font_name = "Nirmala"
        except Exception:
            font_name = "Helvetica"

    title_style = ParagraphStyle(
        "LegalTitle",
        parent=styles["Heading1"],
        fontName=font_name,
        fontSize=13,
        leading=17,
        alignment=1,
        spaceAfter=10,
    )
    heading_style = ParagraphStyle(
        "LegalHeading",
        parent=styles["Heading2"],
        fontName=font_name,
        fontSize=11,
        leading=15,
        spaceAfter=6,
    )
    body_style = ParagraphStyle(
        "LegalBody",
        parent=styles["Normal"],
        fontName=font_name,
        fontSize=10,
        leading=14,
        spaceAfter=5,
    )

    story = []
    for raw_line in content_markdown.splitlines():
        line = raw_line.strip()
        if not line:
            story.append(Spacer(1, 6))
            continue
        escaped = (
            line.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace("**", "")
            .replace("`", "")
        )
        if line.startswith("# "):
            story.append(Paragraph(f"<b>{escaped[2:]}</b>", title_style))
        elif line.startswith("## ") or line.startswith("### "):
            text = escaped[3:] if line.startswith("## ") else escaped[4:]
            story.append(Paragraph(f"<b>{text}</b>", heading_style))
        else:
            story.append(Paragraph(escaped, body_style))

    pdf.build(story)
    return buf.getvalue()

```

## `backend/services/i18n_service.py`
```python
"""Regional Indian Language registry, AI/Draft localization, and OCR language mapping."""

from __future__ import annotations

from typing import Any

SUPPORTED_LANGUAGES: dict[str, dict[str, str]] = {
    "en": {
        "code": "en",
        "name": "English",
        "native_name": "English",
        "ocr_lang": "eng",
        "llm_instruction": "Respond in formal Indian legal English.",
    },
    "hi": {
        "code": "hi",
        "name": "Hindi",
        "native_name": "हिन्दी",
        "ocr_lang": "hin+eng",
        "llm_instruction": (
            "Respond in clear Hindi (Devanagari script) suitable for Indian District & High Court practice, "
            "keeping exact Act names, Section numbers, and Supreme Court/High Court citations in English alongside Hindi explanations."
        ),
    },
    "mr": {
        "code": "mr",
        "name": "Marathi",
        "native_name": "मराठी",
        "ocr_lang": "mar+eng",
        "llm_instruction": (
            "Respond in formal Marathi (Devanagari script) for Maharashtra legal practice, "
            "keeping exact Act names, Section numbers, and SC/HC citations in English."
        ),
    },
    "ta": {
        "code": "ta",
        "name": "Tamil",
        "native_name": "தமிழ்",
        "ocr_lang": "tam+eng",
        "llm_instruction": (
            "Respond in formal Tamil for Madras High Court & Tamil Nadu District Court practice, "
            "keeping exact Act names, Section numbers, and SC/HC citations in English."
        ),
    },
    "te": {
        "code": "te",
        "name": "Telugu",
        "native_name": "తెలుగు",
        "ocr_lang": "tel+eng",
        "llm_instruction": (
            "Respond in formal Telugu for Andhra Pradesh & Telangana court practice, "
            "keeping exact Act names, Section numbers, and SC/HC citations in English."
        ),
    },
    "bn": {
        "code": "bn",
        "name": "Bengali",
        "native_name": "বাংলা",
        "ocr_lang": "ben+eng",
        "llm_instruction": (
            "Respond in formal Bengali for Calcutta High Court & West Bengal court practice, "
            "keeping exact Act names, Section numbers, and SC/HC citations in English."
        ),
    },
    "gu": {
        "code": "gu",
        "name": "Gujarati",
        "native_name": "ગુજરાતી",
        "ocr_lang": "guj+eng",
        "llm_instruction": (
            "Respond in formal Gujarati for Gujarat High Court & District Court practice, "
            "keeping exact Act names, Section numbers, and SC/HC citations in English."
        ),
    },
    "kn": {
        "code": "kn",
        "name": "Kannada",
        "native_name": "ಕನ್ನಡ",
        "ocr_lang": "kan+eng",
        "llm_instruction": (
            "Respond in formal Kannada for Karnataka High Court & District Court practice, "
            "keeping exact Act names, Section numbers, and SC/HC citations in English."
        ),
    },
}

REGIONAL_LEGAL_LABELS: dict[str, dict[str, str]] = {
    "hi": {
        "memo_heading": "भारतीय विधिक अनुसंधान एवं विश्लेषण ज्ञापन (हिन्दी)",
        "verified_law": "1. प्रमाणित कानून (अधिनियम एवं धाराएँ)",
        "precedents": "2. माननीय सर्वोच्च न्यायालय / उच्च न्यायालय के निर्णय",
        "interpretation": "3. विधिक विश्लेषण एवं व्याख्या",
        "strategy": "4. सुझाई गई रणनीति एवं अगले कदम (अधिवक्ता समीक्षा हेतु)",
        "disclaimer": (
            "विधिक अस्वीकरण: यह सामग्री केवल अधिवक्ता के शोध और समीक्षा सहायता के लिए है। "
            "न्यायालय में दाखिल करने से पहले योग्य अधिवक्ता द्वारा सत्यापन अनिवार्य है।"
        ),
        "draft_notice": "कानूनी नोटिस (LEGAL NOTICE)",
        "draft_bail": "ज़मानत प्रार्थना-पत्र (BAIL APPLICATION)",
        "draft_abail": "अग्रिम ज़मानत प्रार्थना-पत्र (ANTICIPATORY BAIL APPLICATION)",
        "draft_vakalatnama": "वकालतनामा (VAKALATNAMA)",
        "draft_review_note": "केवल अधिवक्ता की समीक्षा एवं अनुमोदन हेतु प्रारूप — बिना सत्यापन न्यायालय में दाखिल न करें।",
    },
    "mr": {
        "memo_heading": "भारतीय कायदेशीर संशोधन आणि विश्लेषण टिपण (मराठी)",
        "verified_law": "1. प्रमाणित कायदा (अधिनियम आणि कलमे)",
        "precedents": "2. सर्वोच्च / उच्च न्यायालयाचे न्यायनिवाडे",
        "interpretation": "3. कायदेशीर विश्लेषण आणि अर्थनिर्णय",
        "strategy": "4. सुचवलेली रणनीती आणि पुढील पावले (वकिलांच्या पुनरावलोकनासाठी)",
        "disclaimer": "सूचना: हे संशोधन केवळ पात्र वकिलांच्या मदतीसाठी आहे; प्रत्यक्ष दाखल करण्यापूर्वी सर्व संदर्भ तपासा.",
        "draft_notice": "कायदेशीर नोटीस (LEGAL NOTICE)",
        "draft_bail": "जामीन अर्ज (BAIL APPLICATION)",
        "draft_abail": "अटकपूर्व जामीन अर्ज (ANTICIPATORY BAIL APPLICATION)",
        "draft_vakalatnama": "वकालतनामा (VAKALATNAMA)",
        "draft_review_note": "केवळ वकिलांच्या पुनरावलोकनासाठी मसुदा — मंजुरीशिवाय दाखल करू नये.",
    },
    "ta": {
        "memo_heading": "இந்திய சட்ட ஆராய்ச்சி மற்றும் பகுப்பாய்வு குறிப்பு (தமிழ்)",
        "verified_law": "1. சரிபார்க்கப்பட்ட சட்டம் (சட்டங்கள் & பிரிவுகள்)",
        "precedents": "2. உச்ச நீதிமன்ற / உயர் நீதிமன்ற தீர்ப்புகள்",
        "interpretation": "3. சட்ட விளக்கம் மற்றும் பகுப்பாய்வு",
        "strategy": "4. பரிந்துரைக்கப்பட்ட செயல்முறை (வழக்கறிஞர் பார்வைக்கு)",
        "disclaimer": "அறிவிப்பு: இது தகுதியான வழக்கறிஞரின் ஆராய்ச்சி உதவிக்காக மட்டுமே; தொழில்முறை சட்ட ஆலோசனைக்கு மாற்றல்ல.",
        "draft_notice": "சட்ட அறிவிப்பு (LEGAL NOTICE)",
        "draft_bail": "பிணை மனு (BAIL APPLICATION)",
        "draft_abail": "முன்ஜாமீன் மனு (ANTICIPATORY BAIL APPLICATION)",
        "draft_vakalatnama": "வக்காலத்து நாமா (VAKALATNAMA)",
        "draft_review_note": "வழக்கறிஞர் ஒப்புதலுக்கான வரைவு மட்டுமே.",
    },
    "te": {
        "memo_heading": "భారతీయ న్యాయ పరిశోధన మరియు విశ్లేషణ పత్రం (తెలుగు)",
        "verified_law": "1. ధృవీకరించబడిన చట్టం (చట్టాలు & సెక్షన్లు)",
        "precedents": "2. సుప్రీంకోర్టు / హైకోర్టు తీర్పులు",
        "interpretation": "3. న్యాయ విశ్లేషణ",
        "strategy": "4. సూచించిన తదుపరి చర్యలు (న్యాయవాది సమీక్ష కోసం)",
        "disclaimer": "గమనిక: ఇది అర్హత కలిగిన న్యాయవాది పరిశోధన సహాయం కోసం మాత్రమే.",
        "draft_notice": "లీగల్ నోటీసు (LEGAL NOTICE)",
        "draft_bail": "బెయిల్ దరఖాస్తు (BAIL APPLICATION)",
        "draft_abail": "ముందస్తు బెయిల్ దరఖాస్తు (ANTICIPATORY BAIL)",
        "draft_vakalatnama": "వకాలత్నామా (VAKALATNAMA)",
        "draft_review_note": "న్యాయవాది సమీక్ష మరియు ఆమోదం కోసం మాత్రమే.",
    },
    "bn": {
        "memo_heading": "ভারতীয় আইনি গবেষণা ও বিশ্লেষণ স্মারকলিপি (বাংলা)",
        "verified_law": "1. যাচাইকৃত আইন (আইন ও ধারা)",
        "precedents": "2. সুপ্রিম কোর্ট ও হাইকোর্টের নজির",
        "interpretation": "3. আইনি ব্যাখ্যা ও বিশ্লেষণ",
        "strategy": "4. প্রস্তাবিত কৌশল ও পরবর্তী পদক্ষেপ (আইনজীবীর পর্যালোচনার জন্য)",
        "disclaimer": "সতর্কীকরণ: এটি কেবল যোগ্য আইনজীবীর গবেষণার সহায়তার জন্য প্রস্তুত।",
        "draft_notice": "আইনি নোটিশ (LEGAL NOTICE)",
        "draft_bail": "জামিনের আবেদন (BAIL APPLICATION)",
        "draft_abail": "আগাম জামিনের আবেদন (ANTICIPATORY BAIL)",
        "draft_vakalatnama": "ওকালতনামা (VAKALATNAMA)",
        "draft_review_note": "আইনজীবীর অনুমোদনের জন্য খসড়া।",
    },
    "gu": {
        "memo_heading": "ભારતીય કાયદાકીય સંશોધન અને વિશ્લેષણ નોંધ (ગુજરાતી)",
        "verified_law": "1. પ્રમાણિત કાયદો (અધિનિયમો અને કલમો)",
        "precedents": "2. સુપ્રીમ કોર્ટ / હાઈકોર્ટના ચુકાદાઓ",
        "interpretation": "3. કાયદાકીય અર્થઘટન અને વિશ્લેષણ",
        "strategy": "4. સૂચવેલ વ્યૂહરચના અને આગળના પગલાં (વકીલની સમીક્ષા માટે)",
        "disclaimer": "નોંધ: આ સામગ્રી માત્ર લાયકાત ધરાવતા વકીલની સંશોધન સહાય માટે છે.",
        "draft_notice": "કાનૂની નોટિસ (LEGAL NOTICE)",
        "draft_bail": "જામીન અરજી (BAIL APPLICATION)",
        "draft_abail": "આગોતરા જામીન અરજી (ANTICIPATORY BAIL)",
        "draft_vakalatnama": "વકાલતનામું (VAKALATNAMA)",
        "draft_review_note": "વકીલની સમીક્ષા અને મંજૂરી માટેનો મુસદ્દો.",
    },
    "kn": {
        "memo_heading": "ಭಾರತೀಯ ಕಾನೂನು ಸಂಶೋಧನೆ ಮತ್ತು ವಿಶ್ಲೇಷಣೆ ಟಿಪ್ಪಣಿ (ಕನ್ನಡ)",
        "verified_law": "1. ಪರಿಶೀಲಿಸಿದ ಕಾನೂನು (ಕಾಯಿದೆಗಳು ಮತ್ತು ಕಲಂಗಳು)",
        "precedents": "2. ಸುಪ್ರೀಂ ಕೋರ್ಟ್ / ಹೈಕೋರ್ಟ್ ತೀರ್ಪುಗಳು",
        "interpretation": "3. ಕಾನೂನು ವಿಶ್ಲೇಷಣೆ",
        "strategy": "4. ಶಿಫಾರಸು ಮಾಡಲಾದ ಮುಂದಿನ ಕ್ರಮಗಳು (ವಕೀಲರ ಪರಿಶೀಲನೆಗೆ)",
        "disclaimer": "ಸೂಚನೆ: ಇದು ಅರ್ಹ ವಕೀಲರ ಸಂಶೋಧನಾ ಸಹಾಯಕ್ಕಾಗಿ ಮಾತ್ರ.",
        "draft_notice": "ಕಾನೂನು ನೋಟಿಸ್ (LEGAL NOTICE)",
        "draft_bail": "ಜಾಮೀನು ಅರ್ಜಿ (BAIL APPLICATION)",
        "draft_abail": "ನಿರೀಕ್ಷಣಾ ಜಾಮೀನು ಅರ್ಜಿ (ANTICIPATORY BAIL)",
        "draft_vakalatnama": "ವಕಾಲತ್ತುನಾಮಾ (VAKALATNAMA)",
        "draft_review_note": "ವಕೀಲರ ಅನುಮೋದನೆಗಾಗಿ ಕರಡು ಮಾತ್ರ.",
    },
}


def normalize_lang(code: str | None) -> str:
    c = (code or "en").strip().lower()
    return c if c in SUPPORTED_LANGUAGES else "en"


def get_language_meta(code: str | None) -> dict[str, str]:
    return SUPPORTED_LANGUAGES[normalize_lang(code)]


def get_regional_labels(code: str | None) -> dict[str, str] | None:
    return REGIONAL_LEGAL_LABELS.get(normalize_lang(code))


def list_supported_languages() -> list[dict[str, str]]:
    return [
        {"code": v["code"], "name": v["name"], "native_name": v["native_name"], "ocr_lang": v["ocr_lang"]}
        for v in SUPPORTED_LANGUAGES.values()
    ]

```

## `backend/services/legal_research.py`
```python
"""Indian Legal Research Engine: Verified statutes, BNS/BNSS/BSA transitions, and landmark judgments."""

from __future__ import annotations

from typing import Any

import httpx

from backend.config import settings

# Verified Indian Statutory Provisions & Transitional Mappings (BNS/BNSS/BSA 2023 vs IPC/CrPC/IEA)
VERIFIED_STATUTES: list[dict[str, Any]] = [
    {
        "id": "stat-bns-103",
        "act_name": "Bharatiya Nyaya Sanhita, 2023 (BNS)",
        "section": "Section 103",
        "title": "Punishment for murder",
        "law_status": "Current Law (In Force from 1 July 2024)",
        "replaces": "IPC Section 302",
        "category": "Criminal",
        "summary": "Prescribes death or imprisonment for life, and fine, for murder; sub-section (2) covers mob lynching by 5 or more persons.",
        "keywords": ["murder", "homicide", "bns 103", "ipc 302", "life imprisonment"],
        "source_url": "https://www.indiacode.nic.in/",
    },
    {
        "id": "stat-ipc-302",
        "act_name": "Indian Penal Code, 1860 (IPC)",
        "section": "Section 302",
        "title": "Punishment for murder",
        "law_status": "Repealed / Transitional (Applies to offences committed before 1 July 2024)",
        "replaced_by": "BNS Section 103",
        "category": "Criminal",
        "summary": "Governs murder offences committed prior to 1 July 2024 under BNSS Section 531 saving clause.",
        "keywords": ["ipc 302", "murder", "repealed", "transitional"],
        "source_url": "https://www.indiacode.nic.in/",
    },
    {
        "id": "stat-bns-318",
        "act_name": "Bharatiya Nyaya Sanhita, 2023 (BNS)",
        "section": "Section 318",
        "title": "Cheating and dishonestly inducing delivery of property",
        "law_status": "Current Law (In Force from 1 July 2024)",
        "replaces": "IPC Sections 415 & 420",
        "category": "Criminal / Economic Offences",
        "summary": "Defines cheating and aggravated cheating involving inducement to deliver property or valuable security (up to 7 years imprisonment + fine under Sec 318(4)).",
        "keywords": ["cheating", "fraud", "420", "bns 318", "property", "dishonest inducement"],
        "source_url": "https://www.indiacode.nic.in/",
    },
    {
        "id": "stat-ipc-420",
        "act_name": "Indian Penal Code, 1860 (IPC)",
        "section": "Section 420",
        "title": "Cheating and dishonestly inducing delivery of property",
        "law_status": "Repealed / Transitional (Pre-1 July 2024 FIRs/offences)",
        "replaced_by": "BNS Section 318(4)",
        "category": "Criminal / Economic Offences",
        "summary": "Continues to apply to FIRs, trials, and proceedings for offences committed before 1 July 2024.",
        "keywords": ["ipc 420", "cheating", "fraud", "420"],
        "source_url": "https://www.indiacode.nic.in/",
    },
    {
        "id": "stat-bns-316",
        "act_name": "Bharatiya Nyaya Sanhita, 2023 (BNS)",
        "section": "Section 316",
        "title": "Criminal breach of trust",
        "law_status": "Current Law (In Force from 1 July 2024)",
        "replaces": "IPC Sections 405–409",
        "category": "Criminal / Economic Offences",
        "summary": "Dishonest misappropriation or conversion of entrusted property.",
        "keywords": ["breach of trust", "406", "409", "bns 316", "entrustment"],
        "source_url": "https://www.indiacode.nic.in/",
    },
    {
        "id": "stat-bnss-482",
        "act_name": "Bharatiya Nagarik Suraksha Sanhita, 2023 (BNSS)",
        "section": "Section 482",
        "title": "Direction for grant of bail to person apprehending arrest (Anticipatory Bail)",
        "law_status": "Current Law (In Force from 1 July 2024)",
        "replaces": "CrPC Section 438",
        "category": "Criminal Procedure",
        "summary": "Empowers High Court or Court of Session to grant pre-arrest bail subject to conditions.",
        "keywords": ["anticipatory bail", "pre-arrest bail", "bnss 482", "crpc 438", "bail"],
        "source_url": "https://www.indiacode.nic.in/",
    },
    {
        "id": "stat-crpc-438",
        "act_name": "Code of Criminal Procedure, 1973 (CrPC)",
        "section": "Section 438",
        "title": "Direction for grant of bail to person apprehending arrest",
        "law_status": "Repealed / Transitional (Pre-1 July 2024 pending applications/FIRs)",
        "replaced_by": "BNSS Section 482",
        "category": "Criminal Procedure",
        "summary": "Applies to transitional criminal proceedings instituted before 1 July 2024.",
        "keywords": ["crpc 438", "anticipatory bail", "bail"],
        "source_url": "https://www.indiacode.nic.in/",
    },
    {
        "id": "stat-bnss-483",
        "act_name": "Bharatiya Nagarik Suraksha Sanhita, 2023 (BNSS)",
        "section": "Section 483",
        "title": "Special powers of High Court or Court of Session regarding bail (Regular Bail)",
        "law_status": "Current Law (In Force from 1 July 2024)",
        "replaces": "CrPC Section 439",
        "category": "Criminal Procedure",
        "summary": "Governs regular bail applications before Sessions Court and High Court.",
        "keywords": ["regular bail", "bnss 483", "crpc 439", "bail", "custody"],
        "source_url": "https://www.indiacode.nic.in/",
    },
    {
        "id": "stat-bnss-35",
        "act_name": "Bharatiya Nagarik Suraksha Sanhita, 2023 (BNSS)",
        "section": "Section 35",
        "title": "When police may arrest without warrant & notice of appearance",
        "law_status": "Current Law (In Force from 1 July 2024)",
        "replaces": "CrPC Sections 41 & 41A",
        "category": "Criminal Procedure",
        "summary": "Requires reasoned satisfaction for arrest in offences punishable up to 7 years and mandates notice of appearance under Sec 35(3).",
        "keywords": ["arrest", "notice of appearance", "41a", "bnss 35", "arnesh kumar", "7 years"],
        "source_url": "https://www.indiacode.nic.in/",
    },
    {
        "id": "stat-bnss-528",
        "act_name": "Bharatiya Nagarik Suraksha Sanhita, 2023 (BNSS)",
        "section": "Section 528",
        "title": "Saving of inherent powers of High Court",
        "law_status": "Current Law (In Force from 1 July 2024)",
        "replaces": "CrPC Section 482",
        "category": "Criminal Procedure",
        "summary": "High Court inherent power to quash FIR/proceedings to prevent abuse of process of court or secure ends of justice.",
        "keywords": ["quashing", "inherent powers", "482 crpc", "bnss 528", "high court"],
        "source_url": "https://www.indiacode.nic.in/",
    },
    {
        "id": "stat-bsa-63",
        "act_name": "Bharatiya Sakshya Adhiniyam, 2023 (BSA)",
        "section": "Section 63",
        "title": "Admissibility of electronic records",
        "law_status": "Current Law (In Force from 1 July 2024)",
        "replaces": "Indian Evidence Act Section 65B",
        "category": "Evidence",
        "summary": "Mandates certificate under BSA Sec 63(4) (with Schedule format) signed by person in charge of computer/communication device and an expert.",
        "keywords": ["electronic evidence", "65b", "bsa 63", "certificate", "digital evidence", "whatsapp", "cctv"],
        "source_url": "https://www.indiacode.nic.in/",
    },
    {
        "id": "stat-iea-65b",
        "act_name": "Indian Evidence Act, 1872 (IEA)",
        "section": "Section 65B",
        "title": "Admissibility of electronic records",
        "law_status": "Repealed / Transitional (Pre-1 July 2024 trials)",
        "replaced_by": "BSA Section 63",
        "category": "Evidence",
        "summary": "Certificate mandatory for secondary electronic evidence per Arjun Panditrao Khotkar (2020) 7 SCC 1.",
        "keywords": ["65b", "electronic evidence", "evidence act", "arjun panditrao"],
        "source_url": "https://www.indiacode.nic.in/",
    },
    {
        "id": "stat-const-21",
        "act_name": "Constitution of India",
        "section": "Article 21",
        "title": "Protection of life and personal liberty",
        "law_status": "Current Law (Constitutional Provision)",
        "replaces": None,
        "category": "Constitutional",
        "summary": "No person shall be deprived of life or personal liberty except according to fair, just, and reasonable procedure established by law.",
        "keywords": ["article 21", "liberty", "bail", "speedy trial", "privacy", "fundamental right"],
        "source_url": "https://legislative.gov.in/constitution-of-india/",
    },
    {
        "id": "stat-const-226",
        "act_name": "Constitution of India",
        "section": "Article 226",
        "title": "Power of High Courts to issue certain writs",
        "law_status": "Current Law (Constitutional Provision)",
        "replaces": None,
        "category": "Constitutional",
        "summary": "Empowers High Courts to issue writs of Habeas Corpus, Mandamus, Prohibition, Quo Warranto, and Certiorari for fundamental or legal rights.",
        "keywords": ["writ", "article 226", "mandamus", "certiorari", "habeas corpus", "high court"],
        "source_url": "https://legislative.gov.in/constitution-of-india/",
    },
    {
        "id": "stat-cpc-o39r1",
        "act_name": "Code of Civil Procedure, 1908 (CPC)",
        "section": "Order XXXIX Rules 1 & 2",
        "title": "Temporary injunctions and interlocutory orders",
        "law_status": "Current Law (In Force)",
        "replaces": None,
        "category": "Civil Procedure",
        "summary": "Three-fold test for interim injunction: (1) prima facie case, (2) balance of convenience, (3) irreparable injury.",
        "keywords": ["injunction", "stay", "order 39", "cpc", "prima facie", "balance of convenience"],
        "source_url": "https://www.indiacode.nic.in/",
    },
    {
        "id": "stat-cpc-s80",
        "act_name": "Code of Civil Procedure, 1908 (CPC)",
        "section": "Section 80",
        "title": "Notice before instituting suit against Government or public officer",
        "law_status": "Current Law (In Force)",
        "replaces": None,
        "category": "Civil Procedure",
        "summary": "Mandates 2 months' prior written notice before filing a civil suit against Government or public officer unless urgent relief leave is granted under Sec 80(2).",
        "keywords": ["section 80", "cpc", "government notice", "legal notice", "public officer"],
        "source_url": "https://www.indiacode.nic.in/",
    },
    {
        "id": "stat-ni-138",
        "act_name": "Negotiable Instruments Act, 1881",
        "section": "Section 138 & Section 142",
        "title": "Dishonour of cheque for insufficiency of funds",
        "law_status": "Current Law (In Force)",
        "replaces": None,
        "category": "Commercial / Criminal",
        "summary": "Strict statutory timeline: cheque presentation within validity (3 months), demand notice within 30 days of return memo, 15 days for drawer to pay, complaint within 30 days thereafter.",
        "keywords": ["138", "cheque bounce", "ni act", "dishonour", "demand notice", "15 days"],
        "source_url": "https://www.indiacode.nic.in/",
    },
    {
        "id": "stat-ica-73",
        "act_name": "Indian Contract Act, 1872",
        "section": "Sections 73 & 74",
        "title": "Compensation for loss or damage caused by breach of contract",
        "law_status": "Current Law (In Force)",
        "replaces": None,
        "category": "Contract / Commercial",
        "summary": "Provides damages naturally arising from breach (Sec 73) and reasonable compensation not exceeding stipulated penalty/liquidated damages (Sec 74).",
        "keywords": ["contract", "breach", "damages", "section 73", "section 74", "liquidated damages"],
        "source_url": "https://www.indiacode.nic.in/",
    },
    {
        "id": "stat-sra-10",
        "act_name": "Specific Relief Act, 1963 (as amended in 2018)",
        "section": "Sections 10, 14 & 20",
        "title": "Specific performance of contracts & substituted performance",
        "law_status": "Current Law (In Force)",
        "replaces": None,
        "category": "Civil / Property / Commercial",
        "summary": "Post-2018 amendment makes specific performance the rule rather than discretionary exception, subject to Sec 11(2), 14, and 16 readiness and willingness.",
        "keywords": ["specific performance", "specific relief", "readiness and willingness", "property", "contract"],
        "source_url": "https://www.indiacode.nic.in/",
    },
    {
        "id": "stat-tpa-54",
        "act_name": "Transfer of Property Act, 1882",
        "section": "Section 54 & Section 53A",
        "title": "Sale of immovable property & Part performance",
        "law_status": "Current Law (In Force)",
        "replaces": None,
        "category": "Property",
        "summary": "Sale of immovable property valued >= Rs. 100 must be by registered instrument; Agreement to Sell alone does not confer title.",
        "keywords": ["sale deed", "immovable property", "section 54", "53a", "transfer of property", "title"],
        "source_url": "https://www.indiacode.nic.in/",
    },
    {
        "id": "stat-arb-11",
        "act_name": "Arbitration and Conciliation Act, 1996",
        "section": "Sections 9, 11 & 34",
        "title": "Interim measures, appointment of arbitrator, and setting aside arbitral award",
        "law_status": "Current Law (In Force)",
        "replaces": None,
        "category": "Arbitration / Commercial",
        "summary": "Sec 9 provides court interim measures; Sec 11 covers arbitrator appointment; Sec 34 restricts challenge to award within 3 months (+30 days max).",
        "keywords": ["arbitration", "section 9", "section 11", "section 34", "award", "arbitrator"],
        "source_url": "https://www.indiacode.nic.in/",
    },
    {
        "id": "stat-hma-13",
        "act_name": "Hindu Marriage Act, 1955",
        "section": "Sections 13, 13B & 24",
        "title": "Divorce, mutual consent divorce, and maintenance pendente lite",
        "law_status": "Current Law (In Force)",
        "replaces": None,
        "category": "Family Law",
        "summary": "Fault grounds under Sec 13, mutual consent under Sec 13B (6-month cooling-off waivable per Amardeep Singh v. Harveen Kaur), interim maintenance under Sec 24.",
        "keywords": ["divorce", "maintenance", "13b", "hindu marriage act", "family", "cruelty", "custody"],
        "source_url": "https://www.indiacode.nic.in/",
    },
    {
        "id": "stat-dpdp-2023",
        "act_name": "Digital Personal Data Protection Act, 2023",
        "section": "Sections 4, 6 & 8",
        "title": "Lawful processing, consent, and security safeguards for digital personal data",
        "law_status": "Current Law (Enacted 2023)",
        "replaces": None,
        "category": "Data Privacy / Technology",
        "summary": "Requires free, specific, informed consent, purpose limitation, reasonable security safeguards against data breaches, and data principal erasure rights.",
        "keywords": ["dpdp", "privacy", "data protection", "consent", "encryption"],
        "source_url": "https://www.meity.gov.in/",
    },
]

# Verified Landmark Supreme Court Judgments (Strictly real, verified citations)
VERIFIED_JUDGMENTS: list[dict[str, Any]] = [
    {
        "id": "judg-arnesh-kumar",
        "case_name": "Arnesh Kumar v. State of Bihar & Anr.",
        "citation": "(2014) 8 SCC 273",
        "court": "Supreme Court of India",
        "judges": "Justice Chandramauli Kr. Prasad, Justice Pinaki Chandra Ghose",
        "year": 2014,
        "acts": ["CrPC Section 41", "CrPC Section 41A", "BNSS Section 35", "IPC Section 498A"],
        "category": "Criminal / Bail",
        "legal_principle": "No automatic arrest for offences punishable with imprisonment up to 7 years; police must record reasons and serve Section 41A CrPC (now Section 35(3) BNSS) notice.",
        "summary": "Landmark ruling curbing mechanical arrests in offences carrying <= 7 years punishment. Magistrates must verify compliance before authorizing detention.",
        "source_url": "https://indiankanoon.org/doc/2982624/",
        "keywords": ["arrest", "41a", "bnss 35", "bail", "498a", "7 years", "arnesh kumar"],
    },
    {
        "id": "judg-satender-antil",
        "case_name": "Satender Kumar Antil v. Central Bureau of Investigation & Anr.",
        "citation": "(2022) 10 SCC 51",
        "court": "Supreme Court of India",
        "judges": "Justice Sanjay Kishan Kaul, Justice M.M. Sundresh",
        "year": 2022,
        "acts": ["CrPC Section 41A", "CrPC Section 439", "BNSS Section 35", "BNSS Section 483", "Constitution Article 21"],
        "category": "Criminal / Bail",
        "legal_principle": "Bail is the rule, jail is the exception; categorizes offences and directs expeditious disposal of bail applications without routine custody upon appearance after charge-sheet.",
        "summary": "Comprehensive bail guidelines across Categories A-D offences; mandates compliance with Section 41/41A CrPC (now BNSS 35) and timely bail hearings.",
        "source_url": "https://indiankanoon.org/doc/124584819/",
        "keywords": ["bail", "satender kumar antil", "439", "483", "custody", "charge sheet"],
    },
    {
        "id": "judg-sushila-aggarwal",
        "case_name": "Sushila Aggarwal & Ors. v. State (NCT of Delhi) & Anr.",
        "citation": "(2020) 5 SCC 1",
        "court": "Supreme Court of India (5-Judge Constitution Bench)",
        "judges": "Justice Arun Mishra, Justice Indira Banerjee, Justice Vineet Saran, Justice M.R. Shah, Justice S. Ravindra Bhat",
        "year": 2020,
        "acts": ["CrPC Section 438", "BNSS Section 482", "Constitution Article 21"],
        "category": "Criminal / Anticipatory Bail",
        "legal_principle": "Anticipatory bail protection need not invariably be limited to a fixed period and normally continues until end of trial unless special conditions justify restriction.",
        "summary": "Constitution Bench settled the law on duration and scope of anticipatory bail under Sec 438 CrPC (now Sec 482 BNSS).",
        "source_url": "https://indiankanoon.org/doc/52546560/",
        "keywords": ["anticipatory bail", "sushila aggarwal", "438", "bnss 482", "duration"],
    },
    {
        "id": "judg-lalita-kumari",
        "case_name": "Lalita Kumari v. Government of Uttar Pradesh & Ors.",
        "citation": "(2014) 2 SCC 1",
        "court": "Supreme Court of India (5-Judge Constitution Bench)",
        "judges": "CJI P. Sathasivam, Justice B.S. Chauhan, Justice Ranjana Prakash Desai, Justice Ranjan Gogoi, Justice S.A. Bobde",
        "year": 2014,
        "acts": ["CrPC Section 154", "BNSS Section 173"],
        "category": "Criminal Procedure",
        "legal_principle": "Registration of FIR is mandatory if information discloses commission of a cognizable offence; preliminary inquiry permitted only in limited categories (matrimonial, commercial, medical negligence, corruption, abnormal delay).",
        "summary": "Authoritative Constitution Bench ruling on mandatory FIR registration and narrow scope of preliminary inquiry.",
        "source_url": "https://indiankanoon.org/doc/10239019/",
        "keywords": ["fir", "cognizable offence", "154", "bnss 173", "preliminary inquiry", "lalita kumari"],
    },
    {
        "id": "judg-bhajan-lal",
        "case_name": "State of Haryana & Ors. v. Ch. Bhajan Lal & Ors.",
        "citation": "1992 Supp (1) SCC 335",
        "court": "Supreme Court of India",
        "judges": "Justice S. Ratnavel Pandian, Justice K. Jayachandra Reddy",
        "year": 1992,
        "acts": ["CrPC Section 482", "BNSS Section 528", "Constitution Article 226"],
        "category": "Criminal / Quashing",
        "legal_principle": "Laid down 7 illustrative categories where High Court may quash an FIR or criminal proceedings under inherent powers (e.g., allegations taken at face value disclose no offence, civil dispute given criminal cloak, mala fide prosecution).",
        "summary": "Foundational test for quashing FIRs under Sec 482 CrPC (now Sec 528 BNSS) / Art 226.",
        "source_url": "https://indiankanoon.org/doc/1033637/",
        "keywords": ["quashing", "fir", "bhajan lal", "482", "bnss 528", "civil dispute", "mala fide"],
    },
    {
        "id": "judg-arjun-panditrao",
        "case_name": "Arjun Panditrao Khotkar v. Kailash Kushanrao Gorantyal & Ors.",
        "citation": "(2020) 7 SCC 1",
        "court": "Supreme Court of India (3-Judge Bench)",
        "judges": "Justice R.F. Nariman, Justice S. Ravindra Bhat, Justice V. Ramasubramanian",
        "year": 2020,
        "acts": ["Indian Evidence Act Section 65B", "BSA Section 63"],
        "category": "Evidence",
        "legal_principle": "Certificate under Sec 65B(4) (now Sec 63(4) BSA) is a mandatory condition precedent for admissibility of secondary electronic evidence unless the original device itself is produced.",
        "summary": "Clarified Anvar P.V. and overruled Shafhi Mohammad on electronic evidence certification requirements.",
        "source_url": "https://indiankanoon.org/doc/172112169/",
        "keywords": ["electronic evidence", "65b", "bsa 63", "arjun panditrao", "certificate"],
    },
    {
        "id": "judg-meters-instruments",
        "case_name": "Meters and Instruments Private Limited & Anr. v. Kanchan Mehta",
        "citation": "(2018) 1 SCC 560",
        "court": "Supreme Court of India",
        "judges": "Justice Adarsh Kumar Goel, Justice Uday Umesh Lalit",
        "year": 2018,
        "acts": ["Negotiable Instruments Act, 1881 Section 138", "Negotiable Instruments Act, 1881 Section 143"],
        "category": "Commercial / NI Act",
        "legal_principle": "Section 138 NI Act cases are primarily compensatory; court may close proceedings upon full payment of cheque amount with reasonable interest/costs even without complainant consent in appropriate cases.",
        "summary": "Guidelines for speedy disposal and compounding/settlement in cheque dishonour cases under Sec 138 NI Act.",
        "source_url": "https://indiankanoon.org/doc/116913514/",
        "keywords": ["138", "cheque bounce", "ni act", "compounding", "settlement", "kanchan mehta"],
    },
    {
        "id": "judg-wander-antox",
        "case_name": "Wander Ltd. & Anr. v. Antox India P. Ltd.",
        "citation": "1990 Supp SCC 727",
        "court": "Supreme Court of India",
        "judges": "Justice M.N. Venkatachaliah, Justice N.D. Ojha, Justice J.S. Verma",
        "year": 1990,
        "acts": ["CPC Order XXXIX Rules 1 & 2", "Specific Relief Act"],
        "category": "Civil / Injunction",
        "legal_principle": "Appellate court will not interfere with trial court's discretionary grant/refusal of interim injunction unless discretion was exercised arbitrarily, capriciously, or perversely.",
        "summary": "Key precedent governing interlocutory injunctions and appellate interference under Order 39 CPC.",
        "source_url": "https://indiankanoon.org/doc/330608/",
        "keywords": ["injunction", "order 39", "cpc", "wander", "antox", "interim relief"],
    },
    {
        "id": "judg-suraj-lamp",
        "case_name": "Suraj Lamp & Industries Pvt. Ltd. v. State of Haryana & Anr.",
        "citation": "(2012) 1 SCC 656",
        "court": "Supreme Court of India",
        "judges": "Justice R.V. Raveendran, Justice A.K. Patnaik, Justice H.L. Gokhale",
        "year": 2012,
        "acts": ["Transfer of Property Act, 1882 Section 54", "Registration Act, 1908 Section 17"],
        "category": "Property",
        "legal_principle": "Immovable property can be legally and lawfully transferred/conveyed only by a registered deed of conveyance; GPA/SA/Will transactions do not convey title.",
        "summary": "Prohibited transfer of title via GPA/Agreement to Sell without registered Sale Deed.",
        "source_url": "https://indiankanoon.org/doc/1249032/",
        "keywords": ["property", "sale deed", "gpa", "suraj lamp", "section 54", "title"],
    },
    {
        "id": "judg-amardeep-singh",
        "case_name": "Amardeep Singh v. Harveen Kaur",
        "citation": "(2017) 8 SCC 746",
        "court": "Supreme Court of India",
        "judges": "Justice Adarsh Kumar Goel, Justice Uday Umesh Lalit",
        "year": 2017,
        "acts": ["Hindu Marriage Act, 1955 Section 13B(2)"],
        "category": "Family Law",
        "legal_principle": "The 6-month statutory waiting period under Section 13B(2) HMA for mutual consent divorce is directory, not mandatory, and can be waived where parties have genuinely settled and lived apart.",
        "summary": "Enabled courts to waive the 6-month cooling-off period in mutual consent divorce petitions.",
        "source_url": "https://indiankanoon.org/doc/44871212/",
        "keywords": ["divorce", "13b", "cooling off", "waiver", "hindu marriage act", "amardeep singh"],
    },
    {
        "id": "judg-puttaswamy",
        "case_name": "Justice K.S. Puttaswamy (Retd.) & Anr. v. Union of India & Ors.",
        "citation": "(2017) 10 SCC 1",
        "court": "Supreme Court of India (9-Judge Constitution Bench)",
        "judges": "CJI J.S. Khehar and 8 Companion Judges",
        "year": 2017,
        "acts": ["Constitution of India Article 21"],
        "category": "Constitutional / Privacy",
        "legal_principle": "Right to privacy is an intrinsic part of Article 21; any invasion must satisfy legality, legitimate State aim, and proportionality.",
        "summary": "9-Judge Bench affirming privacy as a fundamental right under the Constitution of India.",
        "source_url": "https://indiankanoon.org/doc/91938676/",
        "keywords": ["privacy", "article 21", "puttaswamy", "proportionality", "fundamental right"],
    },
]

# Quick IPC/CrPC/IEA -> BNS/BNSS/BSA Equivalence Table
TRANSITION_CROSSWALK: list[dict[str, str]] = [
    {"old_law": "IPC Sec 302 (Murder)", "new_law": "BNS Sec 103", "notes": "Added Sec 103(2) for mob lynching"},
    {"old_law": "IPC Sec 304 (Culpable Homicide)", "new_law": "BNS Sec 105", "notes": "Punishment for culpable homicide not amounting to murder"},
    {"old_law": "IPC Sec 376 (Rape)", "new_law": "BNS Sec 64", "notes": "Sexual offences consolidated in Chapter V"},
    {"old_law": "IPC Sec 406 / 409 (Criminal Breach of Trust)", "new_law": "BNS Sec 316", "notes": "Consolidated under Sec 316(2)–(5)"},
    {"old_law": "IPC Sec 420 (Cheating)", "new_law": "BNS Sec 318(4)", "notes": "Cheating and dishonestly inducing delivery of property"},
    {"old_law": "IPC Sec 498A (Cruelty by Husband/Relatives)", "new_law": "BNS Sec 85 & 86", "notes": "Retained substance with cruelty defined in Sec 86"},
    {"old_law": "IPC Sec 506 (Criminal Intimidation)", "new_law": "BNS Sec 351", "notes": "Criminal intimidation"},
    {"old_law": "CrPC Sec 41 / 41A (Arrest & Notice)", "new_law": "BNSS Sec 35", "notes": "Includes DSP permission safeguard for elderly/infirm in <=3 yr offences"},
    {"old_law": "CrPC Sec 154 (FIR)", "new_law": "BNSS Sec 173", "notes": "Statutory recognition of Zero FIR and e-FIR"},
    {"old_law": "CrPC Sec 156(3) (Magistrate Investigation Order)", "new_law": "BNSS Sec 175(3)", "notes": "Requires affidavit & consideration of police refusal"},
    {"old_law": "CrPC Sec 438 (Anticipatory Bail)", "new_law": "BNSS Sec 482", "notes": "Omitted earlier state-specific provisos"},
    {"old_law": "CrPC Sec 439 (Regular Bail)", "new_law": "BNSS Sec 483", "notes": "Special powers of HC/Sessions Court"},
    {"old_law": "CrPC Sec 482 (Inherent Powers / Quashing)", "new_law": "BNSS Sec 528", "notes": "Inherent powers of High Court"},
    {"old_law": "Indian Evidence Act Sec 65B (Electronic Evidence)", "new_law": "BSA Sec 63", "notes": "Electronic records + prescribed certificate format in Schedule"},
]


def _score_match(text_fields: list[str], query: str) -> int:
    q = query.lower().strip()
    if not q:
        return 1
    tokens = [t for t in q.replace(",", " ").split() if len(t) >= 2]
    joined = " ".join(f or "" for f in text_fields).lower()
    score = 0
    if q in joined:
        score += 10
    for tok in tokens:
        if tok in joined:
            score += 2
    return score


async def search_indian_law(
    *,
    query: str = "",
    act_name: str = "",
    section: str = "",
    court_name: str = "",
    judge_name: str = "",
    year: int | None = None,
    citation: str = "",
    include_live_ik: bool = True,
) -> dict[str, Any]:
    """Search verified Indian statutes, transitional mappings, and landmark judgments."""
    combined_q = " ".join(x for x in [query, act_name, section, citation, court_name, judge_name] if x).strip()

    matched_statutes = []
    for s in VERIFIED_STATUTES:
        if act_name and act_name.lower() not in s["act_name"].lower():
            continue
        if section and section.lower() not in (s["section"] + " " + " ".join(s["keywords"])).lower():
            continue
        score = _score_match(
            [s["act_name"], s["section"], s["title"], s["summary"], s["category"], " ".join(s["keywords"])],
            combined_q or query,
        )
        if not combined_q or score > 0:
            matched_statutes.append((score, s))

    matched_statutes.sort(key=lambda x: x[0], reverse=True)

    matched_judgments = []
    for j in VERIFIED_JUDGMENTS:
        if court_name and court_name.lower() not in j["court"].lower():
            continue
        if judge_name and judge_name.lower() not in j["judges"].lower():
            continue
        if year and j["year"] != year:
            continue
        if citation and citation.lower() not in j["citation"].lower():
            continue
        score = _score_match(
            [j["case_name"], j["citation"], j["court"], j["judges"], j["legal_principle"], j["summary"], " ".join(j["acts"]), " ".join(j["keywords"])],
            combined_q or query,
        )
        if not combined_q or score > 0:
            matched_judgments.append((score, j))

    matched_judgments.sort(key=lambda x: x[0], reverse=True)

    # Optional authorized India Kanoon API lookup if token is configured
    live_ik_results: list[dict[str, Any]] = []
    ik_status = "Not configured (using Verified Local Indian Legal Corpus). Set INDIA_KANOON_API_TOKEN to enable live repository search."
    if include_live_ik and settings.india_kanoon_api_token and combined_q:
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                resp = await client.post(
                    f"{settings.india_kanoon_base_url.rstrip('/')}/search/",
                    headers={"Authorization": f"Token {settings.india_kanoon_api_token}"},
                    data={"formInput": combined_q, "pagenum": 0},
                )
                if resp.status_code == 200:
                    payload = resp.json()
                    for doc in (payload.get("docs") or [])[:5]:
                        doc_id = doc.get("tid")
                        live_ik_results.append(
                            {
                                "case_name": doc.get("title", "Untitled Judgment"),
                                "court": doc.get("docsource", "India Kanoon"),
                                "citation": f"IK Doc #{doc_id}" if doc_id else "India Kanoon",
                                "summary": doc.get("headline", ""),
                                "source_url": f"https://indiankanoon.org/doc/{doc_id}/" if doc_id else "https://indiankanoon.org/",
                                "source": "India Kanoon Authorized API",
                            }
                        )
                    ik_status = f"Live India Kanoon API connected ({len(live_ik_results)} results)"
                else:
                    ik_status = f"India Kanoon API returned HTTP {resp.status_code}; showing Verified Local Corpus."
        except Exception as exc:
            ik_status = f"India Kanoon API unreachable ({type(exc).__name__}); showing Verified Local Corpus."

    return {
        "statutes": [item[1] for item in matched_statutes[:12]],
        "judgments": [item[1] for item in matched_judgments[:12]],
        "live_india_kanoon_results": live_ik_results,
        "transition_crosswalk": TRANSITION_CROSSWALK,
        "india_kanoon_status": ik_status,
        "disclaimer": (
            "Statutory and precedent references distinguish Current Law (BNS/BNSS/BSA 2023 effective 1 July 2024) "
            "from Repealed/Transitional laws (IPC/CrPC/IEA). Always verify latest Gazette notifications and official "
            "Supreme Court/High Court copies before filing."
        ),
    }

```

## `frontend/css/styles.css`
```css
:root {
  --navy-950: #060d1a;
  --navy-900: #0b1528;
  --navy-800: #13223e;
  --navy-700: #1c3157;
  --gold-500: #c9a227;
  --gold-400: #dfb93e;
  --gold-100: #fbf5df;
  --white: #ffffff;
  --bg-page: #f4f6fa;
  --bg-subtle: #edf1f7;
  --border: #dce3ee;
  --text-main: #0f172a;
  --text-muted: #52627a;
  --success: #0f766e;
  --success-bg: #e6f6f4;
  --warning: #b45309;
  --warning-bg: #fef3c7;
  --danger: #b91c1c;
  --danger-bg: #fee2e2;
  --info: #1d4ed8;
  --info-bg: #dbeafe;
  --shadow-sm: 0 1px 3px rgba(11, 21, 40, 0.07);
  --shadow-md: 0 6px 20px rgba(11, 21, 40, 0.1);
  --radius: 10px;
}

* { box-sizing: border-box; }
html, body {
  margin: 0; padding: 0;
  font-family: "Inter", "Segoe UI", system-ui, -apple-system, sans-serif;
  background: var(--bg-page);
  color: var(--text-main);
  font-size: 14px;
  line-height: 1.5;
}
h1, h2, h3, h4 {
  margin: 0 0 0.5rem 0;
  font-weight: 700;
  color: var(--navy-900);
}
.serif-title {
  font-family: "Georgia", "Times New Roman", serif;
  letter-spacing: -0.01em;
}
a { color: var(--navy-700); text-decoration: none; }
a:hover { text-decoration: underline; }

/* Layout */
.app-shell { display: flex; min-height: 100vh; }
.sidebar {
  width: 260px;
  background: linear-gradient(180deg, var(--navy-950) 0%, var(--navy-900) 100%);
  color: var(--white);
  display: flex;
  flex-direction: column;
  flex-shrink: 0;
  border-right: 1px solid rgba(201, 162, 39, 0.25);
  transition: transform 0.2s ease;
  z-index: 40;
}
.sidebar-brand {
  padding: 18px 18px 14px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.1);
  display: flex;
  align-items: center;
  gap: 12px;
}
.brand-text strong {
  display: block; font-size: 16px; color: var(--white); letter-spacing: 0.02em;
}
.brand-text span {
  display: block; font-size: 11px; color: var(--gold-400); text-transform: uppercase; letter-spacing: 0.08em;
}
.sidebar-nav {
  flex: 1; padding: 12px 10px; overflow-y: auto;
  display: flex; flex-direction: column; gap: 3px;
}
.nav-item {
  display: flex; align-items: center; gap: 10px;
  padding: 9px 12px; border-radius: 8px;
  color: #cbd5e1; cursor: pointer; font-weight: 500;
  border: none; background: transparent; width: 100%; text-align: left; font-size: 13.5px;
  transition: background 0.15s, color 0.15s;
}
.nav-item:hover { background: rgba(255, 255, 255, 0.08); color: var(--white); }
.nav-item.active {
  background: linear-gradient(90deg, rgba(201, 162, 39, 0.24), rgba(201, 162, 39, 0.08));
  color: var(--gold-400);
  border-left: 3px solid var(--gold-500);
  font-weight: 600;
}
.nav-icon { width: 18px; text-align: center; font-size: 14px; opacity: 0.9; }
.sidebar-footer {
  padding: 12px 14px;
  border-top: 1px solid rgba(255, 255, 255, 0.1);
  font-size: 12px; color: #94a3b8;
}

.main-area { flex: 1; display: flex; flex-direction: column; min-width: 0; }
.topbar {
  background: var(--white);
  border-bottom: 1px solid var(--border);
  padding: 10px 22px;
  display: flex; align-items: center; justify-content: space-between; gap: 14px;
  position: sticky; top: 0; z-index: 30;
}
.topbar-left { display: flex; align-items: center; gap: 12px; flex: 1; min-width: 0; }
.menu-toggle {
  display: none; background: var(--bg-subtle); border: 1px solid var(--border);
  border-radius: 7px; padding: 6px 10px; cursor: pointer; font-size: 16px;
}
.global-search-wrap { position: relative; flex: 1; max-width: 480px; }
.global-search-input {
  width: 100%; padding: 8px 14px 8px 34px;
  border: 1px solid var(--border); border-radius: 8px;
  background: var(--bg-page); font-size: 13px; color: var(--text-main);
}
.global-search-input:focus { outline: 2px solid rgba(201, 162, 39, 0.4); background: var(--white); }
.search-icon { position: absolute; left: 11px; top: 50%; transform: translateY(-50%); color: var(--text-muted); }
.search-dropdown {
  position: absolute; top: calc(100% + 6px); left: 0; right: 0;
  background: var(--white); border: 1px solid var(--border); border-radius: var(--radius);
  box-shadow: var(--shadow-md); max-height: 420px; overflow-y: auto; z-index: 60; padding: 10px;
}
.topbar-right { display: flex; align-items: center; gap: 12px; }
.workspace-pill {
  background: var(--navy-900); color: var(--gold-400);
  padding: 5px 11px; border-radius: 20px; font-size: 12px; font-weight: 600;
  border: 1px solid rgba(201, 162, 39, 0.4); max-width: 240px;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.icon-btn {
  position: relative; background: var(--bg-subtle); border: 1px solid var(--border);
  border-radius: 8px; padding: 7px 11px; cursor: pointer; color: var(--navy-900); font-weight: 600;
}
.badge-dot {
  position: absolute; top: -5px; right: -5px; background: var(--danger); color: var(--white);
  font-size: 10px; font-weight: 700; padding: 1px 5px; border-radius: 10px;
}

.content-body { padding: 22px; max-width: 1440px; width: 100%; margin: 0 auto; }

/* Cards, Buttons, Inputs, Badges */
.card {
  background: var(--white); border: 1px solid var(--border);
  border-radius: var(--radius); padding: 18px; box-shadow: var(--shadow-sm);
}
.card-header {
  display: flex; align-items: center; justify-content: space-between;
  gap: 10px; margin-bottom: 14px; padding-bottom: 10px; border-bottom: 1px solid var(--bg-subtle);
}
.grid { display: grid; gap: 16px; }
.grid-4 { grid-template-columns: repeat(4, minmax(0, 1fr)); }
.grid-3 { grid-template-columns: repeat(3, minmax(0, 1fr)); }
.grid-2 { grid-template-columns: repeat(2, minmax(0, 1fr)); }

.kpi-card {
  background: var(--white); border: 1px solid var(--border); border-radius: var(--radius);
  padding: 16px; box-shadow: var(--shadow-sm); border-top: 3px solid var(--navy-800);
}
.kpi-card.gold { border-top-color: var(--gold-500); }
.kpi-card.danger { border-top-color: var(--danger); }
.kpi-card.success { border-top-color: var(--success); }
.kpi-label { font-size: 12px; color: var(--text-muted); text-transform: uppercase; letter-spacing: 0.04em; font-weight: 600; }
.kpi-value { font-size: 26px; font-weight: 800; color: var(--navy-900); margin-top: 4px; }
.kpi-sub { font-size: 12px; color: var(--text-muted); margin-top: 4px; }

.btn {
  display: inline-flex; align-items: center; justify-content: center; gap: 6px;
  padding: 8px 14px; border-radius: 8px; border: 1px solid transparent;
  font-weight: 600; font-size: 13px; cursor: pointer; transition: all 0.15s;
}
.btn-primary { background: var(--navy-900); color: var(--white); }
.btn-primary:hover { background: var(--navy-700); }
.btn-gold { background: var(--gold-500); color: var(--navy-950); }
.btn-gold:hover { background: var(--gold-400); }
.btn-outline { background: var(--white); color: var(--navy-900); border-color: var(--border); }
.btn-outline:hover { background: var(--bg-subtle); }
.btn-danger { background: var(--danger-bg); color: var(--danger); border-color: #fecaca; }
.btn-sm { padding: 5px 10px; font-size: 12px; }

.form-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; }
.form-group { display: flex; flex-direction: column; gap: 5px; }
.form-group.full { grid-column: 1 / -1; }
.form-group label { font-size: 12px; font-weight: 600; color: var(--navy-800); }
.input, select, textarea {
  width: 100%; padding: 8px 11px; border: 1px solid var(--border);
  border-radius: 7px; font-size: 13.5px; font-family: inherit; background: var(--white);
}
.input:focus, select:focus, textarea:focus { outline: 2px solid rgba(201, 162, 39, 0.35); border-color: var(--gold-500); }

.badge {
  display: inline-flex; align-items: center; gap: 4px;
  padding: 2px 9px; border-radius: 20px; font-size: 11.5px; font-weight: 600;
}
.badge-navy { background: var(--navy-900); color: var(--gold-400); }
.badge-gold { background: var(--gold-100); color: #8a6906; border: 1px solid #ecd585; }
.badge-success { background: var(--success-bg); color: var(--success); }
.badge-warning { background: var(--warning-bg); color: var(--warning); }
.badge-danger { background: var(--danger-bg); color: var(--danger); }
.badge-info { background: var(--info-bg); color: var(--info); }
.badge-muted { background: var(--bg-subtle); color: var(--text-muted); }

/* Tables */
.table-wrap { overflow-x: auto; }
table { width: 100%; border-collapse: collapse; font-size: 13px; }
th, td { text-align: left; padding: 10px 12px; border-bottom: 1px solid var(--bg-subtle); vertical-align: top; }
th { font-size: 11.5px; text-transform: uppercase; letter-spacing: 0.04em; color: var(--text-muted); background: #fafbfd; }
tr:hover td { background: #f8fafd; }

/* Tabs */
.tabs { display: flex; gap: 6px; border-bottom: 1px solid var(--border); margin-bottom: 16px; flex-wrap: wrap; }
.tab-btn {
  padding: 8px 14px; border: none; background: transparent; cursor: pointer;
  font-weight: 600; color: var(--text-muted); border-bottom: 2px solid transparent; font-size: 13px;
}
.tab-btn.active { color: var(--navy-900); border-bottom-color: var(--gold-500); }

/* Auth Screen */
.auth-wrapper {
  min-height: 100vh;
  background: radial-gradient(circle at top right, #1b2f54 0%, var(--navy-950) 65%);
  display: flex; align-items: center; justify-content: center; padding: 24px;
}
.auth-container {
  max-width: 980px; width: 100%; display: grid;
  grid-template-columns: 1fr 1.15fr; background: var(--white);
  border-radius: 14px; overflow: hidden; box-shadow: 0 24px 60px rgba(0, 0, 0, 0.35);
}
.auth-hero {
  background: linear-gradient(160deg, var(--navy-900), var(--navy-800));
  color: var(--white); padding: 34px; display: flex; flex-direction: column; justify-content: space-between;
  border-right: 2px solid rgba(201, 162, 39, 0.35);
}
.auth-hero h1 { color: var(--white); font-size: 24px; }
.auth-hero p { color: #cbd5e1; }
.auth-panel { padding: 32px; overflow-y: auto; max-height: 92vh; }

/* Calendar Grid */
.cal-grid { display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); gap: 6px; }
.cal-day-head { font-size: 11px; font-weight: 700; text-align: center; color: var(--text-muted); padding: 6px 0; }
.cal-cell {
  min-height: 86px; border: 1px solid var(--border); border-radius: 8px; padding: 6px;
  background: var(--white); font-size: 11.5px;
}
.cal-cell.today { border-color: var(--gold-500); background: #fffdf5; }
.cal-cell.empty { background: #f8fafc; opacity: 0.6; }
.cal-ev {
  margin-top: 3px; padding: 2px 5px; border-radius: 4px;
  background: var(--navy-900); color: var(--gold-400);
  font-size: 10.5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; cursor: pointer;
}

/* Notices & Alerts */
.notice-box {
  padding: 11px 14px; border-radius: 8px; font-size: 12.5px;
  border-left: 4px solid var(--gold-500); background: var(--gold-100); color: #574104;
}
.notice-box.info { border-left-color: var(--info); background: var(--info-bg); color: #1e3a8a; }
.notice-box.danger { border-left-color: var(--danger); background: var(--danger-bg); color: #7f1d1d; }

/* Modals & Toasts */
.modal-backdrop {
  position: fixed; inset: 0; background: rgba(6, 13, 26, 0.6);
  display: flex; align-items: center; justify-content: center; padding: 20px; z-index: 100;
}
.modal-box {
  background: var(--white); border-radius: 12px; max-width: 820px; width: 100%;
  max-height: 90vh; display: flex; flex-direction: column; box-shadow: 0 20px 50px rgba(0,0,0,0.3);
}
.modal-head {
  padding: 14px 20px; border-bottom: 1px solid var(--border);
  display: flex; align-items: center; justify-content: space-between;
}
.modal-body { padding: 18px 20px; overflow-y: auto; }
.toast-container {
  position: fixed; bottom: 20px; right: 20px; z-index: 120;
  display: flex; flex-direction: column; gap: 8px;
}
.toast {
  background: var(--navy-900); color: var(--white); padding: 10px 16px;
  border-radius: 8px; border-left: 4px solid var(--gold-500); box-shadow: var(--shadow-md);
  font-size: 13px; max-width: 360px;
}
.toast.error { border-left-color: #ef4444; }

.boot-loader {
  min-height: 100vh; display: flex; flex-direction: column;
  align-items: center; justify-content: center; background: var(--navy-900); color: var(--white);
}
.boot-spinner {
  width: 36px; height: 36px; border: 3px solid rgba(255,255,255,0.2);
  border-top-color: var(--gold-500); border-radius: 50%; animation: spin 0.8s linear infinite; margin-bottom: 12px;
}
@keyframes spin { to { transform: rotate(360deg); } }

.ai-chat-bubble {
  padding: 14px 16px; border-radius: 10px; margin-bottom: 12px;
  border: 1px solid var(--border);
}
.ai-chat-bubble.user { background: var(--navy-900); color: var(--white); margin-left: 12%; }
.ai-chat-bubble.assistant { background: var(--white); margin-right: 6%; border-left: 4px solid var(--gold-500); }

@media (max-width: 960px) {
  .grid-4 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .grid-3, .grid-2, .form-grid, .auth-container { grid-template-columns: 1fr; }
  .sidebar { position: fixed; top: 0; bottom: 0; left: 0; transform: translateX(-100%); }
  .sidebar.open { transform: translateX(0); }
  .menu-toggle { display: inline-flex; }
}

```

## `frontend/index.html`
```html
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>NyayAI – Smart Legal Assistant</title>
  <link rel="stylesheet" href="/static/css/styles.css" />
</head>
<body>
  <div id="app-root">
    <div class="boot-loader">
      <div class="boot-spinner"></div>
      <p>Initializing NyayAI – Smart Legal Assistant...</p>
    </div>
  </div>
  <div id="modal-root"></div>
  <div id="toast-root" class="toast-container"></div>

  <script src="/static/js/api.js"></script>
  <script src="/static/js/i18n.js"></script>
  <script src="/static/js/components.js"></script>
  <script src="/static/js/views_core.js"></script>
  <script src="/static/js/views_practice.js"></script>
  <script src="/static/js/views_ai_legal.js"></script>
  <script src="/static/js/views_admin.js"></script>
  <script src="/static/js/app.js"></script>
</body>
</html>

```

## `frontend/js/api.js`
```javascript
/**
 * NyayAI REST API Client with JWT Bearer Token & Auto-Session Handling
 */
window.NyayAPI = (() => {
  const TOKEN_KEY = "nyayai_token";
  const USER_KEY = "nyayai_user";

  function getToken() {
    return localStorage.getItem(TOKEN_KEY);
  }
  function setSession(token, user) {
    localStorage.setItem(TOKEN_KEY, token);
    localStorage.setItem(USER_KEY, JSON.stringify(user));
  }
  function clearSession() {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(USER_KEY);
  }
  function getStoredUser() {
    try {
      return JSON.parse(localStorage.getItem(USER_KEY) || "null");
    } catch {
      return null;
    }
  }

  async function request(path, options = {}) {
    const headers = new Headers(options.headers || {});
    const token = getToken();
    if (token) headers.set("Authorization", `Bearer ${token}`);
    if (!(options.body instanceof FormData) && !headers.has("Content-Type") && options.body) {
      headers.set("Content-Type", "application/json");
    }
    const resp = await fetch(path, { ...options, headers });
    if (resp.status === 401 && !path.includes("/api/auth/login")) {
      clearSession();
      window.dispatchEvent(new Event("nyayai:unauthorized"));
      throw new Error("Session expired. Please log in again.");
    }
    const contentType = resp.headers.get("content-type") || "";
    if (!resp.ok) {
      let msg = `Request failed (${resp.status})`;
      if (contentType.includes("application/json")) {
        const data = await resp.json();
        msg = data.detail || msg;
      }
      throw new Error(msg);
    }
    if (contentType.includes("application/json")) {
      return resp.json();
    }
    return resp;
  }

  function authedUrl(path) {
    const token = getToken();
    const sep = path.includes("?") ? "&" : "?";
    return `${path}${sep}token=${encodeURIComponent(token || "")}`;
  }

  return {
    getToken,
    setSession,
    clearSession,
    getStoredUser,
    request,
    authedUrl,
    get: (p) => request(p),
    post: (p, body) => request(p, { method: "POST", body: body instanceof FormData ? body : JSON.stringify(body || {}) }),
    put: (p, body) => request(p, { method: "PUT", body: JSON.stringify(body || {}) }),
    patch: (p, body) => request(p, { method: "PATCH", body: JSON.stringify(body || {}) }),
    del: (p) => request(p, { method: "DELETE" }),
  };
})();

```

## `frontend/js/app.js`
```javascript
/**
 * NyayAI – Smart Legal Assistant | Main SPA Router & Shell
 */
(() => {
  const { esc, logoSVG, toast, openModal, closeModal } = window.NyayUI;
  const Core = window.NyayViewsCore;
  const Practice = window.NyayViewsPractice;
  const AI = window.NyayViewsAI;
  const Admin = window.NyayViewsAdmin;

  // Exact 12 sidebar navigation items requested
  const NAV_ITEMS = [
    { id: "dashboard", key: "nav_dashboard", icon: "📊" },
    { id: "cases", key: "nav_cases", icon: "📁" },
    { id: "add-case", key: "nav_add_case", icon: "➕" },
    { id: "clients", key: "nav_clients", icon: "👥" },
    { id: "calendar", key: "nav_calendar", icon: "📅" },
    { id: "ai-assistant", key: "nav_ai", icon: "⚖" },
    { id: "research", key: "nav_research", icon: "📚" },
    { id: "documents", key: "nav_documents", icon: "🗂" },
    { id: "drafts", key: "nav_drafts", icon: "📝" },
    { id: "tasks", key: "nav_tasks", icon: "⏰" },
    { id: "reports", key: "nav_reports", icon: "📈" },
    { id: "settings", key: "nav_settings", icon: "⚙" },
  ];

  let currentUser = null;
  let currentRoute = "dashboard";
  let currentParams = {};

  const root = document.getElementById("app-root");

  function renderShell() {
    const t = window.NyayI18n.t;
    root.innerHTML = `
      <div class="app-shell">
        <aside class="sidebar" id="sidebar">
          <div class="sidebar-brand">
            ${logoSVG(36)}
            <div class="brand-text">
              <strong>NyayAI</strong>
              <span>${esc(t("brand_sub"))}</span>
            </div>
          </div>
          <nav class="sidebar-nav">
            ${NAV_ITEMS.map(
              (item) => `
              <button class="nav-item ${currentRoute === item.id || (currentRoute === "case-detail" && item.id === "cases") ? "active" : ""}" data-nav="${item.id}">
                <span class="nav-icon">${item.icon}</span>
                <span>${esc(t(item.key))}</span>
              </button>`
            ).join("")}
          </nav>
          <div class="sidebar-footer">
            <div style="font-weight:600;color:#fff;">${esc(currentUser.full_name)}</div>
            <div>${esc(currentUser.role.toUpperCase())} ${currentUser.bar_enrolment_no ? "• " + esc(currentUser.bar_enrolment_no) : ""}</div>
            <button class="btn btn-outline btn-sm" id="logout-btn" style="margin-top:8px;width:100%;background:rgba(255,255,255,0.08);color:#fff;border-color:rgba(255,255,255,0.2);">${esc(t("sign_out"))}</button>
          </div>
        </aside>

        <div class="main-area">
          <header class="topbar">
            <div class="topbar-left">
              <button class="menu-toggle" id="menu-toggle">☰</button>
              <div class="global-search-wrap">
                <span class="search-icon">🔍</span>
                <input class="global-search-input" id="global-search-in" placeholder="${esc(t("search_ph"))}" autocomplete="off" />
                <div class="search-dropdown" id="global-search-drop" style="display:none;"></div>
              </div>
            </div>
            <div class="topbar-right">
              <select id="topbar-lang-select" aria-label="Language" style="width:auto;padding:6px 8px;font-size:12.5px;font-weight:600;">
                ${window.NyayI18n.renderLangOptions()}
              </select>
              <span class="workspace-pill" title="${esc(currentUser.workspace?.name || "")}">🏛 ${esc(currentUser.workspace?.name || "Private Chamber")}</span>
              <button class="icon-btn" id="notif-bell-btn">🔔 ${esc(t("alerts"))} <span class="badge-dot" id="notif-count" style="display:none;">0</span></button>
            </div>
          </header>
          <main class="content-body" id="view-container"></main>
        </div>
      </div>`;

    document.getElementById("topbar-lang-select").onchange = async (e) => {
      const code = window.NyayI18n.setLang(e.target.value);
      try {
        currentUser = await NyayAPI.put("/api/auth/me", { preferred_language: code });
        NyayAPI.setSession(NyayAPI.getToken(), currentUser);
      } catch {}
      renderShell();
    };

    document.getElementById("menu-toggle").onclick = () => {
      document.getElementById("sidebar").classList.toggle("open");
    };
    document.querySelectorAll("[data-nav]").forEach((btn) => {
      btn.onclick = () => {
        document.getElementById("sidebar").classList.remove("open");
        navigate(btn.dataset.nav);
      };
    });
    document.getElementById("logout-btn").onclick = async () => {
      try { await NyayAPI.post("/api/auth/logout", {}); } catch {}
      NyayAPI.clearSession();
      currentUser = null;
      boot();
    };

    setupGlobalSearch();
    setupNotifications();
    renderCurrentView();
  }

  function navigate(route, params = {}) {
    currentRoute = route;
    currentParams = params;
    document.querySelectorAll("[data-nav]").forEach((btn) => {
      const isMatch = btn.dataset.nav === route || (route === "case-detail" && btn.dataset.nav === "cases");
      btn.classList.toggle("active", isMatch);
    });
    renderCurrentView();
  }

  async function renderCurrentView() {
    const el = document.getElementById("view-container");
    if (!el) return;
    switch (currentRoute) {
      case "dashboard": return Core.renderDashboard(el, navigate);
      case "cases": return Core.renderCasesList(el, navigate);
      case "add-case": return Core.renderAddEditCase(el, navigate, currentParams);
      case "case-detail": return Core.renderCaseDetail(el, navigate, currentParams);
      case "clients": return Practice.renderClients(el, navigate);
      case "calendar": return Practice.renderCalendar(el, navigate);
      case "ai-assistant": return AI.renderAIAssistant(el, navigate, currentParams);
      case "research": return AI.renderLegalResearch(el);
      case "documents": return Practice.renderDocuments(el);
      case "drafts": return AI.renderDrafts(el, navigate, currentParams);
      case "tasks": return Practice.renderTasks(el);
      case "reports": return Admin.renderReports(el);
      case "settings": return Admin.renderSettings(el, (u) => { currentUser = u; renderShell(); });
      default: return Core.renderDashboard(el, navigate);
    }
  }

  function setupGlobalSearch() {
    const inp = document.getElementById("global-search-in");
    const drop = document.getElementById("global-search-drop");
    let timer = null;

    inp.oninput = () => {
      clearTimeout(timer);
      const q = inp.value.trim();
      if (!q) { drop.style.display = "none"; return; }
      timer = setTimeout(async () => {
        try {
          const res = await NyayAPI.get(`/api/search?q=${encodeURIComponent(q)}`);
          const sections = [
            { title: "Cases", items: res.cases.map((c) => `<div style="padding:5px;cursor:pointer;" data-gs-case="${c.id}"><strong>${esc(c.case_number)}</strong> — ${esc(c.case_title)}</div>`) },
            { title: "Clients", items: res.clients.map((cl) => `<div style="padding:5px;cursor:pointer;" data-gs-nav="clients">${esc(cl.full_name)} (${esc(cl.mobile)})</div>`) },
            { title: "Documents", items: res.documents.map((d) => `<div style="padding:5px;cursor:pointer;" data-gs-nav="documents">${esc(d.filename)} [${esc(d.category)}]</div>`) },
            { title: "Hearings", items: res.hearings.map((h) => `<div style="padding:5px;cursor:pointer;" data-gs-nav="calendar">${esc(h.hearing_date)} — ${esc(h.title)}</div>`) },
            { title: "Statutes & Judgments", items: [...res.statutes.map((s) => `<div style="padding:5px;cursor:pointer;" data-gs-nav="research">${esc(s.act_name)} ${esc(s.section)}</div>`), ...res.judgments.map((j) => `<div style="padding:5px;cursor:pointer;" data-gs-nav="research">${esc(j.case_name)} (${esc(j.citation)})</div>`)] },
          ].filter((s) => s.items.length);

          if (!sections.length) {
            drop.innerHTML = `<div style="padding:8px;color:#52627a;">No matches for "${esc(q)}"</div>`;
          } else {
            drop.innerHTML = sections.map((s) => `<div style="margin-bottom:8px;"><div style="font-size:11px;font-weight:700;color:#52627a;text-transform:uppercase;">${s.title}</div>${s.items.join("")}</div>`).join("");
          }
          drop.style.display = "block";
          drop.querySelectorAll("[data-gs-case]").forEach((x) => {
            x.onclick = () => { drop.style.display = "none"; navigate("case-detail", { caseId: x.dataset.gsCase }); };
          });
          drop.querySelectorAll("[data-gs-nav]").forEach((x) => {
            x.onclick = () => { drop.style.display = "none"; navigate(x.dataset.gsNav); };
          });
        } catch {}
      }, 220);
    };

    document.addEventListener("click", (e) => {
      if (!e.target.closest(".global-search-wrap")) drop.style.display = "none";
    });
  }

  async function setupNotifications() {
    async function refreshBadge() {
      try {
        const list = await NyayAPI.get("/api/notifications");
        const unread = list.filter((n) => !n.is_read).length;
        const dot = document.getElementById("notif-count");
        if (dot) {
          dot.textContent = unread;
          dot.style.display = unread > 0 ? "inline-block" : "none";
        }
        return list;
      } catch { return []; }
    }
    await refreshBadge();

    document.getElementById("notif-bell-btn").onclick = async () => {
      const list = await refreshBadge();
      openModal(
        "Notification Center",
        `<div style="display:flex;justify-content:flex-end;margin-bottom:10px;">
          <button class="btn btn-outline btn-sm" id="mark-all-read-btn">Mark All Read</button>
        </div>
        ${list.map((n) => `
          <div style="padding:10px;border-bottom:1px solid #edf1f7;background:${n.is_read ? "#fff" : "#fffdf5"};">
            <div style="display:flex;justify-content:space-between;">
              <strong>${esc(n.title)}</strong>
              <span class="badge ${n.is_read ? "badge-muted" : "badge-gold"}">${n.is_read ? "Read" : "New"}</span>
            </div>
            <div style="font-size:12.5px;color:#52627a;margin-top:3px;">${esc(n.message)}</div>
          </div>`).join("") || "<div style='color:#52627a;'>No notifications.</div>"}`
      );
      document.getElementById("mark-all-read-btn").onclick = async () => {
        await NyayAPI.post("/api/notifications/mark-all-read", {});
        closeModal();
        refreshBadge();
        toast("All notifications marked read.");
      };
    };
  }

  async function boot() {
    const token = NyayAPI.getToken();
    if (!token) {
      Core.renderAuth(root, (u) => {
        currentUser = u;
        currentRoute = "dashboard";
        renderShell();
      });
      return;
    }
    try {
      currentUser = await NyayAPI.get("/api/auth/me");
      if (currentUser.preferred_language && !localStorage.getItem("nyayai_lang")) {
        window.NyayI18n.setLang(currentUser.preferred_language);
      }
      renderShell();
    } catch {
      NyayAPI.clearSession();
      Core.renderAuth(root, (u) => {
        currentUser = u;
        currentRoute = "dashboard";
        renderShell();
      });
    }
  }

  window.addEventListener("nyayai:unauthorized", () => {
    toast("Session expired. Please log in again.", true);
    boot();
  });

  boot();
})();

```

## `frontend/js/components.js`
```javascript
/**
 * Reusable UI Components for NyayAI – Smart Legal Assistant
 */
window.NyayUI = (() => {
  function esc(str) {
    if (str === null || str === undefined) return "";
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function renderMarkdownLite(md) {
    if (!md) return "";
    let html = esc(md);
    html = html.replace(/^### (.+)$/gm, '<h4 style="margin-top:10px;color:#0b1528;">$1</h4>');
    html = html.replace(/^## (.+)$/gm, '<h3 style="margin-top:12px;color:#0b1528;">$1</h3>');
    html = html.replace(/^# (.+)$/gm, '<h2 style="margin-top:12px;color:#0b1528;">$1</h2>');
    html = html.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
    html = html.replace(/`([^`]+)`/g, '<code style="background:#edf1f7;padding:1px 5px;border-radius:4px;">$1</code>');
    html = html.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1 ↗</a>');
    html = html.replace(/^&gt; (.+)$/gm, '<blockquote style="border-left:3px solid #c9a227;padding-left:10px;margin:8px 0;color:#52627a;">$1</blockquote>');
    html = html.replace(/^- (.+)$/gm, '<div style="margin-left:12px;">• $1</div>');
    html = html.replace(/\n/g, "<br/>");
    return html;
  }

  function logoSVG(size = 38) {
    return `
      <svg width="${size}" height="${size}" viewBox="0 0 64 64" fill="none" xmlns="http://www.w3.org/2000/svg" aria-label="NyayAI Logo">
        <rect x="2" y="2" width="60" height="60" rx="14" fill="#0B1528" stroke="#C9A227" stroke-width="2.5"/>
        <path d="M32 13V49M21 49H43M17 22H47" stroke="#C9A227" stroke-width="2.6" stroke-linecap="round"/>
        <path d="M17 22L11 35H23L17 22Z" stroke="#DFB93E" stroke-width="2" fill="rgba(201,162,39,0.18)"/>
        <path d="M47 22L41 35H53L47 22Z" stroke="#DFB93E" stroke-width="2" fill="rgba(201,162,39,0.18)"/>
        <circle cx="32" cy="14" r="3.5" fill="#DFB93E"/>
        <circle cx="32" cy="32" r="3" fill="#FFFFFF" stroke="#C9A227" stroke-width="1.5"/>
      </svg>`;
  }

  function statusBadge(status) {
    const s = (status || "").toLowerCase();
    if (s.includes("disposed")) return `<span class="badge badge-success">${esc(status)}</span>`;
    if (s.includes("active") || s.includes("scheduled")) return `<span class="badge badge-info">${esc(status)}</span>`;
    if (s.includes("reserved")) return `<span class="badge badge-gold">${esc(status)}</span>`;
    return `<span class="badge badge-warning">${esc(status || "Pending")}</span>`;
  }

  function toast(msg, isError = false) {
    const root = document.getElementById("toast-root");
    const el = document.createElement("div");
    el.className = `toast ${isError ? "error" : ""}`;
    el.textContent = msg;
    root.appendChild(el);
    setTimeout(() => el.remove(), 4200);
  }

  function openModal(title, bodyHtml) {
    const root = document.getElementById("modal-root");
    root.innerHTML = `
      <div class="modal-backdrop" id="modal-backdrop">
        <div class="modal-box" role="dialog" aria-modal="true">
          <div class="modal-head">
            <h3 style="margin:0;">${esc(title)}</h3>
            <button class="btn btn-outline btn-sm" id="modal-close-btn">✕ Close</button>
          </div>
          <div class="modal-body">${bodyHtml}</div>
        </div>
      </div>`;
    document.getElementById("modal-close-btn").onclick = closeModal;
    document.getElementById("modal-backdrop").onclick = (e) => {
      if (e.target.id === "modal-backdrop") closeModal();
    };
  }

  function closeModal() {
    document.getElementById("modal-root").innerHTML = "";
  }

  function renderBarChart(items, color = "#0B1528", accent = "#C9A227") {
    if (!items || !items.length) {
      return `<div style="color:#52627a;padding:24px;text-align:center;">No data available yet.</div>`;
    }
    const maxVal = Math.max(...items.map((i) => i.value), 1);
    return `
      <div style="display:flex;flex-direction:column;gap:10px;">
        ${items
          .map((item, idx) => {
            const pct = Math.round((item.value / maxVal) * 100);
            const barColor = idx % 2 === 0 ? color : accent;
            return `
              <div>
                <div style="display:flex;justify-content:space-between;font-size:12px;margin-bottom:3px;">
                  <span style="font-weight:600;color:#0f172a;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:78%;">${esc(item.label)}</span>
                  <span style="font-weight:700;color:#0b1528;">${item.value}</span>
                </div>
                <div style="background:#edf1f7;border-radius:6px;height:10px;overflow:hidden;">
                  <div style="width:${pct}%;background:${barColor};height:100%;border-radius:6px;"></div>
                </div>
              </div>`;
          })
          .join("")}
      </div>`;
  }

  function renderDonutChart(items) {
    if (!items || !items.length) {
      return `<div style="color:#52627a;padding:24px;text-align:center;">No status records yet.</div>`;
    }
    const palette = ["#0B1528", "#C9A227", "#1D4ED8", "#0F766E", "#B45309", "#64748B"];
    const total = items.reduce((acc, i) => acc + i.value, 0) || 1;
    let offset = 0;
    const r = 42;
    const c = 2 * Math.PI * r;
    const circles = items
      .map((item, idx) => {
        const dash = (item.value / total) * c;
        const el = `<circle cx="60" cy="60" r="${r}" fill="transparent" stroke="${palette[idx % palette.length]}" stroke-width="18" stroke-dasharray="${dash} ${c - dash}" stroke-dashoffset="${-offset}" />`;
        offset += dash;
        return el;
      })
      .join("");
    return `
      <div style="display:flex;align-items:center;gap:18px;flex-wrap:wrap;">
        <svg width="120" height="120" viewBox="0 0 120 120" style="transform:rotate(-90deg);flex-shrink:0;">
          ${circles}
        </svg>
        <div style="flex:1;display:flex;flex-direction:column;gap:6px;">
          ${items
            .map(
              (item, idx) => `
              <div style="display:flex;align-items:center;justify-content:space-between;font-size:12.5px;">
                <span style="display:flex;align-items:center;gap:7px;">
                  <span style="width:10px;height:10px;border-radius:3px;background:${palette[idx % palette.length]};display:inline-block;"></span>
                  ${esc(item.label)}
                </span>
                <strong>${item.value}</strong>
              </div>`
            )
            .join("")}
        </div>
      </div>`;
  }

  function renderPreviewModal(doc) {
    const previewUrl = NyayAPI.authedUrl(`/api/documents/${doc.id}/preview`);
    const dlUrl = NyayAPI.authedUrl(`/api/documents/${doc.id}/download`);
    const mime = (doc.mime_type || "").toLowerCase();
    const fname = (doc.filename || "").toLowerCase();
    let viewer = "";
    if (mime.includes("pdf") || fname.endsWith(".pdf")) {
      viewer = `<iframe src="${previewUrl}" style="width:100%;height:420px;border:1px solid #dce3ee;border-radius:8px;"></iframe>`;
    } else if (mime.startsWith("image/") || /\.(png|jpe?g|webp)$/.test(fname)) {
      viewer = `<img src="${previewUrl}" alt="${esc(doc.filename)}" style="max-width:100%;max-height:420px;border-radius:8px;border:1px solid #dce3ee;" />`;
    } else {
      viewer = `<pre style="background:#f8fafc;padding:14px;border-radius:8px;border:1px solid #dce3ee;max-height:360px;overflow:auto;white-space:pre-wrap;font-size:12.5px;">${esc(doc.extracted_text || "No preview text available.")}</pre>`;
    }

    const ents = doc.extracted_entities || {};
    openModal(
      `Document Preview: ${doc.filename}`,
      `
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;flex-wrap:wrap;gap:8px;">
        <div>
          <span class="badge badge-navy">${esc(doc.category)}</span>
          <span style="font-size:12px;color:#52627a;margin-left:8px;">SHA-256: <code>${esc((doc.sha256_checksum || "").slice(0, 16))}...</code></span>
        </div>
        <a class="btn btn-gold btn-sm" href="${dlUrl}" target="_blank">⬇ Download Original</a>
      </div>
      ${viewer}
      ${doc.ai_summary ? `<div class="notice-box info" style="margin-top:12px;">${renderMarkdownLite(doc.ai_summary)}</div>` : ""}
      <div style="margin-top:12px;font-size:12px;color:#52627a;">
        <strong>OCR / Extracted Entities:</strong>
        Sections: ${esc((ents.sections || []).join(", ") || "None")} |
        Dates: ${esc((ents.dates || []).join(", ") || "None")} |
        CNRs: ${esc((ents.cnr_numbers || []).join(", ") || "None")}
      </div>`
    );
  }

  return {
    esc,
    renderMarkdownLite,
    logoSVG,
    statusBadge,
    toast,
    openModal,
    closeModal,
    renderBarChart,
    renderDonutChart,
    renderPreviewModal,
  };
})();

```

## `frontend/js/i18n.js`
```javascript
/**
 * NyayAI Multilingual i18n System (English, Hindi, Marathi, Tamil, Telugu, Bengali, Gujarati, Kannada)
 */
window.NyayI18n = (() => {
  const LANG_KEY = "nyayai_lang";

  const LANGUAGES = [
    { code: "en", label: "English", native: "English" },
    { code: "hi", label: "Hindi", native: "हिन्दी" },
    { code: "mr", label: "Marathi", native: "मराठी" },
    { code: "ta", label: "Tamil", native: "தமிழ்" },
    { code: "te", label: "Telugu", native: "తెలుగు" },
    { code: "bn", label: "Bengali", native: "বাংলা" },
    { code: "gu", label: "Gujarati", native: "ગુજરાતી" },
    { code: "kn", label: "Kannada", native: "ಕನ್ನಡ" },
  ];

  const DICT = {
    en: {
      brand_sub: "Smart Legal Assistant",
      nav_dashboard: "Dashboard",
      nav_cases: "My Cases",
      nav_add_case: "Add New Case",
      nav_clients: "Clients",
      nav_calendar: "Court Calendar",
      nav_ai: "AI Legal Assistant",
      nav_research: "Legal Research",
      nav_documents: "Document Management",
      nav_drafts: "Draft Documents",
      nav_tasks: "Tasks & Reminders",
      nav_reports: "Reports",
      nav_settings: "Settings",
      search_ph: "Global search: cases, CNR, clients, courts, documents, sections...",
      alerts: "Alerts",
      sign_out: "Sign Out",
      dash_title: "Chamber Overview",
      dash_sub: "Real-time summary of active matters, court hearings, tasks & alerts",
      kpi_active: "Active Cases",
      kpi_pending: "Pending Cases",
      kpi_clients: "Total Clients",
      kpi_today: "Today's Hearings",
      ask_ai_btn: "Ask AI Assistant",
      add_case_btn: "+ Add New Case",
      auth_hero_title: "Digital Chamber & AI Legal Research for Indian Advocates",
      auth_login_tab: "Advocate Login",
      auth_register_tab: "Register Chamber",
      auth_forgot_tab: "Forgot Password",
      auth_signin_btn: "Sign In to Private Workspace",
      response_lang: "Response / Draft Language",
    },
    hi: {
      brand_sub: "स्मार्ट विधिक सहायक",
      nav_dashboard: "डैशबोर्ड",
      nav_cases: "मेरे मामले",
      nav_add_case: "नया मामला जोड़ें",
      nav_clients: "मुवक्किल (क्लाइंट)",
      nav_calendar: "न्यायालय कैलेंडर",
      nav_ai: "AI विधिक सहायक",
      nav_research: "विधिक शोध (रिसर्च)",
      nav_documents: "दस्तावेज़ प्रबंधन",
      nav_drafts: "कानूनी मसौदा (ड्राफ्ट)",
      nav_tasks: "कार्य एवं अनुस्मारक",
      nav_reports: "रिपोर्ट्स",
      nav_settings: "सेटिंग्स",
      search_ph: "खोजें: मामला, CNR नंबर, मुवक्किल, न्यायालय, दस्तावेज़, धारा...",
      alerts: "सूचनाएँ",
      sign_out: "लॉग आउट",
      dash_title: "चैम्बर अवलोकन (डैशबोर्ड)",
      dash_sub: "सक्रिय मामलों, आज की सुनवाई, कार्यों और सूचनाओं का विवरण",
      kpi_active: "सक्रिय मामले",
      kpi_pending: "लंबित मामले",
      kpi_clients: "कुल मुवक्किल",
      kpi_today: "आज की सुनवाई",
      ask_ai_btn: "AI से पूछें",
      add_case_btn: "+ नया मामला जोड़ें",
      auth_hero_title: "भारतीय अधिवक्ताओं के लिए डिजिटल चैम्बर एवं AI विधिक सहायक",
      auth_login_tab: "अधिवक्ता लॉगिन",
      auth_register_tab: "नया पंजीकरण",
      auth_forgot_tab: "पासवर्ड रीसेट",
      auth_signin_btn: "निजी कार्यक्षेत्र में प्रवेश करें",
      response_lang: "उत्तर / ड्राफ्ट की भाषा",
    },
    mr: {
      brand_sub: "स्मार्ट कायदेविषयक सहाय्यक",
      nav_dashboard: "डॅशबोर्ड",
      nav_cases: "माझे खटले",
      nav_add_case: "नवीन खटला जोडा",
      nav_clients: "अशील (क्लायंट)",
      nav_calendar: "न्यायालय दिनदर्शिका",
      nav_ai: "AI कायदेविषयक सहाय्यक",
      nav_research: "कायदेशीर संशोधन",
      nav_documents: "दस्तऐवज व्यवस्थापन",
      nav_drafts: "कायदेशीर मसुदे",
      nav_tasks: "कामे व स्मरणपत्रे",
      nav_reports: "अहवाल",
      nav_settings: "सेटिंग्ज",
      search_ph: "शोधा: खटला, CNR क्रमांक, अशील, न्यायालय, दस्तऐवज, कलम...",
      alerts: "सूचना",
      sign_out: "लॉग आउट",
      dash_title: "चेंबर आढावा",
      dash_sub: "सक्रिय खटले, आजच्या सुनावण्या, कामे व सूचनांचा सारांश",
      kpi_active: "सक्रिय खटले",
      kpi_pending: "प्रलंबित खटले",
      kpi_clients: "एकूण अशील",
      kpi_today: "आजच्या सुनावण्या",
      ask_ai_btn: "AI सहाय्यक विचारा",
      add_case_btn: "+ नवीन खटला जोडा",
      auth_hero_title: "भारतीय वकिलांसाठी डिजिटल चेंबर व AI कायदेविषयक सहाय्यक",
      auth_login_tab: "वकील लॉगिन",
      auth_register_tab: "नोंदणी करा",
      auth_forgot_tab: "पासवर्ड विसरलात",
      auth_signin_btn: "खाजगी कार्यक्षेत्रात प्रवेश करा",
      response_lang: "उत्तर / मसुद्याची भाषा",
    },
    ta: {
      brand_sub: "ஸ்மார்ட் சட்ட உதவியாளர்",
      nav_dashboard: "முகப்பு",
      nav_cases: "என் வழக்குகள்",
      nav_add_case: "புதிய வழக்கு சேர்க்க",
      nav_clients: "கட்சிதாரர்கள்",
      nav_calendar: "நீதிமன்ற நாட்காட்டி",
      nav_ai: "AI சட்ட உதவியாளர்",
      nav_research: "சட்ட ஆராய்ச்சி",
      nav_documents: "ஆவண மேலாண்மை",
      nav_drafts: "சட்ட வரைவுகள்",
      nav_tasks: "பணிகள் & நினைவூட்டல்கள்",
      nav_reports: "அறிக்கைகள்",
      nav_settings: "அமைப்புகள்",
      search_ph: "தேடுக: வழக்கு, CNR எண், கட்சிதாரர், நீதிமன்றம், பிரிவு...",
      alerts: "அறிவிப்புகள்",
      sign_out: "வெளியேறு",
      dash_title: "சேம்பர் சுருக்கம்",
      dash_sub: "செயலில் உள்ள வழக்குகள், இன்றைய விசாரணைகள் & நினைவூட்டல்கள்",
      kpi_active: "செயலில் வழக்குகள்",
      kpi_pending: "நிலுவை வழக்குகள்",
      kpi_clients: "மொத்த கட்சிதாரர்கள்",
      kpi_today: "இன்றைய விசாரணைகள்",
      ask_ai_btn: "AI உதவியாளர்",
      add_case_btn: "+ புதிய வழக்கு",
      auth_hero_title: "இந்திய வழக்கறிஞர்களுக்கான டிஜிட்டல் சட்ட அலுவலகம்",
      auth_login_tab: "உள்நுழைக",
      auth_register_tab: "பதிவு செய்க",
      auth_forgot_tab: "கடவுச்சொல் மறந்ததா",
      auth_signin_btn: "தனிப்பட்ட பணியிடத்தில் உள்நுழையவும்",
      response_lang: "பதில் / வரைவு மொழி",
    },
    te: {
      brand_sub: "స్మార్ట్ లీగల్ అసిస్టెంట్",
      nav_dashboard: "డ్యాష్‌బోర్డ్",
      nav_cases: "నా కేసులు",
      nav_add_case: "కొత్త కేసు చేర్చండి",
      nav_clients: "క్లయింట్లు",
      nav_calendar: "కోర్టు క్యాలెండర్",
      nav_ai: "AI న్యాయ సహాయకుడు",
      nav_research: "న్యాయ పరిశోధన",
      nav_documents: "పత్రాల నిర్వహణ",
      nav_drafts: "లీగల్ డ్రాఫ్ట్స్",
      nav_tasks: "పనులు & రిమైండర్లు",
      nav_reports: "నివేదికలు",
      nav_settings: "సెట్టింగులు",
      search_ph: "వెతకండి: కేసు, CNR నంబర్, క్లయింట్, కోర్టు, సెక్షన్...",
      alerts: "అలర్ట్స్",
      sign_out: "లాగ్ అవుట్",
      dash_title: "ఛాంబర్ అవలోకనం",
      dash_sub: "యాక్టివ్ కేసులు, నేటి విచారణలు మరియు రిమైండర్ల సారాంశం",
      kpi_active: "యాక్టివ్ కేసులు",
      kpi_pending: "పెండింగ్ కేసులు",
      kpi_clients: "మొత్తం క్లయింట్లు",
      kpi_today: "నేటి విచారణలు",
      ask_ai_btn: "AI ను అడగండి",
      add_case_btn: "+ కొత్త కేసు",
      auth_hero_title: "భారతీయ న్యాయవాదుల కోసం డిజిటల్ ఛాంబర్ & AI సహాయకుడు",
      auth_login_tab: "లాగిన్",
      auth_register_tab: "నమోదు",
      auth_forgot_tab: "పాస్‌వర్డ్ మర్చిపోయారా",
      auth_signin_btn: "ప్రైవేట్ వర్క్‌స్పేస్‌లోకి ప్రవేశించండి",
      response_lang: "సమాధానం / డ్రాఫ్ట్ భాష",
    },
    bn: {
      brand_sub: "স্মার্ট আইনি সহায়ক",
      nav_dashboard: "ড্যাশবোর্ড",
      nav_cases: "আমার মামলা",
      nav_add_case: "নতুন মামলা যোগ করুন",
      nav_clients: "মক্কেল (ক্লায়েন্ট)",
      nav_calendar: "আদালত ক্যালেন্ডার",
      nav_ai: "AI আইনি সহায়ক",
      nav_research: "আইনি গবেষণা",
      nav_documents: "নথি ব্যবস্থাপনা",
      nav_drafts: "আইনি খসড়া (ড্রাফট)",
      nav_tasks: "কাজ ও রিমাইন্ডার",
      nav_reports: "রিপোর্ট",
      nav_settings: "সেটিংস",
      search_ph: "খুঁজুন: মামলা, CNR নম্বর, মক্কেল, আদালত, ধারা...",
      alerts: "সতর্কতা",
      sign_out: "সাইন আউট",
      dash_title: "চেম্বার সারসংক্ষেপ",
      dash_sub: "সক্রিয় মামলা, আজকের শুনানি ও কাজের বিবরণ",
      kpi_active: "সক্রিয় মামলা",
      kpi_pending: "বিচারাধীন মামলা",
      kpi_clients: "মোট মক্কেল",
      kpi_today: "আজকের শুনানি",
      ask_ai_btn: "AI-কে জিজ্ঞাসা করুন",
      add_case_btn: "+ নতুন মামলা",
      auth_hero_title: "ভারতীয় আইনজীবীদের জন্য ডিজিটাল চেম্বার ও AI সহায়ক",
      auth_login_tab: "লগইন",
      auth_register_tab: "নিবন্ধন",
      auth_forgot_tab: "পাসওয়ার্ড রিসেট",
      auth_signin_btn: "ব্যক্তিগত ওয়ার্কস্পেসে প্রবেশ করুন",
      response_lang: "উত্তর / খসড়ার ভাষা",
    },
    gu: {
      brand_sub: "સ્માર્ટ કાનૂની સહાયક",
      nav_dashboard: "ડેશબોર્ડ",
      nav_cases: "મારા કેસો",
      nav_add_case: "નવો કેસ ઉમેરો",
      nav_clients: "અસીલો (ક્લાયન્ટ્સ)",
      nav_calendar: "કોર્ટ કેલેન્ડર",
      nav_ai: "AI કાનૂની સહાયક",
      nav_research: "કાયદાકીય સંશોધન",
      nav_documents: "દસ્તાવેજ વ્યવસ્થાપન",
      nav_drafts: "કાનૂની ડ્રાફ્ટ્સ",
      nav_tasks: "કાર્યો અને રિમાઇન્ડર્સ",
      nav_reports: "રિપોર્ટ્સ",
      nav_settings: "સેટિંગ્સ",
      search_ph: "શોધો: કેસ, CNR નંબર, અસીલ, કોર્ટ, કલમ...",
      alerts: "સૂચનાઓ",
      sign_out: "સાઇન આઉટ",
      dash_title: "ચેમ્બર સારાંશ",
      dash_sub: "સક્રિય કેસો, આજની સુનાવણી અને કાર્યોની વિગત",
      kpi_active: "સક્રિય કેસો",
      kpi_pending: "પેન્ડિંગ કેસો",
      kpi_clients: "કુલ અસીલો",
      kpi_today: "આજની સુનાવણી",
      ask_ai_btn: "AI ને પૂછો",
      add_case_btn: "+ નવો કેસ",
      auth_hero_title: "ભારતીય વકીલો માટે ડિજિટલ ચેમ્બર અને AI સહાયક",
      auth_login_tab: "લોગિન",
      auth_register_tab: "નોંધણી કરો",
      auth_forgot_tab: "પાસવર્ડ ભૂલી ગયા",
      auth_signin_btn: "ખાનગી વર્કસ્પેસમાં પ્રવેશ કરો",
      response_lang: "જવાબ / ડ્રાફ્ટની ભાષા",
    },
    kn: {
      brand_sub: "ಸ್ಮಾರ್ಟ್ ಕಾನೂನು ಸಹಾಯಕ",
      nav_dashboard: "ಡ್ಯಾಶ್‌ಬೋರ್ಡ್",
      nav_cases: "ನನ್ನ ಪ್ರಕರಣಗಳು",
      nav_add_case: "ಹೊಸ ಪ್ರಕರಣ ಸೇರಿಸಿ",
      nav_clients: "ಕಕ್ಷಿದಾರರು",
      nav_calendar: "ನ್ಯಾಯಾಲಯ ಕ್ಯಾಲೆಂಡರ್",
      nav_ai: "AI ಕಾನೂನು ಸಹಾಯಕ",
      nav_research: "ಕಾನೂನು ಸಂಶೋಧನೆ",
      nav_documents: "ದಾಖಲೆ ನಿರ್ವಹಣೆ",
      nav_drafts: "ಕಾನೂನು ಕರಡುಗಳು",
      nav_tasks: "ಕಾರ್ಯಗಳು ಮತ್ತು ಜ್ಞಾಪನೆಗಳು",
      nav_reports: "ವರದಿಗಳು",
      nav_settings: "ಸೆಟ್ಟಿಂಗ್‌ಗಳು",
      search_ph: "ಹುಡುಕಿ: ಪ್ರಕರಣ, CNR ಸಂಖ್ಯೆ, ಕಕ್ಷಿದಾರ, ನ್ಯಾಯಾಲಯ...",
      alerts: "ಸೂಚನೆಗಳು",
      sign_out: "ಸೈನ್ ಔಟ್",
      dash_title: "ಚೇಂಬರ್ ಅವಲೋಕನ",
      dash_sub: "ಸಕ್ರಿಯ ಪ್ರಕರಣಗಳು, ಇಂದಿನ ವಿಚಾರಣೆಗಳು ಮತ್ತು ಕಾರ್ಯಗಳ ವಿವರ",
      kpi_active: "ಸಕ್ರಿಯ ಪ್ರಕರಣಗಳು",
      kpi_pending: "ಬಾಕಿ ಪ್ರಕರಣಗಳು",
      kpi_clients: "ಒಟ್ಟು ಕಕ್ಷಿದಾರರು",
      kpi_today: "ಇಂದಿನ ವಿಚಾರಣೆಗಳು",
      ask_ai_btn: "AI ಕೇಳಿ",
      add_case_btn: "+ ಹೊಸ ಪ್ರಕರಣ",
      auth_hero_title: "ಭಾರತೀಯ ವಕೀಲರಿಗಾಗಿ ಡಿಜಿಟಲ್ ಚೇಂಬರ್ ಮತ್ತು AI ಸಹಾಯಕ",
      auth_login_tab: "ಲಾಗಿನ್",
      auth_register_tab: "ನೋಂದಣಿ",
      auth_forgot_tab: "ಪಾಸ್‌ವರ್ಡ್ ಮರೆತಿದ್ದೀರಾ",
      auth_signin_btn: "ಖಾಸಗಿ ಕಾರ್ಯಕ್ಷೇತ್ರಕ್ಕೆ ಪ್ರವೇಶಿಸಿ",
      response_lang: "ಉತ್ತರ / ಕರಡು ಭಾಷೆ",
    },
  };

  function getLang() {
    const saved = localStorage.getItem(LANG_KEY);
    return DICT[saved] ? saved : "en";
  }

  function setLang(code) {
    const norm = DICT[code] ? code : "en";
    localStorage.setItem(LANG_KEY, norm);
    document.documentElement.lang = norm;
    return norm;
  }

  function t(key) {
    const lang = getLang();
    return (DICT[lang] && DICT[lang][key]) || DICT.en[key] || key;
  }

  function renderLangOptions(selectedCode) {
    const cur = selectedCode || getLang();
    return LANGUAGES.map(
      (l) => `<option value="${l.code}" ${l.code === cur ? "selected" : ""}>${l.native} (${l.label})</option>`
    ).join("");
  }

  return { LANGUAGES, getLang, setLang, t, renderLangOptions };
})();

```

## `frontend/js/views_admin.js`
```javascript
/**
 * Administration Views: Reports & Audit Logs, Settings (Profile, Firm, Verification, Team, DPDP)
 */
window.NyayViewsAdmin = (() => {
  const { esc, toast, renderBarChart } = window.NyayUI;

  // ==================== REPORTS ====================
  async function renderReports(el) {
    el.innerHTML = `<div class="card">Loading practice reports...</div>`;
    const report = await NyayAPI.get("/api/reports/practice");
    let auditLogs = [];
    let auditError = null;
    try {
      auditLogs = await NyayAPI.get("/api/reports/audit-logs");
    } catch (err) {
      auditError = err.message;
    }

    const s = report.summary;
    const integ = report.integrations_status;

    el.innerHTML = `
      <div class="grid grid-4" style="margin-bottom:16px;">
        <div class="kpi-card"><div class="kpi-label">Total Matters</div><div class="kpi-value">${s.total_cases}</div><div class="kpi-sub">Disposed: ${s.disposed_cases}</div></div>
        <div class="kpi-card gold"><div class="kpi-label">Fee Agreed</div><div class="kpi-value">₹${s.total_fee_agreed.toLocaleString("en-IN")}</div><div class="kpi-sub">Collected: ₹${s.total_fee_paid.toLocaleString("en-IN")}</div></div>
        <div class="kpi-card danger"><div class="kpi-label">Outstanding Fees</div><div class="kpi-value">₹${s.total_fee_outstanding.toLocaleString("en-IN")}</div><div class="kpi-sub">Across ${s.total_clients} clients</div></div>
        <div class="kpi-card success"><div class="kpi-label">Docs &amp; Drafts</div><div class="kpi-value">${s.total_documents} / ${s.total_drafts}</div><div class="kpi-sub">Approved drafts: ${s.approved_drafts}</div></div>
      </div>

      <div class="grid grid-2" style="margin-bottom:16px;">
        <div class="card"><div class="card-header"><h3 style="margin:0;">Cases by Category</h3></div>${renderBarChart(report.cases_by_category)}</div>
        <div class="card">
          <div class="card-header"><h3 style="margin:0;">External Integrations &amp; Safeguards</h3></div>
          <div style="display:grid;gap:8px;font-size:13px;">
            <div><strong>Database Engine:</strong> ${esc(integ.database_backend)}</div>
            <div><strong>AI Provider:</strong> ${integ.openai_configured ? "OpenAI API Connected" : integ.gemini_configured ? "Gemini API Connected" : "Local Verified Indian Legal RAG (Fallback Active)"}</div>
            <div><strong>eCourts Authorized API:</strong> ${integ.ecourts_api_configured ? "Configured" : "Not Configured (Manual / Sample Demo Mode)"}</div>
            <div><strong>India Kanoon API:</strong> ${integ.india_kanoon_configured ? "Configured" : "Not Configured (Local Verified Corpus Active)"}</div>
            <div><strong>External AI Training:</strong> <span class="badge ${integ.external_ai_training_allowed ? "badge-warning" : "badge-success"}">${integ.external_ai_training_allowed ? "Opted In" : "Disabled (DPDP Safeguard)"}</span></div>
          </div>
        </div>
      </div>

      <div class="card">
        <div class="card-header"><h3 style="margin:0;">Security Audit Log (Workspace Activity)</h3></div>
        ${
          auditError
            ? `<div class="notice-box">${esc(auditError)}</div>`
            : `<div class="table-wrap"><table>
                <thead><tr><th>Timestamp</th><th>User</th><th>Action</th><th>Resource</th><th>Details</th></tr></thead>
                <tbody>
                  ${auditLogs.map((l) => `<tr><td style="font-size:12px;">${esc(l.created_at)}</td><td>${esc(l.user_email || "—")}</td><td><span class="badge badge-navy">${esc(l.action)}</span></td><td>${esc(l.resource_type)}</td><td style="font-size:12px;">${esc(l.details || "")}</td></tr>`).join("")}
                </tbody>
              </table></div>`
        }
      </div>`;
  }

  // ==================== SETTINGS ====================
  async function renderSettings(el, onUserRefresh) {
    const [me, team] = await Promise.all([NyayAPI.get("/api/auth/me"), NyayAPI.get("/api/auth/team")]);
    const ws = me.workspace;

    el.innerHTML = `
      <div class="grid grid-2" style="margin-bottom:16px;">
        <div class="card">
          <div class="card-header"><h3 style="margin:0;">Advocate &amp; Chamber Profile</h3></div>
          <form id="profile-form" class="form-grid">
            <div class="form-group"><label>Advocate Name</label><input class="input" name="full_name" value="${esc(me.full_name)}" /></div>
            <div class="form-group"><label>Mobile</label><input class="input" name="mobile" value="${esc(me.mobile)}" /></div>
            <div class="form-group"><label>Bar Council Enrolment No.</label><input class="input" name="bar_enrolment_no" value="${esc(me.bar_enrolment_no || "")}" /></div>
            <div class="form-group"><label>Specialization</label><input class="input" name="specialization" value="${esc(me.specialization || "")}" /></div>
            <div class="form-group full"><label>Courts Practiced</label><input class="input" name="courts_practiced" value="${esc(me.courts_practiced || "")}" /></div>
            <div class="form-group"><label>Chamber / Law Firm Name</label><input class="input" name="workspace_name" value="${esc(ws.name)}" /></div>
            <div class="form-group"><label>Profile Type</label>
              <select name="workspace_type"><option value="individual" ${ws.workspace_type === "individual" ? "selected" : ""}>Individual Advocate</option><option value="law_firm" ${ws.workspace_type === "law_firm" ? "selected" : ""}>Law Firm</option></select>
            </div>
            <div class="form-group"><label>Firm Registration No.</label><input class="input" name="firm_reg_number" value="${esc(ws.firm_reg_number || "")}" /></div>
            <div class="form-group"><label>Primary Court</label><input class="input" name="primary_court" value="${esc(ws.primary_court || "")}" /></div>
            <div class="form-group"><label>Preferred Language (UI, AI &amp; OCR)</label>
              <select name="preferred_language">${window.NyayI18n.renderLangOptions(me.preferred_language || window.NyayI18n.getLang())}</select>
            </div>
            <div class="form-group"><label>Chamber Address</label><input class="input" name="address" value="${esc(ws.address || "")}" /></div>
            <div class="form-group full"><button class="btn btn-primary" type="submit">Save Profile &amp; Chamber Settings</button></div>
          </form>
        </div>

        <div class="card">
          <div class="card-header"><h3 style="margin:0;">Verification, Security &amp; DPDP Act 2023</h3></div>
          <div style="display:grid;gap:12px;">
            <div style="padding:10px;border:1px solid #dce3ee;border-radius:8px;">
              <strong>Email Verification:</strong> ${me.email_verified ? '<span class="badge badge-success">Verified</span>' : '<span class="badge badge-warning">Unverified</span>'}
              <div style="display:flex;gap:6px;margin-top:8px;">
                <button class="btn btn-outline btn-sm" id="send-email-otp">Send Email OTP</button>
                <input class="input" id="email-otp-in" placeholder="Enter OTP" style="width:120px;" />
                <button class="btn btn-primary btn-sm" id="verify-email-otp">Verify</button>
              </div>
            </div>
            <div style="padding:10px;border:1px solid #dce3ee;border-radius:8px;">
              <strong>Mobile Verification:</strong> ${me.mobile_verified ? '<span class="badge badge-success">Verified</span>' : '<span class="badge badge-warning">Unverified</span>'}
              <div style="display:flex;gap:6px;margin-top:8px;">
                <button class="btn btn-outline btn-sm" id="send-mob-otp">Send Mobile OTP</button>
                <input class="input" id="mob-otp-in" placeholder="Enter OTP" style="width:120px;" />
                <button class="btn btn-primary btn-sm" id="verify-mob-otp">Verify</button>
              </div>
            </div>
            <div class="notice-box info">
              <strong>Digital Personal Data Protection Act, 2023 Safeguards:</strong><br/>
              • Strict workspace isolation (`${esc(ws.id)}`)<br/>
              • Sensitive client IDs encrypted with Fernet AES<br/>
              • Uploaded case documents are NEVER used for external AI training<br/>
              • Automatic session expiry enabled
              <div style="margin-top:8px;">
                <a class="btn btn-gold btn-sm" href="${NyayAPI.authedUrl("/api/auth/dpdp-export")}">⬇ Download Workspace Data Backup (JSON)</a>
              </div>
            </div>
          </div>
        </div>
      </div>

      <div class="card">
        <div class="card-header"><h3 style="margin:0;">Chamber Team &amp; Role-Based Access Control (RBAC)</h3></div>
        <div class="grid grid-2">
          <div>
            <table>
              <thead><tr><th>Name</th><th>Email</th><th>Role</th></tr></thead>
              <tbody>
                ${team.map((m) => `<tr><td>${esc(m.full_name)}</td><td>${esc(m.email)}</td><td><span class="badge badge-navy">${esc(m.role)}</span></td></tr>`).join("")}
              </tbody>
            </table>
          </div>
          <form id="add-team-form" class="form-grid">
            <div class="form-group"><label>Team Member Name</label><input class="input" name="full_name" required /></div>
            <div class="form-group"><label>Role</label><select name="role"><option value="associate">Associate</option><option value="clerk">Clerk</option><option value="advocate">Advocate</option><option value="admin">Administrator</option></select></div>
            <div class="form-group"><label>Email</label><input class="input" type="email" name="email" required /></div>
            <div class="form-group"><label>Mobile</label><input class="input" name="mobile" required /></div>
            <div class="form-group full"><label>Temporary Password</label><input class="input" type="password" name="password" minlength="8" required /></div>
            <div class="form-group full"><button class="btn btn-primary btn-sm" type="submit">+ Add Chamber Member</button></div>
          </form>
        </div>
      </div>`;

    document.getElementById("profile-form").onsubmit = async (e) => {
      e.preventDefault();
      const updated = await NyayAPI.put("/api/auth/me", Object.fromEntries(new FormData(e.target).entries()));
      if (updated.preferred_language) window.NyayI18n.setLang(updated.preferred_language);
      NyayAPI.setSession(NyayAPI.getToken(), updated);
      toast("Profile & workspace settings saved.");
      onUserRefresh(updated);
    };

    document.getElementById("send-email-otp").onclick = async () => {
      const r = await NyayAPI.post("/api/auth/send-otp?purpose=email_verify", {});
      toast(r.dev_otp_preview ? `Email OTP (Dev): ${r.dev_otp_preview}` : r.message);
    };
    document.getElementById("send-mob-otp").onclick = async () => {
      const r = await NyayAPI.post("/api/auth/send-otp?purpose=mobile_verify", {});
      toast(r.dev_otp_preview ? `Mobile OTP (Dev): ${r.dev_otp_preview}` : r.message);
    };
    document.getElementById("verify-email-otp").onclick = async () => {
      try {
        await NyayAPI.post("/api/auth/verify-otp", { purpose: "email_verify", otp_code: document.getElementById("email-otp-in").value });
        toast("Email verified.");
        renderSettings(el, onUserRefresh);
      } catch (err) { toast(err.message, true); }
    };
    document.getElementById("verify-mob-otp").onclick = async () => {
      try {
        await NyayAPI.post("/api/auth/verify-otp", { purpose: "mobile_verify", otp_code: document.getElementById("mob-otp-in").value });
        toast("Mobile verified.");
        renderSettings(el, onUserRefresh);
      } catch (err) { toast(err.message, true); }
    };
    document.getElementById("add-team-form").onsubmit = async (e) => {
      e.preventDefault();
      try {
        await NyayAPI.post("/api/auth/team", Object.fromEntries(new FormData(e.target).entries()));
        toast("Team member added.");
        renderSettings(el, onUserRefresh);
      } catch (err) { toast(err.message, true); }
    };
  }

  return { renderReports, renderSettings };
})();

```

## `frontend/js/views_ai_legal.js`
```javascript
/**
 * AI & Legal Research Views: AI Legal Assistant, Indian Legal Research Engine, Draft Documents
 */
window.NyayViewsAI = (() => {
  const { esc, renderMarkdownLite, toast } = window.NyayUI;

  // ==================== AI LEGAL ASSISTANT ====================
  async function renderAIAssistant(el, _navigate, params = {}) {
    const cases = await NyayAPI.get("/api/cases");
    let selectedCaseId = params.caseId || (cases[0]?.id || "");

    const quickPrompts = [
      "What should be my next legal step in this case?",
      "Analyze this case and identify the strengths and weaknesses.",
      "What legal provisions apply to this matter?",
      "Find relevant Supreme Court judgments.",
      "Prepare a list of questions for cross-examination.",
      "Prepare arguments for the next hearing.",
    ];

    async function loadHistory() {
      const hist = await NyayAPI.get(`/api/ai/history${selectedCaseId ? `?case_id=${selectedCaseId}` : ""}`);
      const feed = document.getElementById("ai-chat-feed");
      if (!hist.length) {
        feed.innerHTML = `<div class="notice-box info">Select a case above and ask any legal research, procedural, evidentiary, or strategy question in natural language. All outputs distinguish <strong>Verified Law</strong>, <strong>Legal Interpretation</strong>, and <strong>Suggested Strategy</strong>.</div>`;
        return;
      }
      feed.innerHTML = hist
        .map((m) => {
          if (m.role === "user") {
            return `<div class="ai-chat-bubble user"><strong>You:</strong> ${esc(m.message_text)}</div>`;
          }
          const st = m.structured || {};
          const recs = st.structured_recommendations || [];
          return `
            <div class="ai-chat-bubble assistant">
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;flex-wrap:wrap;gap:6px;">
                <span class="badge badge-navy">NyayAI Legal Research</span>
                <span class="badge badge-gold">${esc(st.provider_mode || "Local Verified Legal RAG")}</span>
              </div>
              <div>${renderMarkdownLite(m.message_text)}</div>
              ${
                recs.length
                  ? `<div style="margin-top:12px;border-top:1px solid #edf1f7;padding-top:10px;">
                      <strong style="font-size:12px;color:#0b1528;">STRUCTURED STATUTORY &amp; PRECEDENT MATRIX</strong>
                      ${recs
                        .map(
                          (r) => `
                        <div style="background:#f8fafc;border:1px solid #dce3ee;border-radius:8px;padding:10px;margin-top:8px;font-size:12.5px;">
                          <div><span class="badge badge-info">${esc(r.classification)}</span> <strong>${esc(r.relevant_provision)}</strong> — ${esc(r.applicable_statute)}</div>
                          <div style="margin-top:4px;"><strong>Case Law:</strong> ${esc(r.relevant_case_law)} (${esc(r.citation)}) <a href="${esc(r.source_link)}" target="_blank">Source ↗</a></div>
                          <div><strong>Why it applies:</strong> ${esc(r.why_it_applies)}</div>
                          <div><strong>Possible Counterarguments:</strong> ${esc(r.possible_counterarguments)}</div>
                          <div><strong>Practical Next Steps:</strong> ${esc(r.practical_next_steps)}</div>
                        </div>`
                        )
                        .join("")}
                    </div>`
                  : ""
              }
              ${st.limitations ? `<div class="notice-box" style="margin-top:8px;">${esc(st.limitations)}</div>` : ""}
            </div>`;
        })
        .join("");
      feed.scrollTop = feed.scrollHeight;
    }

    el.innerHTML = `
      <div class="card" style="margin-bottom:16px;">
        <div class="card-header">
          <div>
            <h2 style="margin:0;">AI Legal Assistant (India)</h2>
            <div style="font-size:12px;color:#52627a;">Workspace-isolated RAG grounded in your case facts, uploaded documents, BNS/BNSS/BSA &amp; Supreme Court precedents</div>
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;">
            <select id="ai-lang-select" style="width:auto;" title="Response Language">
              ${window.NyayI18n.renderLangOptions()}
            </select>
            <select id="ai-case-select" style="max-width:300px;">
              <option value="">-- General Indian Legal Research --</option>
              ${cases.map((c) => `<option value="${c.id}" ${c.id === selectedCaseId ? "selected" : ""}>${esc(c.case_number)} — ${esc(c.case_title)}</option>`).join("")}
            </select>
          </div>
        </div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:12px;">
          ${quickPrompts.map((p) => `<button class="btn btn-outline btn-sm" data-qp="${esc(p)}">${esc(p)}</button>`).join("")}
        </div>
        <div id="ai-chat-feed" style="max-height:500px;overflow-y:auto;padding-right:4px;"></div>
        <form id="ai-ask-form" style="display:flex;gap:10px;margin-top:14px;">
          <input class="input" id="ai-question-in" placeholder="Ask about strategy, applicable BNS/IPC/CPC sections, defenses, cross-examination..." required />
          <button class="btn btn-gold" type="submit" id="ai-send-btn">Analyze ⚖</button>
        </form>
      </div>`;

    document.getElementById("ai-case-select").onchange = (e) => {
      selectedCaseId = e.target.value;
      loadHistory();
    };
    el.querySelectorAll("[data-qp]").forEach((b) => {
      b.onclick = () => {
        document.getElementById("ai-question-in").value = b.dataset.qp;
      };
    });
    document.getElementById("ai-ask-form").onsubmit = async (e) => {
      e.preventDefault();
      const input = document.getElementById("ai-question-in");
      const q = input.value.trim();
      if (!q) return;
      const btn = document.getElementById("ai-send-btn");
      btn.disabled = true;
      btn.textContent = "Analyzing...";
      try {
        await NyayAPI.post("/api/ai/ask", {
          case_id: selectedCaseId || null,
          question: q,
          language: document.getElementById("ai-lang-select").value,
        });
        input.value = "";
        await loadHistory();
      } catch (err) {
        toast(err.message, true);
      } finally {
        btn.disabled = false;
        btn.textContent = "Analyze ⚖";
      }
    };
    await loadHistory();
  }

  // ==================== INDIAN LEGAL RESEARCH ENGINE ====================
  async function renderLegalResearch(el) {
    el.innerHTML = `
      <div class="card" style="margin-bottom:16px;">
        <div class="card-header">
          <div>
            <h2 style="margin:0;">Indian Legal Research Engine</h2>
            <div style="font-size:12px;color:#52627a;">Constitution, BNS, BNSS, BSA, IPC, CrPC, CPC, Evidence Act, Contract, Specific Relief, TPA, NI Act, Arbitration &amp; Family Laws</div>
          </div>
        </div>
        <form id="res-form" class="form-grid">
          <div class="form-group"><label>Legal Keywords / Case Name</label><input class="input" name="q" placeholder="e.g. anticipatory bail, 138 cheque, electronic evidence, injunction" /></div>
          <div class="form-group"><label>Act Name</label><input class="input" name="act_name" placeholder="e.g. BNS, BNSS, BSA, CPC, Negotiable Instruments" /></div>
          <div class="form-group"><label>Section / Article</label><input class="input" name="section" placeholder="e.g. 482, 63, 138, Article 21" /></div>
          <div class="form-group"><label>Court / Judge / Citation / Year</label><input class="input" name="citation" placeholder="e.g. (2020) 5 SCC 1 or Supreme Court" /></div>
          <div class="form-group full"><button class="btn btn-primary" type="submit">🔎 Search Verified Statutes &amp; Judgments</button></div>
        </form>
      </div>
      <div id="res-results">Loading verified corpus...</div>`;

    async function runSearch(params = {}) {
      const qs = new URLSearchParams(params).toString();
      const data = await NyayAPI.get(`/api/research/search?${qs}`);
      const out = document.getElementById("res-results");
      out.innerHTML = `
        <div class="notice-box info" style="margin-bottom:14px;">
          <strong>Repository Status:</strong> ${esc(data.india_kanoon_status)}<br/>
          ${esc(data.disclaimer)}
        </div>
        <div class="grid grid-2" style="margin-bottom:16px;">
          <div class="card">
            <div class="card-header"><h3 style="margin:0;">Statutory Provisions (${data.statutes.length})</h3></div>
            ${data.statutes
              .map(
                (s) => `
              <div style="padding:10px 0;border-bottom:1px solid #edf1f7;">
                <div style="display:flex;justify-content:space-between;gap:6px;flex-wrap:wrap;">
                  <strong>${esc(s.act_name)} — ${esc(s.section)}</strong>
                  <span class="badge ${s.law_status.includes("Current") ? "badge-success" : "badge-warning"}">${esc(s.law_status)}</span>
                </div>
                <div style="font-weight:600;margin-top:3px;">${esc(s.title)}</div>
                <div style="font-size:12.5px;color:#52627a;">${esc(s.summary)}</div>
                ${s.replaces ? `<div style="font-size:12px;color:#0f766e;">Replaces: ${esc(s.replaces)}</div>` : ""}
                ${s.replaced_by ? `<div style="font-size:12px;color:#b45309;">Replaced by: ${esc(s.replaced_by)}</div>` : ""}
              </div>`
              )
              .join("") || "No matching statutes."}
          </div>
          <div class="card">
            <div class="card-header"><h3 style="margin:0;">Verified Judgments &amp; Precedents (${data.judgments.length})</h3></div>
            ${data.judgments
              .map(
                (j) => `
              <div style="padding:10px 0;border-bottom:1px solid #edf1f7;">
                <strong>${esc(j.case_name)}</strong> <span class="badge badge-gold">${esc(j.citation)}</span>
                <div style="font-size:12px;color:#52627a;">${esc(j.court)} (${j.year}) • ${esc(j.judges)}</div>
                <div style="font-size:12.5px;margin-top:4px;">${esc(j.legal_principle)}</div>
                <a href="${esc(j.source_url)}" target="_blank" rel="noopener" style="font-size:12px;">Read on India Kanoon ↗</a>
              </div>`
              )
              .join("") || "No matching judgments."}
          </div>
        </div>
        <div class="card">
          <div class="card-header"><h3 style="margin:0;">New Criminal Laws Transition Table (IPC / CrPC / IEA → BNS / BNSS / BSA 2023)</h3></div>
          <table>
            <thead><tr><th>Repealed / Transitional (Pre-1 July 2024)</th><th>Current Law (From 1 July 2024)</th><th>Key Legislative Note</th></tr></thead>
            <tbody>
              ${data.transition_crosswalk
                .map((row) => `<tr><td>${esc(row.old_law)}</td><td><strong>${esc(row.new_law)}</strong></td><td>${esc(row.notes)}</td></tr>`)
                .join("")}
            </tbody>
          </table>
        </div>`;
    }

    document.getElementById("res-form").onsubmit = (e) => {
      e.preventDefault();
      runSearch(Object.fromEntries(new FormData(e.target).entries()));
    };
    await runSearch({});
  }

  // ==================== AI LEGAL DOCUMENT GENERATOR ====================
  async function renderDrafts(el, _navigate, params = {}) {
    const [templates, cases] = await Promise.all([NyayAPI.get("/api/drafts/templates"), NyayAPI.get("/api/cases")]);
    let selectedDraft = null;

    async function loadList() {
      const drafts = await NyayAPI.get("/api/drafts");
      if (!selectedDraft && drafts.length) selectedDraft = drafts[0];

      el.innerHTML = `
        <div class="card" style="margin-bottom:16px;">
          <div class="card-header">
            <div>
              <h2 style="margin:0;">AI Legal Document Generator</h2>
              <div style="font-size:12px;color:#52627a;">Draft notices, bail applications, suits, written statements, affidavits, Vakalatnamas &amp; export in DOCX / PDF</div>
            </div>
          </div>
          <form id="draft-gen-form" class="form-grid">
            <div class="form-group"><label>Document Template *</label>
              <select name="template_type">${templates.map((t) => `<option value="${t.key}">${esc(t.label)}</option>`).join("")}</select>
            </div>
            <div class="form-group"><label>Select Case (Auto-populates parties, court &amp; sections)</label>
              <select name="case_id"><option value="">-- Generic Template --</option>${cases.map((c) => `<option value="${c.id}" ${c.id === params.caseId ? "selected" : ""}>${esc(c.case_number)} — ${esc(c.case_title)}</option>`).join("")}</select>
            </div>
            <div class="form-group"><label>${esc(window.NyayI18n.t("response_lang"))}</label>
              <select name="language">${window.NyayI18n.renderLangOptions()}</select>
            </div>
            <div class="form-group"><label>Custom Advocate Instructions (Optional)</label><input class="input" name="custom_instructions" placeholder="e.g. Emphasize lack of territorial jurisdiction and BSA Sec 63 defect..." /></div>
            <div class="form-group full"><button class="btn btn-gold" type="submit">✨ Generate Editable Draft</button></div>
          </form>
        </div>

        <div class="grid grid-2" style="grid-template-columns:0.85fr 1.35fr;">
          <div class="card">
            <div class="card-header"><h3 style="margin:0;">Saved Drafts (${drafts.length})</h3></div>
            ${drafts.map((d) => `
              <div style="padding:10px;border:1px solid ${selectedDraft?.id === d.id ? "#c9a227" : "#edf1f7"};border-radius:8px;margin-bottom:8px;cursor:pointer;background:${selectedDraft?.id === d.id ? "#fffdf5" : "#fff"};" data-pick-draft="${d.id}">
                <div style="font-weight:600;">${esc(d.title)}</div>
                <div style="display:flex;justify-content:space-between;margin-top:4px;">
                  <span class="badge ${d.status === "approved_by_advocate" ? "badge-success" : "badge-warning"}">${d.status === "approved_by_advocate" ? "Advocate Approved" : "Pending Review"}</span>
                  <span style="font-size:11.5px;color:#52627a;">${esc(d.template_label)}</span>
                </div>
              </div>`).join("") || "<div style='color:#52627a;'>No drafts generated yet.</div>"}
          </div>

          <div class="card" id="draft-editor-pane">
            ${
              selectedDraft
                ? `
              <div class="card-header">
                <div style="flex:1;"><input class="input" id="draft-title-in" value="${esc(selectedDraft.title)}" /></div>
                <span class="badge ${selectedDraft.status === "approved_by_advocate" ? "badge-success" : "badge-warning"}">${selectedDraft.status === "approved_by_advocate" ? "Approved" : "Draft Pending Review"}</span>
              </div>
              <textarea id="draft-content-in" rows="18" style="font-family:monospace;font-size:12.5px;">${esc(selectedDraft.content_markdown)}</textarea>
              <div class="notice-box" style="margin:10px 0;">Advocate Safeguard: NyayAI never auto-files documents. Review carefully and approve before exporting for court filing.</div>
              <div style="display:flex;gap:8px;flex-wrap:wrap;">
                <button class="btn btn-primary btn-sm" id="draft-save-btn">💾 Save Edits</button>
                <button class="btn btn-gold btn-sm" id="draft-approve-btn">✅ Approve as Advocate</button>
                <a class="btn btn-outline btn-sm" href="${NyayAPI.authedUrl(`/api/drafts/${selectedDraft.id}/export/docx`)}">📄 Export DOCX</a>
                <a class="btn btn-outline btn-sm" href="${NyayAPI.authedUrl(`/api/drafts/${selectedDraft.id}/export/pdf`)}">📕 Export PDF</a>
              </div>`
                : `<div style="padding:30px;text-align:center;color:#52627a;">Generate or select a draft to edit and export.</div>`
            }
          </div>
        </div>`;

      document.getElementById("draft-gen-form").onsubmit = async (e) => {
        e.preventDefault();
        const payload = Object.fromEntries(new FormData(e.target).entries());
        if (!payload.case_id) payload.case_id = null;
        selectedDraft = await NyayAPI.post("/api/drafts/generate", payload);
        toast("Draft generated and saved for Advocate review.");
        await loadList();
      };

      el.querySelectorAll("[data-pick-draft]").forEach((b) => {
        b.onclick = () => {
          selectedDraft = drafts.find((x) => x.id === b.dataset.pickDraft);
          loadList();
        };
      });

      if (selectedDraft) {
        document.getElementById("draft-save-btn").onclick = async () => {
          selectedDraft = await NyayAPI.put(`/api/drafts/${selectedDraft.id}`, {
            title: document.getElementById("draft-title-in").value,
            content_markdown: document.getElementById("draft-content-in").value,
          });
          toast("Draft saved.");
          await loadList();
        };
        document.getElementById("draft-approve-btn").onclick = async () => {
          try {
            selectedDraft = await NyayAPI.put(`/api/drafts/${selectedDraft.id}`, {
              title: document.getElementById("draft-title-in").value,
              content_markdown: document.getElementById("draft-content-in").value,
              approve: true,
            });
            toast("Draft marked Approved by Advocate.");
            await loadList();
          } catch (err) {
            toast(err.message, true);
          }
        };
      }
    }
    await loadList();
  }

  return { renderAIAssistant, renderLegalResearch, renderDrafts };
})();

```

## `frontend/js/views_core.js`
```javascript
/**
 * Core Views: Authentication, Main Dashboard, My Cases, Add/Edit Case, and Detailed Case Profile
 */
window.NyayViewsCore = (() => {
  const { esc, renderMarkdownLite, logoSVG, statusBadge, toast, openModal, renderBarChart, renderDonutChart } = window.NyayUI;

  // ==================== 1. AUTHENTICATION SCREEN ====================
  function renderAuth(container, onSuccess) {
    let mode = "login"; // login | register | forgot
    function draw() {
      const t = window.NyayI18n.t;
      container.innerHTML = `
        <div class="auth-wrapper">
          <div class="auth-container">
            <div class="auth-hero">
              <div>
                <div style="display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:22px;">
                  <div style="display:flex;align-items:center;gap:12px;">
                    ${logoSVG(46)}
                    <div>
                      <div style="font-size:20px;font-weight:800;letter-spacing:0.02em;">NyayAI</div>
                      <div style="font-size:11px;color:#dfb93e;text-transform:uppercase;letter-spacing:0.1em;">${esc(t("brand_sub"))}</div>
                    </div>
                  </div>
                  <select id="auth-lang-sel" style="width:auto;background:#13223e;color:#fff;border-color:rgba(201,162,39,0.5);font-size:12px;">
                    ${window.NyayI18n.renderLangOptions()}
                  </select>
                </div>
                <h1 class="serif-title">${esc(t("auth_hero_title"))}</h1>
                <p style="font-size:13.5px;line-height:1.6;margin-top:12px;">
                  Centralize cases, CNR court retrieval, hearing reminders, BNS/BNSS/BSA &amp; IPC/CrPC/IEA research,
                  encrypted client records, and court-ready legal drafting in one isolated workspace.
                </p>
              </div>
              <div style="border-top:1px solid rgba(255,255,255,0.14);padding-top:16px;font-size:12px;color:#cbd5e1;">
                <strong style="color:#dfb93e;">Demo Credentials [SAMPLE DATA]:</strong><br/>
                Primary Chamber: <code>advocate@nyayai.in</code> / <code>NyayAI@2026</code><br/>
                Isolated Chamber 2: <code>advocate2@nyayai.in</code> / <code>NyayAI@2026</code>
                <div style="margin-top:8px;opacity:0.85;">
                  🔒 Workspace-isolated • Encrypted client IDs • DPDP Act 2023 aligned
                </div>
              </div>
            </div>
            <div class="auth-panel">
              <div class="tabs">
                <button class="tab-btn ${mode === "login" ? "active" : ""}" data-auth-tab="login">${esc(t("auth_login_tab"))}</button>
                <button class="tab-btn ${mode === "register" ? "active" : ""}" data-auth-tab="register">${esc(t("auth_register_tab"))}</button>
                <button class="tab-btn ${mode === "forgot" ? "active" : ""}" data-auth-tab="forgot">${esc(t("auth_forgot_tab"))}</button>
              </div>
              <div id="auth-form-body"></div>
            </div>
          </div>
        </div>`;

      document.getElementById("auth-lang-sel").onchange = (e) => {
        window.NyayI18n.setLang(e.target.value);
        draw();
      };

      container.querySelectorAll("[data-auth-tab]").forEach((btn) => {
        btn.onclick = () => {
          mode = btn.dataset.authTab;
          draw();
        };
      });

      const body = document.getElementById("auth-form-body");
      if (mode === "login") {
        body.innerHTML = `
          <form id="login-form" class="grid" style="gap:14px;">
            <div class="form-group">
              <label>Registered Email</label>
              <input class="input" type="email" name="email" value="advocate@nyayai.in" required />
            </div>
            <div class="form-group">
              <label>Password</label>
              <input class="input" type="password" name="password" value="NyayAI@2026" required />
            </div>
            <button class="btn btn-primary" type="submit">${esc(t("auth_signin_btn"))}</button>
            <button class="btn btn-outline btn-sm" type="button" id="demo-fill-2">Try Isolated Chamber 2 (advocate2@nyayai.in)</button>
          </form>`;
        document.getElementById("demo-fill-2").onclick = () => {
          body.querySelector('[name="email"]').value = "advocate2@nyayai.in";
          body.querySelector('[name="password"]').value = "NyayAI@2026";
        };
        document.getElementById("login-form").onsubmit = async (e) => {
          e.preventDefault();
          const fd = new FormData(e.target);
          try {
            const res = await NyayAPI.post("/api/auth/login", {
              email: fd.get("email"),
              password: fd.get("password"),
            });
            NyayAPI.setSession(res.access_token, res.user);
            toast(`Welcome back, ${res.user.full_name}`);
            onSuccess(res.user);
          } catch (err) {
            toast(err.message, true);
          }
        };
      } else if (mode === "register") {
        body.innerHTML = `
          <form id="register-form" class="form-grid">
            <div class="form-group"><label>Full Name *</label><input class="input" name="full_name" placeholder="Adv. Priya Nair" required /></div>
            <div class="form-group"><label>Email *</label><input class="input" type="email" name="email" required /></div>
            <div class="form-group"><label>Mobile Number *</label><input class="input" name="mobile" placeholder="+91-98XXXXXXXX" required /></div>
            <div class="form-group"><label>Password (min 8 chars) *</label><input class="input" type="password" name="password" minlength="8" required /></div>
            <div class="form-group"><label>Profile Type</label>
              <select name="workspace_type"><option value="individual">Individual Advocate</option><option value="law_firm">Law Firm / Chamber</option></select>
            </div>
            <div class="form-group"><label>Role</label>
              <select name="role"><option value="advocate">Advocate</option><option value="admin">Firm Administrator</option><option value="associate">Associate</option><option value="clerk">Court Clerk</option></select>
            </div>
            <div class="form-group full"><label>Chamber / Law Firm Name *</label><input class="input" name="workspace_name" placeholder="Nair Legal Chambers" required /></div>
            <div class="form-group"><label>Bar Council Enrolment No.</label><input class="input" name="bar_enrolment_no" placeholder="D/1234/2018" /></div>
            <div class="form-group"><label>Primary Courts Practiced</label><input class="input" name="courts_practiced" placeholder="High Court of Delhi" /></div>
            <div class="form-group full">
              <label style="display:flex;align-items:flex-start;gap:8px;font-weight:500;">
                <input type="checkbox" name="dpdp_consent" checked required style="width:auto;margin-top:3px;" />
                <span>I consent to processing chamber &amp; client records strictly within my private workspace in accordance with the Digital Personal Data Protection Act, 2023 (no external AI model training).</span>
              </label>
            </div>
            <div class="form-group full"><button class="btn btn-gold" type="submit">Create Private Workspace</button></div>
          </form>`;
        document.getElementById("register-form").onsubmit = async (e) => {
          e.preventDefault();
          const fd = new FormData(e.target);
          try {
            const res = await NyayAPI.post("/api/auth/register", {
              full_name: fd.get("full_name"),
              email: fd.get("email"),
              mobile: fd.get("mobile"),
              password: fd.get("password"),
              workspace_type: fd.get("workspace_type"),
              role: fd.get("role"),
              workspace_name: fd.get("workspace_name"),
              bar_enrolment_no: fd.get("bar_enrolment_no"),
              courts_practiced: fd.get("courts_practiced"),
              dpdp_consent: !!fd.get("dpdp_consent"),
            });
            NyayAPI.setSession(res.access_token, res.user);
            if (res.dev_otp_preview) {
              toast(`Workspace created! Dev OTPs — Email: ${res.dev_otp_preview.email_otp}, Mobile: ${res.dev_otp_preview.mobile_otp}`);
            } else {
              toast("Workspace created successfully.");
            }
            onSuccess(res.user);
          } catch (err) {
            toast(err.message, true);
          }
        };
      } else {
        body.innerHTML = `
          <form id="forgot-form" class="grid" style="gap:12px;">
            <div class="form-group"><label>Account Email</label><input class="input" type="email" name="email" required /></div>
            <button class="btn btn-primary" type="submit">Send Password Reset OTP</button>
          </form>
          <div id="reset-box" style="margin-top:16px;display:none;">
            <form id="reset-form" class="grid" style="gap:10px;">
              <div class="form-group"><label>OTP Code</label><input class="input" name="otp_code" required /></div>
              <div class="form-group"><label>New Password</label><input class="input" type="password" name="new_password" minlength="8" required /></div>
              <button class="btn btn-gold" type="submit">Reset Password</button>
            </form>
          </div>`;
        let resetEmail = "";
        document.getElementById("forgot-form").onsubmit = async (e) => {
          e.preventDefault();
          resetEmail = new FormData(e.target).get("email");
          try {
            const res = await NyayAPI.post("/api/auth/forgot-password", { email: resetEmail });
            document.getElementById("reset-box").style.display = "block";
            toast(res.dev_otp_preview ? `Reset OTP (Dev Preview): ${res.dev_otp_preview}` : res.message);
          } catch (err) {
            toast(err.message, true);
          }
        };
        document.getElementById("reset-form").onsubmit = async (e) => {
          e.preventDefault();
          const fd = new FormData(e.target);
          try {
            await NyayAPI.post("/api/auth/reset-password", {
              email: resetEmail,
              otp_code: fd.get("otp_code"),
              new_password: fd.get("new_password"),
            });
            toast("Password reset complete. Please log in.");
            mode = "login";
            draw();
          } catch (err) {
            toast(err.message, true);
          }
        };
      }
    }
    draw();
  }

  // ==================== 2. MAIN DASHBOARD ====================
  async function renderDashboard(el, navigate) {
    el.innerHTML = `<div class="card">Loading chamber dashboard...</div>`;
    try {
      const data = await NyayAPI.get("/api/dashboard");
      const k = data.kpis;
      const t = window.NyayI18n.t;
      el.innerHTML = `
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px;flex-wrap:wrap;gap:10px;">
          <div>
            <h1 class="serif-title" style="margin:0;">${esc(t("dash_title"))}</h1>
            <div style="font-size:12.5px;color:#52627a;">${esc(t("dash_sub"))}</div>
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap;">
            <button class="btn btn-gold" id="dash-add-case">${esc(t("add_case_btn"))}</button>
            <button class="btn btn-primary" id="dash-ask-ai">⚖ ${esc(t("ask_ai_btn"))}</button>
          </div>
        </div>

        <div class="grid grid-4" style="margin-bottom:16px;">
          <div class="kpi-card"><div class="kpi-label">${esc(t("kpi_active"))}</div><div class="kpi-value">${k.active_cases}</div><div class="kpi-sub">Total matters: ${k.total_cases}</div></div>
          <div class="kpi-card gold"><div class="kpi-label">${esc(t("kpi_pending"))}</div><div class="kpi-value">${k.pending_cases}</div><div class="kpi-sub">Disposed: ${k.disposed_cases}</div></div>
          <div class="kpi-card success"><div class="kpi-label">${esc(t("kpi_clients"))}</div><div class="kpi-value">${k.total_clients}</div><div class="kpi-sub">Private workspace isolated</div></div>
          <div class="kpi-card danger"><div class="kpi-label">${esc(t("kpi_today"))}</div><div class="kpi-value">${k.todays_hearings}</div><div class="kpi-sub">Upcoming: ${k.upcoming_hearings} | Overdue tasks: ${k.overdue_tasks}</div></div>
        </div>

        <div class="grid grid-2" style="margin-bottom:16px;">
          <div class="card">
            <div class="card-header"><h3 style="margin:0;">Cases by Court</h3></div>
            ${renderBarChart(data.charts.cases_by_court, "#0B1528", "#1C3157")}
          </div>
          <div class="card">
            <div class="card-header"><h3 style="margin:0;">Cases by Case Status</h3></div>
            ${renderDonutChart(data.charts.cases_by_status)}
          </div>
          <div class="card">
            <div class="card-header"><h3 style="margin:0;">Monthly Case Activity</h3></div>
            ${renderBarChart(data.charts.monthly_activity, "#C9A227", "#0B1528")}
          </div>
          <div class="card">
            <div class="card-header"><h3 style="margin:0;">Upcoming Hearing Schedule</h3></div>
            ${renderBarChart(data.charts.upcoming_schedule, "#0F766E", "#C9A227")}
          </div>
        </div>

        <div class="grid grid-3">
          <div class="card">
            <div class="card-header">
              <h3 style="margin:0;">Today's &amp; Upcoming Hearings</h3>
              <button class="btn btn-outline btn-sm" id="dash-go-cal">Calendar</button>
            </div>
            ${
              [...data.todays_hearings_list, ...data.upcoming_hearings_list].slice(0, 6).length
                ? [...data.todays_hearings_list, ...data.upcoming_hearings_list]
                    .slice(0, 6)
                    .map(
                      (h) => `
                  <div style="padding:8px 0;border-bottom:1px solid #edf1f7;">
                    <div style="font-weight:600;color:#0b1528;">${esc(h.title)}</div>
                    <div style="font-size:12px;color:#52627a;">📅 ${esc(h.hearing_date)} ${h.hearing_time ? "• " + esc(h.hearing_time) : ""} • ${esc(h.court_room || "")}</div>
                  </div>`
                    )
                    .join("")
                : `<div style="color:#52627a;">No upcoming hearings scheduled.</div>`
            }
          </div>

          <div class="card">
            <div class="card-header">
              <h3 style="margin:0;">Overdue Tasks &amp; Alerts</h3>
              <button class="btn btn-outline btn-sm" id="dash-go-tasks">Tasks</button>
            </div>
            ${
              data.overdue_tasks_list.length
                ? data.overdue_tasks_list
                    .map(
                      (t) => `
                  <div style="padding:8px 0;border-bottom:1px solid #edf1f7;">
                    <span class="badge badge-danger">Overdue: ${esc(t.due_date)}</span>
                    <div style="font-weight:600;margin-top:3px;">${esc(t.title)}</div>
                  </div>`
                    )
                    .join("")
                : `<div class="notice-box info">All filing &amp; hearing tasks are on track.</div>`
            }
            <div style="margin-top:12px;">
              <strong style="font-size:12px;color:#52627a;">IMPORTANT NOTIFICATIONS (${k.unread_notifications} unread)</strong>
              ${data.notifications
                .slice(0, 3)
                .map(
                  (n) => `
                <div style="padding:6px 0;font-size:12.5px;border-bottom:1px solid #edf1f7;">
                  <strong>${esc(n.title)}</strong><br/>
                  <span style="color:#52627a;">${esc(n.message)}</span>
                </div>`
                )
                .join("")}
            </div>
          </div>

          <div class="card">
            <div class="card-header">
              <h3 style="margin:0;">Recently Updated Cases</h3>
              <button class="btn btn-outline btn-sm" id="dash-go-cases">View All</button>
            </div>
            ${data.recently_updated_cases
              .map(
                (c) => `
              <div style="padding:8px 0;border-bottom:1px solid #edf1f7;cursor:pointer;" data-open-case="${c.id}">
                <div style="display:flex;justify-content:space-between;gap:6px;">
                  <strong style="color:#0b1528;">${esc(c.case_number)}</strong>
                  ${statusBadge(c.case_status)}
                </div>
                <div style="font-size:12.5px;margin-top:2px;">${esc(c.case_title)}</div>
                <div style="font-size:11.5px;color:#52627a;">${esc(c.court_name)}</div>
              </div>`
              )
              .join("")}
          </div>
        </div>`;

      document.getElementById("dash-add-case").onclick = () => navigate("add-case");
      document.getElementById("dash-ask-ai").onclick = () => navigate("ai-assistant");
      document.getElementById("dash-go-cal").onclick = () => navigate("calendar");
      document.getElementById("dash-go-tasks").onclick = () => navigate("tasks");
      document.getElementById("dash-go-cases").onclick = () => navigate("cases");
      el.querySelectorAll("[data-open-case]").forEach((node) => {
        node.onclick = () => navigate("case-detail", { caseId: node.dataset.openCase });
      });
    } catch (err) {
      el.innerHTML = `<div class="notice-box danger">${esc(err.message)}</div>`;
    }
  }

  // ==================== 3. MY CASES LIST ====================
  async function renderCasesList(el, navigate) {
    el.innerHTML = `
      <div class="card">
        <div class="card-header">
          <div>
            <h2 style="margin:0;">My Cases</h2>
            <div style="font-size:12px;color:#52627a;">Private workspace docket — strictly isolated to your chamber</div>
          </div>
          <button class="btn btn-gold" id="cases-new-btn">+ Add New Case</button>
        </div>
        <div style="display:flex;gap:10px;margin-bottom:14px;flex-wrap:wrap;">
          <input class="input" id="case-filter-q" placeholder="Filter by title, case no., CNR, court, or section..." style="flex:1;min-width:220px;" />
          <select id="case-filter-status" style="width:180px;">
            <option value="All">All Statuses</option>
            <option value="Active">Active</option>
            <option value="Pending">Pending</option>
            <option value="Hearing Scheduled">Hearing Scheduled</option>
            <option value="Reserved for Order">Reserved for Order</option>
            <option value="Disposed">Disposed</option>
          </select>
          <button class="btn btn-primary" id="case-filter-btn">Filter</button>
        </div>
        <div class="table-wrap" id="cases-table-wrap">Loading cases...</div>
      </div>`;

    document.getElementById("cases-new-btn").onclick = () => navigate("add-case");

    async function load() {
      const q = document.getElementById("case-filter-q").value;
      const st = document.getElementById("case-filter-status").value;
      const rows = await NyayAPI.get(`/api/cases?search=${encodeURIComponent(q)}&status_filter=${encodeURIComponent(st)}`);
      const wrap = document.getElementById("cases-table-wrap");
      if (!rows.length) {
        wrap.innerHTML = `<div style="padding:20px;text-align:center;color:#52627a;">No cases matched your criteria.</div>`;
        return;
      }
      wrap.innerHTML = `
        <table>
          <thead>
            <tr>
              <th>Case / CNR</th>
              <th>Court &amp; Judge</th>
              <th>Client &amp; Opposite Party</th>
              <th>Next Hearing</th>
              <th>Status</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            ${rows
              .map(
                (c) => `
              <tr>
                <td>
                  <strong style="color:#0b1528;cursor:pointer;" data-view-case="${c.id}">${esc(c.case_title)}</strong><br/>
                  <span style="font-size:12px;color:#52627a;">${esc(c.case_number)} ${c.cnr_number ? "• CNR: <code>" + esc(c.cnr_number) + "</code>" : ""}</span>
                  ${c.is_sample_demo ? '<span class="badge badge-gold" style="margin-left:4px;">Sample Demo</span>' : ""}
                </td>
                <td>${esc(c.court_name)}<br/><span style="font-size:12px;color:#52627a;">${esc(c.judge_name || "")}</span></td>
                <td>${esc(c.client_name)}<br/><span style="font-size:12px;color:#52627a;">vs ${esc(c.opposite_party_name || c.respondent_name)}</span></td>
                <td>${c.next_hearing_date ? `<strong>${esc(c.next_hearing_date)}</strong>` : "—"}</td>
                <td>${statusBadge(c.case_status)}</td>
                <td>
                  <div style="display:flex;gap:6px;">
                    <button class="btn btn-primary btn-sm" data-view-case="${c.id}">Open</button>
                    <button class="btn btn-outline btn-sm" data-edit-case="${c.id}">Edit</button>
                  </div>
                </td>
              </tr>`
              )
              .join("")}
          </tbody>
        </table>`;

      wrap.querySelectorAll("[data-view-case]").forEach((b) => {
        b.onclick = () => navigate("case-detail", { caseId: b.dataset.viewCase });
      });
      wrap.querySelectorAll("[data-edit-case]").forEach((b) => {
        b.onclick = () => navigate("add-case", { editCaseId: b.dataset.editCase });
      });
    }

    document.getElementById("case-filter-btn").onclick = load;
    document.getElementById("case-filter-q").onkeydown = (e) => { if (e.key === "Enter") load(); };
    await load();
  }

  // ==================== 4. ADD / EDIT CASE + COURT RETRIEVAL ====================
  async function renderAddEditCase(el, navigate, params = {}) {
    const editId = params.editCaseId || null;
    const clients = await NyayAPI.get("/api/clients");
    let existing = null;
    if (editId) {
      const detail = await NyayAPI.get(`/api/cases/${editId}`);
      existing = detail.case;
    }
    const user = NyayAPI.getStoredUser();

    el.innerHTML = `
      <div class="card" style="margin-bottom:16px;">
        <div class="card-header">
          <div>
            <h2 style="margin:0;">${editId ? "Edit Case Details" : "Add New Case &amp; Retrieve Court Information"}</h2>
            <div style="font-size:12px;color:#52627a;">Enter a 16-digit CNR number (e.g. Demo: <code>DLCT010045122025</code> or <code>MHMM020089312024</code>) to fetch available court metadata</div>
          </div>
        </div>
        <div style="display:flex;gap:10px;flex-wrap:wrap;align-items:flex-end;">
          <div class="form-group" style="flex:1;min-width:200px;">
            <label>CNR Number (16-digit eCourts ID)</label>
            <input class="input" id="ret-cnr" placeholder="DLCT010045122025" value="${esc(existing?.cnr_number || "")}" />
          </div>
          <div class="form-group" style="width:180px;">
            <label>Case Number</label>
            <input class="input" id="ret-caseno" placeholder="CS (COMM) 412/2025" value="${esc(existing?.case_number || "")}" />
          </div>
          <div class="form-group" style="width:180px;">
            <label>Court Forum</label>
            <select id="ret-level">
              <option value="district">District / eCourts</option>
              <option value="high_court">High Court</option>
              <option value="supreme_court">Supreme Court</option>
              <option value="india_kanoon">India Kanoon</option>
            </select>
          </div>
          <button class="btn btn-gold" type="button" id="ret-fetch-btn">🔍 Retrieve Court Info</button>
        </div>
        <div id="ret-result-box" style="margin-top:12px;"></div>
      </div>

      <div class="card">
        <form id="case-form" class="form-grid">
          <div class="form-group full"><label>Case Title *</label><input class="input" name="case_title" value="${esc(existing?.case_title || "")}" placeholder="Petitioner v. Respondent" required /></div>
          <div class="form-group"><label>Case Number *</label><input class="input" name="case_number" value="${esc(existing?.case_number || "")}" required /></div>
          <div class="form-group"><label>CNR Number</label><input class="input" name="cnr_number" value="${esc(existing?.cnr_number || "")}" /></div>
          <div class="form-group"><label>Case Type *</label><input class="input" name="case_type" value="${esc(existing?.case_type || "Civil Suit")}" required /></div>
          <div class="form-group"><label>Case Category *</label>
            <select name="case_category">
              ${["Civil", "Criminal", "Commercial", "Criminal / NI Act", "Constitutional / Writ", "Property / Civil", "Arbitration", "Family Law"]
                .map((opt) => `<option value="${opt}" ${existing?.case_category === opt ? "selected" : ""}>${opt}</option>`)
                .join("")}
            </select>
          </div>
          <div class="form-group"><label>Court Name *</label><input class="input" name="court_name" value="${esc(existing?.court_name || "")}" required /></div>
          <div class="form-group"><label>Court Location</label><input class="input" name="court_location" value="${esc(existing?.court_location || "")}" /></div>
          <div class="form-group"><label>Judge Name (if known)</label><input class="input" name="judge_name" value="${esc(existing?.judge_name || "")}" /></div>
          <div class="form-group"><label>Case Status *</label>
            <select name="case_status">
              ${["Pending", "Active", "Hearing Scheduled", "Reserved for Order", "Disposed"]
                .map((s) => `<option value="${s}" ${existing?.case_status === s ? "selected" : ""}>${s}</option>`)
                .join("")}
            </select>
          </div>
          <div class="form-group"><label>Petitioner / Plaintiff *</label><input class="input" name="petitioner_name" value="${esc(existing?.petitioner_name || "")}" required /></div>
          <div class="form-group"><label>Respondent / Defendant *</label><input class="input" name="respondent_name" value="${esc(existing?.respondent_name || "")}" required /></div>
          <div class="form-group"><label>Link Existing Client (Optional)</label>
            <select name="client_id" id="case-client-select">
              <option value="">-- Manual Client Name --</option>
              ${clients.map((cl) => `<option value="${cl.id}" data-cname="${esc(cl.full_name)}" ${existing?.client_id === cl.id ? "selected" : ""}>${esc(cl.full_name)}</option>`).join("")}
            </select>
          </div>
          <div class="form-group"><label>Client Name *</label><input class="input" name="client_name" value="${esc(existing?.client_name || "")}" required /></div>
          <div class="form-group"><label>Opposite Party Name</label><input class="input" name="opposite_party_name" value="${esc(existing?.opposite_party_name || "")}" /></div>
          <div class="form-group"><label>Advocate Name *</label><input class="input" name="advocate_name" value="${esc(existing?.advocate_name || user?.full_name || "")}" required /></div>
          <div class="form-group"><label>Filing Date</label><input class="input" type="date" name="filing_date" value="${esc(existing?.filing_date || "")}" /></div>
          <div class="form-group"><label>Previous Hearing Date</label><input class="input" type="date" name="previous_hearing_date" value="${esc(existing?.previous_hearing_date || "")}" /></div>
          <div class="form-group"><label>Next Hearing Date (Auto-creates 7/3/1/0-day reminders)</label><input class="input" type="date" name="next_hearing_date" value="${esc(existing?.next_hearing_date || "")}" /></div>
          <div class="form-group full"><label>Relevant Legal Sections (BNS / BNSS / BSA / IPC / CrPC / CPC / NI Act)</label><input class="input" name="relevant_sections" value="${esc(existing?.relevant_sections || "")}" placeholder="e.g. BNSS Sec 482; BNS Sec 318(4); CPC Order XXXIX" /></div>
          <div class="form-group full"><label>Case Description &amp; Material Facts</label><textarea name="case_description" rows="4">${esc(existing?.case_description || "")}</textarea></div>
          <div class="form-group full"><label>Important Chamber Notes</label><textarea name="important_notes" rows="2">${esc(existing?.important_notes || "")}</textarea></div>
          <div class="form-group full" style="display:flex;gap:10px;flex-direction:row;">
            <button class="btn btn-primary" type="submit">${editId ? "Save Changes" : "Save Case to Workspace"}</button>
            <button class="btn btn-outline" type="button" id="cancel-case-btn">Cancel</button>
          </div>
        </form>
      </div>`;

    document.getElementById("cancel-case-btn").onclick = () => navigate("cases");
    document.getElementById("case-client-select").onchange = (e) => {
      const opt = e.target.selectedOptions[0];
      if (opt && opt.dataset.cname) {
        document.querySelector('#case-form [name="client_name"]').value = opt.dataset.cname;
      }
    };

    document.getElementById("ret-fetch-btn").onclick = async () => {
      const box = document.getElementById("ret-result-box");
      box.innerHTML = "Checking authorized court data sources...";
      try {
        const res = await NyayAPI.post("/api/cases/retrieve-court-info", {
          cnr_number: document.getElementById("ret-cnr").value,
          case_number: document.getElementById("ret-caseno").value,
          court_level: document.getElementById("ret-level").value,
          case_id: editId,
        });
        const cnrMeta = res.cnr_metadata ? `<div><strong>CNR Metadata:</strong> ${esc(res.cnr_metadata.message)}</div>` : "";
        let fillHtml = "";
        if (res.case_data) {
          const d = res.case_data;
          fillHtml = `
            <div style="margin-top:8px;">
              <strong>Found Record:</strong> ${esc(d.case_title)} (${esc(d.case_status)})
              <button class="btn btn-primary btn-sm" type="button" id="apply-ret-btn" style="margin-left:8px;">Populate Form Fields</button>
            </div>`;
        }
        box.innerHTML = `
          <div class="notice-box ${res.status === "verified_live" ? "info" : ""}">
            <div><strong>Source:</strong> ${esc(res.source)} | <strong>Retrieved At:</strong> ${esc(res.retrieved_at)}</div>
            ${cnrMeta}
            <div style="margin-top:4px;">${esc(res.notice)}</div>
            <div style="margin-top:4px;"><a href="${esc(res.portal_url)}" target="_blank" rel="noopener">Open Official Court Portal ↗</a></div>
            ${fillHtml}
          </div>`;
        const applyBtn = document.getElementById("apply-ret-btn");
        if (applyBtn && res.case_data) {
          applyBtn.onclick = () => {
            const d = res.case_data;
            const f = document.getElementById("case-form");
            ["case_title", "case_number", "cnr_number", "case_type", "court_name", "court_location", "judge_name", "petitioner_name", "respondent_name", "filing_date", "previous_hearing_date", "next_hearing_date", "relevant_sections"].forEach((k) => {
              if (d[k] && f.querySelector(`[name="${k}"]`)) f.querySelector(`[name="${k}"]`).value = d[k];
            });
            if (d.petitioner_name) f.querySelector('[name="client_name"]').value = d.petitioner_name;
            if (d.respondent_name) f.querySelector('[name="opposite_party_name"]').value = d.respondent_name;
            toast("Form populated with retrieved data.");
          };
        }
      } catch (err) {
        box.innerHTML = `<div class="notice-box danger">${esc(err.message)}</div>`;
      }
    };

    document.getElementById("case-form").onsubmit = async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      const payload = Object.fromEntries(fd.entries());
      ["filing_date", "next_hearing_date", "previous_hearing_date", "client_id"].forEach((k) => {
        if (!payload[k]) payload[k] = null;
      });
      try {
        const saved = editId
          ? await NyayAPI.put(`/api/cases/${editId}`, payload)
          : await NyayAPI.post("/api/cases", payload);
        toast(editId ? "Case updated." : "Case created with automated hearing reminders.");
        navigate("case-detail", { caseId: saved.id });
      } catch (err) {
        toast(err.message, true);
      }
    };
  }

  // ==================== 5. DETAILED CASE PROFILE ====================
  async function renderCaseDetail(el, navigate, params = {}) {
    const caseId = params.caseId;
    if (!caseId) return navigate("cases");
    el.innerHTML = `<div class="card">Loading case dossier...</div>`;
    let activeTab = params.tab || "overview";

    async function load() {
      const data = await NyayAPI.get(`/api/cases/${caseId}`);
      const c = data.case;

      el.innerHTML = `
        <div class="card" style="margin-bottom:16px;">
          <div style="display:flex;justify-content:space-between;align-items:flex-start;flex-wrap:wrap;gap:12px;">
            <div>
              <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
                <span class="badge badge-navy">${esc(c.case_number)}</span>
                ${c.cnr_number ? `<span class="badge badge-gold">CNR: ${esc(c.cnr_number)}</span>` : ""}
                ${statusBadge(c.case_status)}
                ${c.is_sample_demo ? `<span class="badge badge-warning">Sample Demo Record</span>` : ""}
              </div>
              <h1 class="serif-title" style="margin-top:8px;">${esc(c.case_title)}</h1>
              <div style="font-size:13px;color:#52627a;">
                🏛 ${esc(c.court_name)} ${c.court_location ? "(" + esc(c.court_location) + ")" : ""}
                ${c.judge_name ? "• Bench: " + esc(c.judge_name) : ""}
              </div>
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap;">
              <button class="btn btn-gold btn-sm" id="cd-analyze-btn">🧠 Run AI Case Analysis</button>
              <button class="btn btn-primary btn-sm" id="cd-ask-ai-btn">⚖ Ask AI About Case</button>
              <button class="btn btn-outline btn-sm" id="cd-draft-btn">📝 Draft Document</button>
              <button class="btn btn-outline btn-sm" id="cd-edit-btn">✎ Edit</button>
            </div>
          </div>
        </div>

        <div class="card">
          <div class="tabs">
            <button class="tab-btn ${activeTab === "overview" ? "active" : ""}" data-cd-tab="overview">Overview &amp; Parties</button>
            <button class="tab-btn ${activeTab === "hearings" ? "active" : ""}" data-cd-tab="hearings">Hearing History (${data.hearings.length})</button>
            <button class="tab-btn ${activeTab === "docs" ? "active" : ""}" data-cd-tab="docs">Documents (${data.documents.length})</button>
            <button class="tab-btn ${activeTab === "analysis" ? "active" : ""}" data-cd-tab="analysis">AI Analysis &amp; Strategy (${data.analyses.length})</button>
            <button class="tab-btn ${activeTab === "retrieval" ? "active" : ""}" data-cd-tab="retrieval">Court Retrieval Sync</button>
          </div>
          <div id="cd-tab-body"></div>
        </div>`;

      el.querySelectorAll("[data-cd-tab]").forEach((b) => {
        b.onclick = () => {
          activeTab = b.dataset.cdTab;
          renderTab();
          el.querySelectorAll("[data-cd-tab]").forEach((x) => x.classList.toggle("active", x.dataset.cdTab === activeTab));
        };
      });

      document.getElementById("cd-edit-btn").onclick = () => navigate("add-case", { editCaseId: c.id });
      document.getElementById("cd-ask-ai-btn").onclick = () => navigate("ai-assistant", { caseId: c.id });
      document.getElementById("cd-draft-btn").onclick = () => navigate("drafts", { caseId: c.id });
      document.getElementById("cd-analyze-btn").onclick = async () => {
        toast("Running AI Case Analysis & Strategy...");
        await NyayAPI.post(`/api/cases/${c.id}/analyze`, {});
        activeTab = "analysis";
        await load();
        toast("New AI Case Analysis version saved.");
      };

      function renderTab() {
        const body = document.getElementById("cd-tab-body");
        if (activeTab === "overview") {
          body.innerHTML = `
            <div class="grid grid-2">
              <div>
                <p><strong>Petitioner / Plaintiff:</strong> ${esc(c.petitioner_name)}</p>
                <p><strong>Respondent / Defendant:</strong> ${esc(c.respondent_name)}</p>
                <p><strong>Our Client:</strong> ${esc(c.client_name)}</p>
                <p><strong>Opposite Party:</strong> ${esc(c.opposite_party_name || "—")}</p>
                <p><strong>Advocate on Record:</strong> ${esc(c.advocate_name)}</p>
              </div>
              <div>
                <p><strong>Category / Type:</strong> ${esc(c.case_category)} — ${esc(c.case_type)}</p>
                <p><strong>Filing Date:</strong> ${esc(c.filing_date || "—")}</p>
                <p><strong>Previous Hearing:</strong> ${esc(c.previous_hearing_date || "—")}</p>
                <p><strong>Next Hearing Date:</strong> <strong style="color:#b91c1c;">${esc(c.next_hearing_date || "Not scheduled")}</strong></p>
                <p><strong>Relevant Sections:</strong> ${esc(c.relevant_sections || "—")}</p>
              </div>
            </div>
            <div style="margin-top:12px;padding-top:12px;border-top:1px solid #edf1f7;">
              <strong>Case Description &amp; Facts:</strong>
              <p style="white-space:pre-wrap;">${esc(c.case_description || "No description recorded.")}</p>
              <strong>Important Notes:</strong>
              <p style="white-space:pre-wrap;">${esc(c.important_notes || "None")}</p>
            </div>`;
        } else if (activeTab === "hearings") {
          body.innerHTML = `
            <form id="add-hearing-form" class="form-grid" style="margin-bottom:16px;background:#f8fafc;padding:12px;border-radius:8px;">
              <div class="form-group"><label>Hearing / Event Title *</label><input class="input" name="title" placeholder="Arguments on Charge / Evidence" required /></div>
              <div class="form-group"><label>Date *</label><input class="input" type="date" name="hearing_date" required /></div>
              <div class="form-group"><label>Time / Court Room</label><input class="input" name="court_room" value="${esc(c.court_name)}" /></div>
              <div class="form-group"><label>Purpose / Outcome Notes</label><input class="input" name="purpose" placeholder="Filing of WS / Cross-examination" /></div>
              <div class="form-group full"><button class="btn btn-primary btn-sm" type="submit">+ Add Hearing Date (Auto-schedules 7/3/1/0-day reminders)</button></div>
            </form>
            <table>
              <thead><tr><th>Date</th><th>Title</th><th>Purpose / Outcome</th><th>Source</th></tr></thead>
              <tbody>
                ${data.hearings
                  .map(
                    (h) => `
                  <tr>
                    <td><strong>${esc(h.hearing_date)}</strong><br/><span style="font-size:11.5px;">${esc(h.hearing_time || "")}</span></td>
                    <td>${esc(h.title)}</td>
                    <td>${esc(h.purpose || "")}${h.outcome_notes ? "<br/><em>Outcome: " + esc(h.outcome_notes) + "</em>" : ""}</td>
                    <td><span class="badge badge-muted">${esc(h.source)}</span></td>
                  </tr>`
                  )
                  .join("")}
              </tbody>
            </table>`;
          document.getElementById("add-hearing-form").onsubmit = async (e) => {
            e.preventDefault();
            const fd = new FormData(e.target);
            await NyayAPI.post(`/api/cases/${c.id}/hearings`, Object.fromEntries(fd.entries()));
            toast("Hearing added & reminders scheduled.");
            await load();
          };
        } else if (activeTab === "docs") {
          body.innerHTML = `
            <form id="case-doc-upload" class="form-grid" style="margin-bottom:16px;background:#f8fafc;padding:12px;border-radius:8px;">
              <div class="form-group"><label>Select File (PDF, DOCX, TXT, Image) *</label><input class="input" type="file" name="file" required /></div>
              <div class="form-group"><label>Document Category</label>
                <select name="category">
                  <option>FIR Document</option><option>Court Order</option><option>Notice</option>
                  <option>Petition</option><option>Written Statement</option><option>Evidence</option>
                  <option>Judgment</option><option>Other</option>
                </select>
              </div>
              <div class="form-group full"><label>Notes</label><input class="input" name="notes" placeholder="Optional filing index note" /></div>
              <div class="form-group full"><button class="btn btn-gold btn-sm" type="submit">⬆ Upload &amp; Run OCR / AI Summary</button></div>
            </form>
            ${
              data.documents.length
                ? `<table><thead><tr><th>Filename</th><th>Category</th><th>AI Summary</th><th>Actions</th></tr></thead><tbody>
                ${data.documents
                  .map(
                    (d) => `<tr>
                    <td><strong>${esc(d.filename)}</strong></td>
                    <td><span class="badge badge-navy">${esc(d.category)}</span></td>
                    <td style="font-size:12px;">${renderMarkdownLite(d.ai_summary || "")}</td>
                    <td><button class="btn btn-outline btn-sm" data-prev-doc="${d.id}">Preview</button></td>
                  </tr>`
                  )
                  .join("")}</tbody></table>`
                : `<div style="color:#52627a;">No documents uploaded to this case yet.</div>`
            }`;
          document.getElementById("case-doc-upload").onsubmit = async (e) => {
            e.preventDefault();
            const fd = new FormData(e.target);
            fd.append("case_id", c.id);
            try {
              await NyayAPI.post("/api/documents/upload", fd);
              toast("Document uploaded, OCR parsed & summarized.");
              await load();
            } catch (err) {
              toast(err.message, true);
            }
          };
          body.querySelectorAll("[data-prev-doc]").forEach((btn) => {
            btn.onclick = async () => {
              const allDocs = await NyayAPI.get(`/api/documents?case_id=${c.id}`);
              const target = allDocs.find((x) => x.id === btn.dataset.prevDoc);
              if (target) window.NyayUI.renderPreviewModal(target);
            };
          });
        } else if (activeTab === "analysis") {
          if (!data.analyses.length) {
            body.innerHTML = `<div class="notice-box info">No AI Case Analysis generated yet. Click <strong>Run AI Case Analysis</strong> above to analyze facts, uploaded documents, statutes, strengths, weaknesses, and next-hearing checklist.</div>`;
            return;
          }
          const latest = data.analyses[0];
          const a = latest.analysis;
          body.innerHTML = `
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;flex-wrap:wrap;">
              <div>
                <span class="badge badge-navy">Analysis v${latest.version_no}</span>
                <span class="badge badge-gold">${esc(latest.provider_mode)}</span>
                <span style="font-size:12px;color:#52627a;margin-left:8px;">Generated: ${esc(latest.created_at)}</span>
              </div>
              <span style="font-size:12px;color:#52627a;">History versions: ${data.analyses.length}</span>
            </div>
            <div class="grid grid-2" style="gap:14px;">
              <div class="card"><h4>Case Summary &amp; Facts</h4><p>${esc(a.case_summary)}</p><p style="font-size:12.5px;color:#52627a;">${esc(a.facts_of_the_case)}</p></div>
              <div class="card"><h4>Issues &amp; Applicable Laws</h4>
                <strong>Issues:</strong><ul>${(a.issues_involved || []).map((i) => `<li>${esc(i)}</li>`).join("")}</ul>
                <strong>Laws:</strong><ul>${(a.applicable_laws || []).map((l) => `<li>${esc(l)}</li>`).join("")}</ul>
              </div>
              <div class="card" style="border-top:3px solid #0f766e;"><h4>Strengths</h4><ul>${(a.strengths || []).map((s) => `<li>${esc(s)}</li>`).join("")}</ul></div>
              <div class="card" style="border-top:3px solid #b91c1c;"><h4>Weaknesses &amp; Evidence Gaps</h4>
                <ul>${(a.weaknesses || []).map((w) => `<li>${esc(w)}</li>`).join("")}</ul>
                <strong>Questions Requiring Further Evidence:</strong>
                <ul>${(a.questions_requiring_further_evidence || []).map((q) => `<li>${esc(q)}</li>`).join("")}</ul>
              </div>
              <div class="card"><h4>Supporting Judgments</h4>
                ${(a.supporting_judgments || []).map((j) => `<div style="margin-bottom:8px;"><strong>${esc(j.case_name)}</strong> (${esc(j.citation)})<br/><span style="font-size:12px;">${esc(j.principle)}</span> <a href="${esc(j.source_url)}" target="_blank">Source ↗</a></div>`).join("") || "No matched precedents."}
              </div>
              <div class="card"><h4>Defenses, Next Steps &amp; Hearing Checklist</h4>
                <strong>Possible Defenses:</strong><ul>${(a.possible_defenses || []).map((d) => `<li>${esc(d)}</li>`).join("")}</ul>
                <strong>Recommended Steps:</strong><ul>${(a.recommended_procedural_steps || []).map((p) => `<li>${esc(p)}</li>`).join("")}</ul>
                <strong>Preparation Checklist:</strong><ul>${(a.next_hearing_checklist || []).map((chk) => `<li>☑ ${esc(chk)}</li>`).join("")}</ul>
              </div>
            </div>
            <div class="notice-box" style="margin-top:12px;">${esc(a.disclaimer)}</div>`;
        } else {
          body.innerHTML = `
            <div class="notice-box info" style="margin-bottom:12px;">
              <strong>Provenance:</strong> Source: ${esc(c.retrieval_source || "Not yet synced")} |
              Last Retrieved: ${esc(c.retrieved_at || "Never")}
            </div>
            <button class="btn btn-gold" id="sync-court-now">🔄 Check Authorized Court Sources Now</button>
            <div id="sync-court-out" style="margin-top:12px;">
              ${data.retrieved_payload ? `<pre style="background:#f8fafc;padding:12px;border-radius:8px;overflow:auto;font-size:12px;">${esc(JSON.stringify(data.retrieved_payload, null, 2))}</pre>` : ""}
            </div>`;
          document.getElementById("sync-court-now").onclick = async () => {
            const res = await NyayAPI.post("/api/cases/retrieve-court-info", {
              cnr_number: c.cnr_number,
              case_number: c.case_number,
              court_name: c.court_name,
              case_id: c.id,
            });
            toast(`Retrieval status: ${res.status}`);
            await load();
          };
        }
      }
      renderTab();
    }
    await load();
  }

  return { renderAuth, renderDashboard, renderCasesList, renderAddEditCase, renderCaseDetail };
})();

```

## `frontend/js/views_practice.js`
```javascript
/**
 * Practice Management Views: Clients, Court Calendar, Document Management, Tasks & Reminders
 */
window.NyayViewsPractice = (() => {
  const { esc, renderMarkdownLite, statusBadge, toast, openModal, closeModal, renderPreviewModal } = window.NyayUI;

  // ==================== CLIENTS ====================
  async function renderClients(el, navigate) {
    el.innerHTML = `<div class="card">Loading clients...</div>`;
    let selectedClientId = null;

    async function load(q = "") {
      const clients = await NyayAPI.get(`/api/clients?search=${encodeURIComponent(q)}`);
      el.innerHTML = `
        <div class="grid grid-2" style="grid-template-columns:1.1fr 1fr;">
          <div class="card">
            <div class="card-header">
              <div>
                <h2 style="margin:0;">Clients Directory</h2>
                <div style="font-size:12px;color:#52627a;">Sensitive IDs &amp; notes encrypted at rest (Fernet AES)</div>
              </div>
              <button class="btn btn-gold btn-sm" id="new-client-btn">+ Add Client</button>
            </div>
            <div style="display:flex;gap:8px;margin-bottom:12px;">
              <input class="input" id="client-search-in" value="${esc(q)}" placeholder="Search client name, phone, or email..." />
              <button class="btn btn-primary btn-sm" id="client-search-btn">Search</button>
            </div>
            <div class="table-wrap">
              <table>
                <thead><tr><th>Client</th><th>Cases</th><th>Fee Status</th><th>Action</th></tr></thead>
                <tbody>
                  ${clients
                    .map(
                      (cl) => `
                    <tr>
                      <td><strong>${esc(cl.full_name)}</strong><br/><span style="font-size:12px;color:#52627a;">${esc(cl.mobile)} • ID: ${esc(cl.id_number || "—")}</span></td>
                      <td><span class="badge badge-navy">${cl.case_count}</span></td>
                      <td>
                        <div style="font-size:12px;">Paid: ₹${cl.fee_paid.toLocaleString("en-IN")}</div>
                        <div style="font-size:12px;color:${cl.outstanding_fee > 0 ? "#b91c1c" : "#0f766e"};">Due: ₹${cl.outstanding_fee.toLocaleString("en-IN")}</div>
                      </td>
                      <td><button class="btn btn-outline btn-sm" data-open-client="${cl.id}">View</button></td>
                    </tr>`
                    )
                    .join("")}
                </tbody>
              </table>
            </div>
          </div>

          <div class="card" id="client-detail-pane">
            <div style="color:#52627a;padding:30px;text-align:center;">Select a client to inspect encrypted details, associated cases, meetings, and fee balance.</div>
          </div>
        </div>`;

      document.getElementById("client-search-btn").onclick = () => load(document.getElementById("client-search-in").value);
      document.getElementById("new-client-btn").onclick = () => openClientModal(null, () => load());
      el.querySelectorAll("[data-open-client]").forEach((b) => {
        b.onclick = () => openClientDetail(b.dataset.openClient);
      });
      if (selectedClientId) openClientDetail(selectedClientId);
    }

    async function openClientDetail(id) {
      selectedClientId = id;
      const pane = document.getElementById("client-detail-pane");
      if (!pane) return;
      const data = await NyayAPI.get(`/api/clients/${id}`);
      const cl = data.client;
      pane.innerHTML = `
        <div class="card-header">
          <h3 style="margin:0;">${esc(cl.full_name)}</h3>
          <button class="btn btn-outline btn-sm" id="edit-cl-btn">✎ Edit Client</button>
        </div>
        <div style="font-size:13px;display:grid;gap:6px;">
          <div><strong>Mobile:</strong> ${esc(cl.mobile)} | <strong>Email:</strong> ${esc(cl.email || "—")}</div>
          <div><strong>Address:</strong> ${esc(cl.address || "—")}</div>
          <div><strong>ID (${esc(cl.id_type || "ID")}):</strong> <code>${esc(cl.id_number || "Not provided")}</code> <span class="badge badge-success">Encrypted</span></div>
          <div><strong>Fee Summary:</strong> Agreed ₹${cl.total_fee_agreed.toLocaleString("en-IN")} | Paid ₹${cl.fee_paid.toLocaleString("en-IN")} | <strong style="color:#b91c1c;">Outstanding ₹${cl.outstanding_fee.toLocaleString("en-IN")}</strong></div>
          <div><strong>Payment Notes:</strong> ${esc(cl.payment_notes || "—")}</div>
          <div><strong>Confidential Notes:</strong> ${esc(cl.notes || "—")}</div>
        </div>
        <h4 style="margin-top:14px;">Associated Cases (${data.cases.length})</h4>
        ${data.cases.map((c) => `<div style="padding:6px 0;border-bottom:1px solid #edf1f7;cursor:pointer;" data-jump-case="${c.id}"><strong>${esc(c.case_number)}</strong> — ${esc(c.case_title)} ${statusBadge(c.case_status)}</div>`).join("") || "<div style='color:#52627a;'>No cases linked yet.</div>"}
        <h4 style="margin-top:14px;">Meeting History</h4>
        <form id="add-meeting-form" style="display:flex;gap:6px;margin-bottom:8px;flex-wrap:wrap;">
          <input class="input" type="date" name="meeting_date" required style="width:140px;" />
          <input class="input" name="summary" placeholder="Meeting summary..." required style="flex:1;" />
          <button class="btn btn-primary btn-sm" type="submit">+ Log</button>
        </form>
        ${data.meetings.map((m) => `<div style="padding:6px 0;font-size:12.5px;border-bottom:1px solid #edf1f7;"><strong>${esc(m.meeting_date)}:</strong> ${esc(m.summary)}</div>`).join("")}`;

      document.getElementById("edit-cl-btn").onclick = () => openClientModal(cl, () => load());
      pane.querySelectorAll("[data-jump-case]").forEach((x) => {
        x.onclick = () => navigate("case-detail", { caseId: x.dataset.jumpCase });
      });
      document.getElementById("add-meeting-form").onsubmit = async (e) => {
        e.preventDefault();
        const fd = new FormData(e.target);
        await NyayAPI.post(`/api/clients/${cl.id}/meetings`, Object.fromEntries(fd.entries()));
        toast("Meeting logged.");
        openClientDetail(cl.id);
      };
    }

    function openClientModal(existing, onDone) {
      openModal(
        existing ? "Edit Client" : "Add New Client",
        `<form id="client-modal-form" class="form-grid">
          <div class="form-group"><label>Full Name *</label><input class="input" name="full_name" value="${esc(existing?.full_name || "")}" required /></div>
          <div class="form-group"><label>Mobile *</label><input class="input" name="mobile" value="${esc(existing?.mobile || "")}" required /></div>
          <div class="form-group"><label>Email</label><input class="input" type="email" name="email" value="${esc(existing?.email || "")}" /></div>
          <div class="form-group"><label>ID Type (PAN/Aadhaar/Passport)</label><input class="input" name="id_type" value="${esc(existing?.id_type || "PAN")}" /></div>
          <div class="form-group"><label>ID Number (Encrypted at Rest)</label><input class="input" name="id_number" value="${esc(existing?.id_number || "")}" /></div>
          <div class="form-group"><label>Address</label><input class="input" name="address" value="${esc(existing?.address || "")}" /></div>
          <div class="form-group"><label>Total Fee Agreed (₹)</label><input class="input" type="number" step="0.01" name="total_fee_agreed" value="${existing?.total_fee_agreed ?? 0}" /></div>
          <div class="form-group"><label>Fee Paid (₹)</label><input class="input" type="number" step="0.01" name="fee_paid" value="${existing?.fee_paid ?? 0}" /></div>
          <div class="form-group full"><label>Payment Notes</label><input class="input" name="payment_notes" value="${esc(existing?.payment_notes || "")}" /></div>
          <div class="form-group full"><label>Confidential Notes (Encrypted)</label><textarea name="notes" rows="3">${esc(existing?.notes || "")}</textarea></div>
          <div class="form-group full"><button class="btn btn-primary" type="submit">Save Client</button></div>
        </form>`
      );
      document.getElementById("client-modal-form").onsubmit = async (e) => {
        e.preventDefault();
        const fd = new FormData(e.target);
        const payload = Object.fromEntries(fd.entries());
        payload.total_fee_agreed = parseFloat(payload.total_fee_agreed || "0");
        payload.fee_paid = parseFloat(payload.fee_paid || "0");
        if (existing) await NyayAPI.put(`/api/clients/${existing.id}`, payload);
        else await NyayAPI.post("/api/clients", payload);
        closeModal();
        toast("Client saved securely.");
        onDone();
      };
    }

    await load();
  }

  // ==================== COURT CALENDAR ====================
  async function renderCalendar(el, navigate) {
    let viewMode = "month"; // month | week | day
    const now = new Date();
    let curYear = now.getFullYear();
    let curMonth = now.getMonth(); // 0-indexed

    async function load() {
      const [events, cases] = await Promise.all([NyayAPI.get("/api/calendar/events"), NyayAPI.get("/api/cases")]);
      const monthNames = ["January","February","March","April","May","June","July","August","September","October","November","December"];
      const todayIso = new Date().toISOString().slice(0, 10);

      let calendarHtml = "";
      if (viewMode === "month") {
        const firstDay = new Date(curYear, curMonth, 1).getDay();
        const daysInMonth = new Date(curYear, curMonth + 1, 0).getDate();
        const cells = [];
        for (let i = 0; i < firstDay; i++) cells.push(`<div class="cal-cell empty"></div>`);
        for (let d = 1; d <= daysInMonth; d++) {
          const iso = `${curYear}-${String(curMonth + 1).padStart(2, "0")}-${String(d).padStart(2, "0")}`;
          const dayEvs = events.filter((ev) => ev.hearing_date === iso);
          cells.push(`
            <div class="cal-cell ${iso === todayIso ? "today" : ""}">
              <div style="font-weight:700;color:#0b1528;">${d}</div>
              ${dayEvs.map((ev) => `<div class="cal-ev" title="${esc(ev.title)}" data-ev-case="${ev.case_id || ""}">${esc(ev.case_number || ev.title)}</div>`).join("")}
            </div>`);
        }
        calendarHtml = `
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;">
            <button class="btn btn-outline btn-sm" id="cal-prev">◀ Prev</button>
            <strong>${monthNames[curMonth]} ${curYear}</strong>
            <button class="btn btn-outline btn-sm" id="cal-next">Next ▶</button>
          </div>
          <div class="cal-grid">
            ${["Sun","Mon","Tue","Wed","Thu","Fri","Sat"].map((w) => `<div class="cal-day-head">${w}</div>`).join("")}
            ${cells.join("")}
          </div>`;
      } else {
        const filtered = viewMode === "day"
          ? events.filter((ev) => ev.hearing_date === todayIso)
          : events.filter((ev) => {
              const diff = (new Date(ev.hearing_date) - new Date(todayIso)) / 86400000;
              return diff >= -1 && diff <= 7;
            });
        calendarHtml = `
          <table>
            <thead><tr><th>Date &amp; Time</th><th>Event</th><th>Court / Location</th><th>Google Calendar</th></tr></thead>
            <tbody>
              ${filtered.map((ev) => `
                <tr>
                  <td><strong>${esc(ev.hearing_date)}</strong><br/><span style="font-size:11.5px;">${esc(ev.hearing_time || "")}</span></td>
                  <td><span class="badge badge-navy">${esc(ev.event_type)}</span> <strong>${esc(ev.title)}</strong><br/><span style="font-size:12px;color:#52627a;">${esc(ev.purpose || "")}</span></td>
                  <td>${esc(ev.court_room || "—")}</td>
                  <td><a class="btn btn-outline btn-sm" href="${esc(ev.google_calendar_url)}" target="_blank" rel="noopener">+ Google Cal</a></td>
                </tr>`).join("") || `<tr><td colspan="4" style="text-align:center;color:#52627a;">No events in this ${viewMode} view.</td></tr>`}
            </tbody>
          </table>`;
      }

      el.innerHTML = `
        <div class="card" style="margin-bottom:16px;">
          <div class="card-header">
            <div>
              <h2 style="margin:0;">Court Calendar &amp; Schedule</h2>
              <div style="font-size:12px;color:#52627a;">Automated 7, 3, 1 &amp; 0-day reminders • ICS &amp; Google Calendar sync</div>
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap;">
              <div class="tabs" style="margin:0;border:none;">
                <button class="tab-btn ${viewMode === "month" ? "active" : ""}" data-cal-view="month">Monthly</button>
                <button class="tab-btn ${viewMode === "week" ? "active" : ""}" data-cal-view="week">Weekly</button>
                <button class="tab-btn ${viewMode === "day" ? "active" : ""}" data-cal-view="day">Daily</button>
              </div>
              <a class="btn btn-outline btn-sm" href="${NyayAPI.authedUrl("/api/calendar/export.ics")}">📅 Export .ICS</a>
              <button class="btn btn-gold btn-sm" id="cal-add-btn">+ Add Hearing / Event</button>
            </div>
          </div>
          ${calendarHtml}
        </div>
        <div class="card">
          <div class="card-header"><h3 style="margin:0;">All Upcoming Hearings &amp; Deadlines</h3></div>
          <div class="table-wrap">
            <table>
              <thead><tr><th>Date</th><th>Case / Event</th><th>Type</th><th>Court Room</th><th>Sync</th></tr></thead>
              <tbody>
                ${events.map((ev) => `
                  <tr>
                    <td><strong>${esc(ev.hearing_date)}</strong> ${ev.hearing_time ? "• " + esc(ev.hearing_time) : ""}</td>
                    <td><strong>${esc(ev.title)}</strong>${ev.case_number ? ` <span class="badge badge-gold">${esc(ev.case_number)}</span>` : ""}</td>
                    <td>${esc(ev.event_type)}</td>
                    <td>${esc(ev.court_room || "—")}</td>
                    <td><a href="${esc(ev.google_calendar_url)}" target="_blank" rel="noopener">Add to Google Cal ↗</a></td>
                  </tr>`).join("")}
              </tbody>
            </table>
          </div>
        </div>`;

      el.querySelectorAll("[data-cal-view]").forEach((b) => {
        b.onclick = () => { viewMode = b.dataset.calView; load(); };
      });
      if (document.getElementById("cal-prev")) {
        document.getElementById("cal-prev").onclick = () => { curMonth--; if (curMonth < 0) { curMonth = 11; curYear--; } load(); };
        document.getElementById("cal-next").onclick = () => { curMonth++; if (curMonth > 11) { curMonth = 0; curYear++; } load(); };
      }
      el.querySelectorAll("[data-ev-case]").forEach((node) => {
        if (node.dataset.evCase) node.onclick = () => navigate("case-detail", { caseId: node.dataset.evCase });
      });
      document.getElementById("cal-add-btn").onclick = () => {
        openModal(
          "Add Court Hearing / Deadline / Meeting",
          `<form id="cal-ev-form" class="form-grid">
            <div class="form-group"><label>Event Type</label>
              <select name="event_type"><option value="court_hearing">Court Hearing</option><option value="filing_deadline">Filing Deadline</option><option value="client_meeting">Client Meeting</option><option value="personal_task">Personal Task</option></select>
            </div>
            <div class="form-group"><label>Link Case (Optional)</label>
              <select name="case_id"><option value="">-- General / No Case --</option>${cases.map((c) => `<option value="${c.id}">${esc(c.case_number)} — ${esc(c.case_title)}</option>`).join("")}</select>
            </div>
            <div class="form-group full"><label>Title *</label><input class="input" name="title" required /></div>
            <div class="form-group"><label>Date *</label><input class="input" type="date" name="hearing_date" required /></div>
            <div class="form-group"><label>Time</label><input class="input" name="hearing_time" placeholder="10:30 AM" /></div>
            <div class="form-group full"><label>Court Room / Location</label><input class="input" name="court_room" /></div>
            <div class="form-group full"><label>Purpose / Notes</label><textarea name="purpose" rows="2"></textarea></div>
            <div class="form-group full"><button class="btn btn-primary" type="submit">Save Event</button></div>
          </form>`
        );
        document.getElementById("cal-ev-form").onsubmit = async (e) => {
          e.preventDefault();
          const payload = Object.fromEntries(new FormData(e.target).entries());
          if (!payload.case_id) payload.case_id = null;
          await NyayAPI.post("/api/calendar/events", payload);
          closeModal();
          toast("Calendar event saved.");
          load();
        };
      };
    }
    await load();
  }

  // ==================== DOCUMENT MANAGEMENT ====================
  async function renderDocuments(el) {
    const cases = await NyayAPI.get("/api/cases");
    el.innerHTML = `
      <div class="card" style="margin-bottom:16px;">
        <div class="card-header"><h2 style="margin:0;">Upload Legal Document (OCR &amp; AI Summarization)</h2></div>
        <form id="doc-upload-form" class="form-grid">
          <div class="form-group"><label>Select Document (PDF, DOCX, TXT, Image) *</label><input class="input" type="file" name="file" required /></div>
          <div class="form-group"><label>Category</label>
            <select name="category">
              <option>FIR Document</option><option>Court Order</option><option>Notice</option>
              <option>Petition</option><option>Written Statement</option><option>Evidence</option>
              <option>Judgment</option><option>Other</option>
            </select>
          </div>
          <div class="form-group"><label>Associate with Case</label>
            <select name="case_id"><option value="">-- Unassigned --</option>${cases.map((c) => `<option value="${c.id}">${esc(c.case_number)} — ${esc(c.case_title)}</option>`).join("")}</select>
          </div>
          <div class="form-group"><label>Document Notes</label><input class="input" name="notes" placeholder="Index ref / chamber remarks" /></div>
          <div class="form-group full"><button class="btn btn-gold" type="submit">⬆ Upload, Extract Entities &amp; Summarize</button></div>
        </form>
      </div>
      <div class="card">
        <div class="card-header">
          <h3 style="margin:0;">Centralized Document Repository</h3>
          <div style="display:flex;gap:8px;">
            <input class="input" id="doc-search-q" placeholder="Search filename, OCR text, sections..." style="width:240px;" />
            <button class="btn btn-primary btn-sm" id="doc-search-btn">Search</button>
          </div>
        </div>
        <div class="table-wrap" id="docs-table-wrap">Loading...</div>
      </div>`;

    async function loadDocs() {
      const q = document.getElementById("doc-search-q").value;
      const docs = await NyayAPI.get(`/api/documents?search=${encodeURIComponent(q)}`);
      const wrap = document.getElementById("docs-table-wrap");
      if (!docs.length) {
        wrap.innerHTML = `<div style="padding:20px;text-align:center;color:#52627a;">No documents uploaded yet. Upload a PDF, DOCX, TXT, or Image above to test OCR &amp; AI extraction.</div>`;
        return;
      }
      wrap.innerHTML = `
        <table>
          <thead><tr><th>Document</th><th>Case</th><th>Category</th><th>AI Summary &amp; Extracted Entities</th><th>Actions</th></tr></thead>
          <tbody>
            ${docs.map((d) => `
              <tr>
                <td><strong>${esc(d.filename)}</strong><br/><span style="font-size:11.5px;color:#52627a;">${(d.file_size_bytes / 1024).toFixed(1)} KB</span></td>
                <td>${esc(d.case_number || "General")}</td>
                <td><span class="badge badge-navy">${esc(d.category)}</span></td>
                <td style="font-size:12px;max-width:380px;">${renderMarkdownLite(d.ai_summary || "")}</td>
                <td>
                  <div style="display:flex;gap:6px;">
                    <button class="btn btn-primary btn-sm" data-prev-doc="${d.id}">Preview</button>
                    <a class="btn btn-outline btn-sm" href="${NyayAPI.authedUrl(`/api/documents/${d.id}/download`)}">Download</a>
                  </div>
                </td>
              </tr>`).join("")}
          </tbody>
        </table>`;
      wrap.querySelectorAll("[data-prev-doc]").forEach((b) => {
        b.onclick = () => {
          const found = docs.find((x) => x.id === b.dataset.prevDoc);
          if (found) renderPreviewModal(found);
        };
      });
    }

    document.getElementById("doc-upload-form").onsubmit = async (e) => {
      e.preventDefault();
      try {
        await NyayAPI.post("/api/documents/upload", new FormData(e.target));
        e.target.reset();
        toast("Document uploaded & indexed.");
        await loadDocs();
      } catch (err) {
        toast(err.message, true);
      }
    };
    document.getElementById("doc-search-btn").onclick = loadDocs;
    await loadDocs();
  }

  // ==================== TASKS & REMINDERS ====================
  async function renderTasks(el) {
    const cases = await NyayAPI.get("/api/cases");
    async function load() {
      const tasks = await NyayAPI.get("/api/calendar/tasks");
      el.innerHTML = `
        <div class="card" style="margin-bottom:16px;">
          <div class="card-header"><h2 style="margin:0;">Tasks &amp; Court Reminders (7 / 3 / 1 / 0-Day Engine)</h2></div>
          <form id="task-add-form" class="form-grid">
            <div class="form-group"><label>Task Title *</label><input class="input" name="title" placeholder="File Vakalatnama / Serve Notice" required /></div>
            <div class="form-group"><label>Due Date *</label><input class="input" type="date" name="due_date" required /></div>
            <div class="form-group"><label>Priority</label><select name="priority"><option>High</option><option selected>Medium</option><option>Low</option></select></div>
            <div class="form-group"><label>Linked Case</label>
              <select name="case_id"><option value="">-- General --</option>${cases.map((c) => `<option value="${c.id}">${esc(c.case_number)}</option>`).join("")}</select>
            </div>
            <div class="form-group full"><button class="btn btn-gold" type="submit">+ Add Task / Reminder</button></div>
          </form>
        </div>
        <div class="card">
          <table>
            <thead><tr><th>Status</th><th>Task / Reminder</th><th>Case</th><th>Due Date</th><th>Priority</th><th>Action</th></tr></thead>
            <tbody>
              ${tasks.map((t) => `
                <tr>
                  <td>${t.status === "Completed" ? '<span class="badge badge-success">Done</span>' : t.is_overdue ? '<span class="badge badge-danger">Overdue</span>' : '<span class="badge badge-warning">Pending</span>'}</td>
                  <td><strong>${esc(t.title)}</strong><br/><span style="font-size:12px;color:#52627a;">${esc(t.description || "")}</span></td>
                  <td>${esc(t.case_number || "—")}</td>
                  <td>${esc(t.due_date)}</td>
                  <td>${esc(t.priority)}</td>
                  <td><button class="btn btn-outline btn-sm" data-toggle-task="${t.id}">${t.status === "Completed" ? "Reopen" : "Mark Done"}</button></td>
                </tr>`).join("")}
            </tbody>
          </table>
        </div>`;

      document.getElementById("task-add-form").onsubmit = async (e) => {
        e.preventDefault();
        const payload = Object.fromEntries(new FormData(e.target).entries());
        if (!payload.case_id) payload.case_id = null;
        await NyayAPI.post("/api/calendar/tasks", payload);
        toast("Task added.");
        load();
      };
      el.querySelectorAll("[data-toggle-task]").forEach((b) => {
        b.onclick = async () => {
          await NyayAPI.patch(`/api/calendar/tasks/${b.dataset.toggleTask}/toggle`, {});
          load();
        };
      });
    }
    await load();
  }

  return { renderClients, renderCalendar, renderDocuments, renderTasks };
})();

```

## `README.md`
````markdown
# NyayAI – Smart Legal Assistant

AI-Powered Advocate Case Management, Legal Research, Court Calendar & Drafting Platform built specifically for Indian Advocates and Law Firms.

## Key Modules
1. **Authentication & Security**: Individual Advocate & Law Firm workspaces, RBAC (`advocate`, `associate`, `clerk`, `admin`), PBKDF2-SHA256 passwords, signed JWT with automatic session expiry & revocation, Email/Mobile OTP verification, Forgot/Reset Password, Fernet AES encryption for sensitive client identifiers, audit logging, and DPDP Act 2023 backup/consent controls.
2. **Main Dashboard**: Real-time KPIs (active, pending, disposed, clients, today's & upcoming hearings, overdue tasks, notifications) and SVG charts (Cases by Court, Status, Monthly Activity, Upcoming Schedule).
3. **Case Management & Detailed Dossier**: Complete 20-field case intake, case-wise document uploads, hearing history, AI analysis versions, and court retrieval provenance.
4. **Authorized Court Retrieval**: 16-character Indian CNR parser + authorized eCourts/India Kanoon API hooks. **Never bypasses CAPTCHAs or portal security**; falls back honestly to manual entry, document upload, or clearly marked `[SAMPLE DEMO]` records.
5. **AI Legal Assistant & Case Analysis**: Case-context RAG distinguishing **Verified Law**, **Legal Interpretation**, and **Suggested Strategy**. Supports OpenAI/Gemini APIs (with zero external training safeguards) or runs out-of-the-box in **Local Verified Indian Legal RAG** mode without fabricating citations.
6. **Indian Legal Research Engine**: Constitution, BNS, BNSS, BSA, IPC, CrPC, CPC, Evidence Act, Contract Act, Specific Relief Act, TPA, NI Act 138, Arbitration Act, Family Laws, and DPDP Act 2023 — clearly marking **Current Law** vs **Repealed/Transitional** with side-by-side crosswalks.
7. **Court Calendar & 7/3/1/0-Day Reminders**: Monthly, Weekly, Daily views, automatic reminders 7, 3, 1, and 0 days before hearings, `.ics` export, and Google Calendar links.
8. **Document Management & OCR**: Secure workspace-isolated uploads (PDF, DOCX, TXT, Images), text/OCR extraction, legal entity extraction (CNRs, dates, sections), AI summarization, and in-app preview.
9. **AI Legal Document Generator**: 15 Indian legal templates populated from case data, editable, requiring explicit Advocate Approval (never auto-filed), with **DOCX** and **PDF** export.

## Quick Start (Local Development)

```bash
cd nyayai
pip install -r requirements.txt
python run.py
```

Open `http://127.0.0.1:8000` in your browser.

### Demo Accounts (`[SAMPLE DEMO]`)
- **Primary Chamber:** `advocate@nyayai.in` / `NyayAI@2026`
- **Associate Account:** `associate@nyayai.in` / `NyayAI@2026`
- **Isolated Chamber 2 (Isolation Test):** `advocate2@nyayai.in` / `NyayAI@2026`

## Production PostgreSQL + pgvector & External APIs
1. Copy `.env.example` to `.env`.
2. Provision PostgreSQL with `pgvector` and apply `schema.sql`.
3. Set `DATABASE_URL=postgresql+psycopg://user:pass@host:5432/nyayai_db`.
4. Optionally configure `OPENAI_API_KEY` or `GEMINI_API_KEY`, `ECOURTS_API_KEY`, and `INDIA_KANOON_API_TOKEN`.

## Run Automated Tests
```bash
pytest -v
```

````

## `requirements.txt`
```text
fastapi>=0.115.0
uvicorn>=0.32.0
sqlalchemy>=2.0.35
pydantic>=2.9.0
python-multipart>=0.0.12
python-docx>=1.1.2
reportlab>=4.2.5
pypdf>=5.0.0
cryptography>=43.0.0
httpx>=0.27.2
pytest>=8.3.0

```

## `run.py`
```python
"""Run NyayAI – Smart Legal Assistant locally using Uvicorn."""

import os
import uvicorn

if __name__ == "__main__":
    host = os.getenv("APP_HOST", "127.0.0.1")
    port = int(os.getenv("APP_PORT", "8000"))
    uvicorn.run("backend.main:app", host=host, port=port, reload=False)

```

## `schema.sql`
```sql
-- =============================================================================
-- NyayAI – Smart Legal Assistant
-- Production PostgreSQL + pgvector Relational Database Schema
-- Designed for multi-tenant advocate/law-firm workspace isolation & DPDP 2023
-- =============================================================================

CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pgcrypto";
CREATE EXTENSION IF NOT EXISTS "vector"; -- pgvector for RAG embeddings

-- 1. Workspaces (Individual Advocate Chamber or Law Firm)
CREATE TABLE workspaces (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    name            VARCHAR(200) NOT NULL,
    workspace_type  VARCHAR(30) NOT NULL CHECK (workspace_type IN ('individual', 'law_firm')),
    firm_reg_number VARCHAR(100),
    bar_council_id  VARCHAR(100),
    primary_court   VARCHAR(200),
    address         TEXT,
    dpdp_consent_at TIMESTAMPTZ,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. Users & RBAC (Advocate, Associate, Clerk, Admin)
CREATE TABLE users (
    id                  UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    workspace_id        UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    full_name           VARCHAR(150) NOT NULL,
    email               VARCHAR(200) NOT NULL UNIQUE,
    mobile              VARCHAR(20) NOT NULL,
    password_hash       TEXT NOT NULL,
    role                VARCHAR(20) NOT NULL CHECK (role IN ('advocate', 'associate', 'clerk', 'admin')),
    bar_enrolment_no    VARCHAR(100),
    specialization      VARCHAR(200),
    courts_practiced    TEXT,
    email_verified      BOOLEAN NOT NULL DEFAULT FALSE,
    mobile_verified     BOOLEAN NOT NULL DEFAULT FALSE,
    is_active           BOOLEAN NOT NULL DEFAULT TRUE,
    last_login_at       TIMESTAMPTZ,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 3. Verification Tokens (Email/Mobile OTP & Password Reset)
CREATE TABLE verification_tokens (
    id          UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id     UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    purpose     VARCHAR(30) NOT NULL CHECK (purpose IN ('email_verify', 'mobile_verify', 'password_reset')),
    token_hash  TEXT NOT NULL,
    expires_at  TIMESTAMPTZ NOT NULL,
    used_at     TIMESTAMPTZ,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 4. Clients (Sensitive IDs & Notes encrypted at application layer)
CREATE TABLE clients (
    id                      UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    workspace_id            UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    full_name               VARCHAR(200) NOT NULL,
    mobile                  VARCHAR(25) NOT NULL,
    email                   VARCHAR(200),
    address                 TEXT,
    encrypted_id_details    TEXT, -- Fernet AES-encrypted PAN/Aadhaar/ID reference
    id_type                 VARCHAR(50),
    encrypted_notes         TEXT, -- Fernet AES-encrypted confidential client notes
    total_fee_agreed        NUMERIC(12, 2) NOT NULL DEFAULT 0,
    fee_paid                NUMERIC(12, 2) NOT NULL DEFAULT 0,
    dpdp_consent_obtained   BOOLEAN NOT NULL DEFAULT TRUE,
    created_by              UUID REFERENCES users(id),
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE client_meetings (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    workspace_id    UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    client_id       UUID NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
    meeting_date    TIMESTAMPTZ NOT NULL,
    summary         TEXT NOT NULL,
    action_items    TEXT,
    created_by      UUID REFERENCES users(id),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 5. Cases
CREATE TABLE cases (
    id                      UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    workspace_id            UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    client_id               UUID REFERENCES clients(id) ON DELETE SET NULL,
    case_title              VARCHAR(300) NOT NULL,
    case_number             VARCHAR(100) NOT NULL,
    cnr_number              VARCHAR(32),
    case_type               VARCHAR(100) NOT NULL,
    court_name              VARCHAR(250) NOT NULL,
    court_location          VARCHAR(200),
    judge_name              VARCHAR(150),
    petitioner_name         VARCHAR(250) NOT NULL,
    respondent_name         VARCHAR(250) NOT NULL,
    client_name             VARCHAR(200) NOT NULL,
    opposite_party_name     VARCHAR(250),
    advocate_name           VARCHAR(200) NOT NULL,
    filing_date             DATE,
    next_hearing_date       DATE,
    previous_hearing_date   DATE,
    case_status             VARCHAR(60) NOT NULL DEFAULT 'Pending',
    case_category           VARCHAR(100) NOT NULL,
    relevant_sections       TEXT,
    case_description        TEXT,
    important_notes         TEXT,
    retrieval_source        VARCHAR(200),
    retrieved_at            TIMESTAMPTZ,
    is_sample_demo          BOOLEAN NOT NULL DEFAULT FALSE,
    created_by              UUID REFERENCES users(id),
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 6. Case Hearing History & Calendar Events
CREATE TABLE hearings (
    id                  UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    workspace_id        UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    case_id             UUID REFERENCES cases(id) ON DELETE CASCADE,
    event_type          VARCHAR(40) NOT NULL DEFAULT 'court_hearing',
    title               VARCHAR(250) NOT NULL,
    hearing_date        DATE NOT NULL,
    hearing_time        VARCHAR(20),
    court_room          VARCHAR(120),
    purpose             TEXT,
    outcome_notes       TEXT,
    source              VARCHAR(120) DEFAULT 'Manual Entry',
    is_completed        BOOLEAN NOT NULL DEFAULT FALSE,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 7. Tasks & Reminders (7/3/1/0 day court reminders + personal tasks)
CREATE TABLE tasks_reminders (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    workspace_id    UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    case_id         UUID REFERENCES cases(id) ON DELETE CASCADE,
    hearing_id      UUID REFERENCES hearings(id) ON DELETE CASCADE,
    title           VARCHAR(250) NOT NULL,
    description     TEXT,
    due_date        DATE NOT NULL,
    priority        VARCHAR(20) NOT NULL DEFAULT 'Medium',
    reminder_offset INTEGER, -- 7, 3, 1, or 0 days before hearing
    status          VARCHAR(20) NOT NULL DEFAULT 'Pending',
    assigned_to     UUID REFERENCES users(id),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 8. Legal Documents & RAG Embeddings
CREATE TABLE documents (
    id                  UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    workspace_id        UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    case_id             UUID REFERENCES cases(id) ON DELETE CASCADE,
    client_id           UUID REFERENCES clients(id) ON DELETE SET NULL,
    filename            VARCHAR(255) NOT NULL,
    stored_path         TEXT NOT NULL,
    mime_type           VARCHAR(120),
    file_size_bytes     BIGINT NOT NULL DEFAULT 0,
    sha256_checksum     VARCHAR(64),
    category            VARCHAR(80) NOT NULL,
    notes               TEXT,
    extracted_text      TEXT,
    extracted_entities  JSONB,
    ai_summary          TEXT,
    uploaded_by         UUID REFERENCES users(id),
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE document_chunks (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    workspace_id    UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    document_id     UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    case_id         UUID REFERENCES cases(id) ON DELETE CASCADE,
    chunk_index     INTEGER NOT NULL,
    chunk_text      TEXT NOT NULL,
    embedding       VECTOR(1536) -- pgvector embedding for semantic RAG
);

-- 9. AI Case Analyses & Conversations
CREATE TABLE case_analyses (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    workspace_id    UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    case_id         UUID NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    version_no      INTEGER NOT NULL DEFAULT 1,
    provider_mode   VARCHAR(80) NOT NULL,
    analysis_json   JSONB NOT NULL,
    created_by      UUID REFERENCES users(id),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE ai_conversations (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    workspace_id    UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    case_id         UUID REFERENCES cases(id) ON DELETE SET NULL,
    user_id         UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role            VARCHAR(20) NOT NULL CHECK (role IN ('user', 'assistant')),
    message_text    TEXT NOT NULL,
    structured_json JSONB,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 10. Legal Drafts
CREATE TABLE legal_drafts (
    id                  UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    workspace_id        UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    case_id             UUID REFERENCES cases(id) ON DELETE SET NULL,
    template_type       VARCHAR(100) NOT NULL,
    title               VARCHAR(250) NOT NULL,
    content_markdown    TEXT NOT NULL,
    status              VARCHAR(40) NOT NULL DEFAULT 'draft_pending_review',
    approved_by         UUID REFERENCES users(id),
    approved_at         TIMESTAMPTZ,
    created_by          UUID REFERENCES users(id),
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 11. Notifications & Audit Logs
CREATE TABLE notifications (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    workspace_id    UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    user_id         UUID REFERENCES users(id) ON DELETE CASCADE,
    case_id         UUID REFERENCES cases(id) ON DELETE CASCADE,
    category        VARCHAR(60) NOT NULL,
    title           VARCHAR(250) NOT NULL,
    message         TEXT NOT NULL,
    is_read         BOOLEAN NOT NULL DEFAULT FALSE,
    channel         VARCHAR(30) NOT NULL DEFAULT 'in_app',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE audit_logs (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    workspace_id    UUID REFERENCES workspaces(id) ON DELETE SET NULL,
    user_id         UUID REFERENCES users(id) ON DELETE SET NULL,
    action          VARCHAR(100) NOT NULL,
    resource_type   VARCHAR(80) NOT NULL,
    resource_id     VARCHAR(100),
    details         TEXT,
    ip_address      VARCHAR(60),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_cases_workspace ON cases(workspace_id);
CREATE INDEX idx_cases_cnr ON cases(workspace_id, cnr_number);
CREATE INDEX idx_clients_workspace ON clients(workspace_id);
CREATE INDEX idx_documents_workspace_case ON documents(workspace_id, case_id);
CREATE INDEX idx_hearings_workspace_date ON hearings(workspace_id, hearing_date);
CREATE INDEX idx_audit_workspace_time ON audit_logs(workspace_id, created_at DESC);

```

## `tests/test_nyayai_api.py`
```python
"""Comprehensive end-to-end API test suite for NyayAI – Smart Legal Assistant."""

from __future__ import annotations

import asyncio
import os
import sys
from datetime import date, timedelta
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# Use an isolated temporary test database per test run
TEST_DB = ROOT / "test_nyayai_suite.db"
if TEST_DB.exists():
    TEST_DB.unlink()
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB.as_posix()}"

from backend.database import engine  # noqa: E402
from backend.main import app  # noqa: E402


class SyncASGIClient:
    """Synchronous wrapper over httpx.AsyncClient + ASGITransport with ASGI lifespan."""

    def __init__(self, asgi_app):
        self.app = asgi_app
        self.loop = asyncio.new_event_loop()
        self._lifespan_cm = None
        self._client = None

    def __enter__(self):
        async def _startup():
            self._lifespan_cm = self.app.router.lifespan_context(self.app)
            await self._lifespan_cm.__aenter__()
            self._client = httpx.AsyncClient(
                transport=httpx.ASGITransport(app=self.app),
                base_url="http://testserver",
            )

        self.loop.run_until_complete(_startup())
        return self

    def __exit__(self, exc_type, exc, tb):
        async def _shutdown():
            if self._client is not None:
                await self._client.aclose()
            if self._lifespan_cm is not None:
                await self._lifespan_cm.__aexit__(exc_type, exc, tb)

        self.loop.run_until_complete(_shutdown())
        self.loop.close()

    def get(self, url: str, **kwargs):
        return self.loop.run_until_complete(self._client.get(url, **kwargs))

    def post(self, url: str, **kwargs):
        return self.loop.run_until_complete(self._client.post(url, **kwargs))

    def put(self, url: str, **kwargs):
        return self.loop.run_until_complete(self._client.put(url, **kwargs))

    def patch(self, url: str, **kwargs):
        return self.loop.run_until_complete(self._client.patch(url, **kwargs))

    def delete(self, url: str, **kwargs):
        return self.loop.run_until_complete(self._client.delete(url, **kwargs))


@pytest.fixture(scope="module")
def client():
    with SyncASGIClient(app) as c:
        yield c
    engine.dispose()
    if TEST_DB.exists():
        TEST_DB.unlink(missing_ok=True)


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_health_and_spa(client: SyncASGIClient):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"

    spa = client.get("/")
    assert spa.status_code == 200
    assert "NyayAI" in spa.text


def test_auth_lifecycle_and_workspace_isolation(client: SyncASGIClient):
    # Login as seeded primary advocate
    r1 = client.post("/api/auth/login", json={"email": "advocate@nyayai.in", "password": "NyayAI@2026"})
    assert r1.status_code == 200
    tok1 = r1.json()["access_token"]

    # Login as isolated chamber 2 advocate
    r2 = client.post("/api/auth/login", json={"email": "advocate2@nyayai.in", "password": "NyayAI@2026"})
    assert r2.status_code == 200
    tok2 = r2.json()["access_token"]

    cases1 = client.get("/api/cases", headers=_auth_header(tok1)).json()
    cases2 = client.get("/api/cases", headers=_auth_header(tok2)).json()
    assert len(cases1) >= 4
    assert len(cases2) == 1
    assert cases2[0]["case_number"] == "ARB.P. 77/2026"

    # Advocate 2 MUST NOT access Advocate 1's confidential case
    forbidden = client.get(f"/api/cases/{cases1[0]['id']}", headers=_auth_header(tok2))
    assert forbidden.status_code == 404

    # Register new advocate + verify OTP + forgot/reset password + logout
    reg = client.post(
        "/api/auth/register",
        json={
            "full_name": "Adv. Meera Krishnan",
            "email": "meera@kerala-law.in",
            "mobile": "+91-9447001122",
            "password": "StrongPassword@1",
            "workspace_name": "Krishnan Law Office",
            "workspace_type": "individual",
            "role": "advocate",
            "bar_enrolment_no": "K/1122/2019",
            "dpdp_consent": True,
        },
    )
    assert reg.status_code == 201
    reg_data = reg.json()
    m_tok = reg_data["access_token"]
    email_otp = reg_data["dev_otp_preview"]["email_otp"]

    v = client.post(
        "/api/auth/verify-otp",
        headers=_auth_header(m_tok),
        json={"purpose": "email_verify", "otp_code": email_otp},
    )
    assert v.status_code == 200
    assert v.json()["user"]["email_verified"] is True

    # Logout invalidates token
    lo = client.post("/api/auth/logout", headers=_auth_header(m_tok))
    assert lo.status_code == 200
    me_after = client.get("/api/auth/me", headers=_auth_header(m_tok))
    assert me_after.status_code == 401

    # Forgot & Reset Password flow
    fp = client.post("/api/auth/forgot-password", json={"email": "meera@kerala-law.in"})
    assert fp.status_code == 200
    reset_otp = fp.json()["dev_otp_preview"]
    rp = client.post(
        "/api/auth/reset-password",
        json={"email": "meera@kerala-law.in", "otp_code": reset_otp, "new_password": "NewStrongPassword@2"},
    )
    assert rp.status_code == 200
    relogin = client.post("/api/auth/login", json={"email": "meera@kerala-law.in", "password": "NewStrongPassword@2"})
    assert relogin.status_code == 200

    # DPDP Act 2023 workspace backup export
    dpdp = client.get("/api/auth/dpdp-export", headers=_auth_header(tok1))
    assert dpdp.status_code == 200
    assert "Digital Personal Data Protection Act, 2023" in dpdp.text


def test_dashboard_cases_retrieval_and_analysis(client: SyncASGIClient):
    tok = client.post("/api/auth/login", json={"email": "advocate@nyayai.in", "password": "NyayAI@2026"}).json()["access_token"]
    hdr = _auth_header(tok)

    dash = client.get("/api/dashboard", headers=hdr)
    assert dash.status_code == 200
    djson = dash.json()
    assert djson["kpis"]["total_cases"] >= 4
    assert len(djson["charts"]["cases_by_court"]) >= 1

    # CNR parsing & court retrieval (honest demo/manual disclosure, no CAPTCHA bypass)
    ret = client.post(
        "/api/cases/retrieve-court-info",
        headers=hdr,
        json={"cnr_number": "DLCT010045122025", "court_level": "district"},
    )
    assert ret.status_code == 200
    assert ret.json()["status"] == "sample_demo"
    assert ret.json()["is_sample_demo"] is True
    assert ret.json()["cnr_metadata"]["state_name"] == "Delhi"

    ret_unknown = client.post(
        "/api/cases/retrieve-court-info",
        headers=hdr,
        json={"cnr_number": "KA01020009992025", "court_level": "high_court"},
    )
    assert ret_unknown.status_code == 200
    assert ret_unknown.json()["status"] == "manual_required"

    # Create a new case + auto reminders
    next_dt = (date.today() + timedelta(days=5)).isoformat()
    created = client.post(
        "/api/cases",
        headers=hdr,
        json={
            "case_title": "Ramesh Kumar v. State of UP",
            "case_number": "CRL.M.C. 901/2026",
            "cnr_number": "UPHC010009012026",
            "case_type": "Quashing Petition",
            "court_name": "High Court of Judicature at Allahabad",
            "court_location": "Prayagraj",
            "petitioner_name": "Ramesh Kumar",
            "respondent_name": "State of Uttar Pradesh",
            "client_name": "Ramesh Kumar",
            "advocate_name": "Adv. Vikramaditya Sharma",
            "next_hearing_date": next_dt,
            "case_status": "Active",
            "case_category": "Criminal",
            "relevant_sections": "BNSS Sec 528; BNS Sec 318(4); CrPC Sec 482",
            "case_description": "Purely civil supply agreement dispute converted into criminal FIR.",
        },
    )
    assert created.status_code == 201
    cid = created.json()["id"]

    # Run AI Case Analysis & check history
    ana = client.post(f"/api/cases/{cid}/analyze", headers=hdr, json={})
    assert ana.status_code == 200
    assert ana.json()["version_no"] == 1
    assert len(ana.json()["analysis"]["strengths"]) >= 1
    assert len(ana.json()["analysis"]["next_hearing_checklist"]) >= 3


def test_clients_documents_ai_research_drafts_calendar_search(client: SyncASGIClient):
    tok = client.post("/api/auth/login", json={"email": "advocate@nyayai.in", "password": "NyayAI@2026"}).json()["access_token"]
    hdr = _auth_header(tok)

    # 1. Create Client with encrypted ID & fees
    cl = client.post(
        "/api/clients",
        headers=hdr,
        json={
            "full_name": "Surya Infrastructure Pvt. Ltd.",
            "mobile": "+91-9810998877",
            "email": "legal@suryainfra.in",
            "id_type": "PAN",
            "id_number": "AABCS1234D",
            "notes": "Sensitive arbitration valuation confidential.",
            "total_fee_agreed": 100000,
            "fee_paid": 40000,
        },
    )
    assert cl.status_code == 201
    assert cl.json()["outstanding_fee"] == 60000.0

    # List masks sensitive ID
    cl_list = client.get("/api/clients", headers=hdr).json()
    surya = next(x for x in cl_list if x["id"] == cl.json()["id"])
    assert surya["id_number"].endswith("234D")
    assert "*" in surya["id_number"]

    # 2. Upload TXT document with legal references & test extraction + preview
    cases = client.get("/api/cases", headers=hdr).json()
    case_id = cases[0]["id"]
    up = client.post(
        "/api/documents/upload",
        headers=hdr,
        data={"category": "Notice", "case_id": case_id, "notes": "Demand notice copy"},
        files={"file": ("legal_notice.txt", b"Legal Notice under Section 138 of NI Act dated 12-01-2026 CNR DLCT010045122025.", "text/plain")},
    )
    assert up.status_code == 201
    doc_json = up.json()
    assert "DLCT010045122025" in doc_json["extracted_entities"]["cnr_numbers"]
    assert client.get(f"/api/documents/{doc_json['id']}/preview", headers=hdr).status_code == 200

    # 3. AI Legal Assistant query
    ai_res = client.post(
        "/api/ai/ask",
        headers=hdr,
        json={"case_id": case_id, "question": "What should be my next legal step and what judgments support us?"},
    )
    assert ai_res.status_code == 200
    assert "structured_recommendations" in ai_res.json()
    assert "Verified Law" in ai_res.json()["answer_markdown"]

    # 4. Indian Legal Research Engine
    res = client.get("/api/research/search?q=anticipatory+bail", headers=hdr)
    assert res.status_code == 200
    assert len(res.json()["statutes"]) >= 1
    assert any("Sushila Aggarwal" in j["case_name"] for j in res.json()["judgments"])

    # 5. Legal Draft Generation, Advocate Approval, DOCX & PDF Export
    dr = client.post(
        "/api/drafts/generate",
        headers=hdr,
        json={"case_id": case_id, "template_type": "legal_notice"},
    )
    assert dr.status_code == 201
    did = dr.json()["id"]
    assert dr.json()["status"] == "draft_pending_review"

    app_res = client.put(f"/api/drafts/{did}", headers=hdr, json={"approve": True})
    assert app_res.status_code == 200
    assert app_res.json()["status"] == "approved_by_advocate"

    docx_res = client.get(f"/api/drafts/{did}/export/docx", headers=hdr)
    assert docx_res.status_code == 200
    assert len(docx_res.content) > 1000

    pdf_res = client.get(f"/api/drafts/{did}/export/pdf", headers=hdr)
    assert pdf_res.status_code == 200
    assert pdf_res.content.startswith(b"%PDF")

    # 6. Calendar ICS & Global Search & Reports
    ics = client.get("/api/calendar/export.ics", headers=hdr)
    assert ics.status_code == 200
    assert "BEGIN:VCALENDAR" in ics.text

    gs = client.get("/api/search?q=DLCT010045122025", headers=hdr)
    assert gs.status_code == 200
    assert len(gs.json()["cases"]) >= 1

    rep = client.get("/api/reports/practice", headers=hdr)
    assert rep.status_code == 200
    assert rep.json()["summary"]["total_cases"] >= 4

    logs = client.get("/api/reports/audit-logs", headers=hdr)
    assert logs.status_code == 200
    assert len(logs.json()) >= 5


def test_regional_languages_hindi_and_indic(client: SyncASGIClient):
    langs = client.get("/api/i18n/languages")
    assert langs.status_code == 200
    codes = {x["code"] for x in langs.json()}
    assert {"en", "hi", "mr", "ta", "te", "bn", "gu", "kn"}.issubset(codes)

    tok = client.post("/api/auth/login", json={"email": "advocate@nyayai.in", "password": "NyayAI@2026"}).json()["access_token"]
    hdr = _auth_header(tok)

    # Update user preferred language to Hindi
    prof = client.put("/api/auth/me", headers=hdr, json={"preferred_language": "hi"})
    assert prof.status_code == 200
    assert prof.json()["preferred_language"] == "hi"

    # Ask AI in Hindi
    cases = client.get("/api/cases", headers=hdr).json()
    ai_hi = client.post(
        "/api/ai/ask",
        headers=hdr,
        json={"case_id": cases[0]["id"], "question": "इस मामले में अगला कानूनी कदम क्या होना चाहिए?", "language": "hi"},
    )
    assert ai_hi.status_code == 200
    assert ai_hi.json()["language"] == "hi"
    assert "प्रमाणित कानून" in ai_hi.json()["answer_markdown"]

    # Generate Hindi Legal Notice and export PDF (Unicode font Nirmala)
    dr_hi = client.post(
        "/api/drafts/generate",
        headers=hdr,
        json={"case_id": cases[0]["id"], "template_type": "legal_notice", "language": "hi"},
    )
    assert dr_hi.status_code == 201
    assert "कानूनी नोटिस" in dr_hi.json()["content_markdown"]

    pdf_hi = client.get(f"/api/drafts/{dr_hi.json()['id']}/export/pdf", headers=hdr)
    assert pdf_hi.status_code == 200
    assert pdf_hi.content.startswith(b"%PDF")

    # Restore preference to English
    client.put("/api/auth/me", headers=hdr, json={"preferred_language": "en"})

```

