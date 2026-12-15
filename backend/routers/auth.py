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
