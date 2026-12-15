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
