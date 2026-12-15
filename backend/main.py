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
