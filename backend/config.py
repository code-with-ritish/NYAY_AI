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
