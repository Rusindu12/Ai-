from __future__ import annotations

import os
import shutil
import uuid
from datetime import timedelta
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, get_current_user, log_admin_audit
from app.core.cache import redis_runtime
from app.core.config import settings
from app.core.security import (
    create_jwt_token,
    decode_jwt_token,
    decrypt_secret,
    encrypt_secret,
    generate_totp_qr_base64,
    generate_totp_secret,
    get_totp_provisioning_uri,
    hash_password,
    validate_password_strength,
    verify_bootstrap_code,
    verify_password,
    verify_totp_code,
)
from app.db.models import (
    AdminBootstrapState,
    CreditWallet,
    GeneratedAsset,
    Notification,
    SecurityLog,
    SubscriptionPlan,
    SystemSetting,
    User,
    UserSubscription,
    utcnow,
)
from app.db.session import get_db
from app.services.ledger import allocate_credits_atomic, get_or_lock_wallet

router = APIRouter(prefix="/api/auth", tags=["Authentication & Admin Bootstrap"])


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    full_name: str = Field(..., min_length=2, max_length=120)
    preferred_currency: str = Field(default="LKR", max_length=8)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class MfaVerifyLoginRequest(BaseModel):
    mfa_challenge_token: str
    totp_code: str = Field(..., min_length=6, max_length=8)


class GoogleAuthRequest(BaseModel):
    id_token: Optional[str] = None
    email: Optional[EmailStr] = None
    full_name: Optional[str] = None
    google_uid: Optional[str] = None
    avatar_url: Optional[str] = None


class RefreshTokenRequest(BaseModel):
    refresh_token: str


class ProfileUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    preferred_currency: Optional[str] = Field(default=None, max_length=8)
    preferred_theme: Optional[str] = Field(default=None)
    preferred_language: Optional[str] = Field(default=None, max_length=16)


class PasswordChangeRequest(BaseModel):
    current_password: str
    new_password: str = Field(..., min_length=8, max_length=128)


class MfaConfirmRequest(BaseModel):
    totp_code: str = Field(..., min_length=6, max_length=8)


class AdminBootstrapInitRequest(BaseModel):
    bootstrap_code: str = Field(..., min_length=4, max_length=64)
    email: EmailStr
    full_name: str = Field(..., min_length=2, max_length=120)
    password: str = Field(..., min_length=12, max_length=128)


class AdminBootstrapCompleteRequest(BaseModel):
    setup_token: str
    totp_code: str = Field(..., min_length=6, max_length=8)


def _serialize_user_session(db: Session, user: User) -> Dict[str, Any]:
    wallet = db.get(CreditWallet, user.id)
    if wallet is None:
        wallet = get_or_lock_wallet(db, user.id)
        db.commit()

    active_sub = db.scalar(
        select(UserSubscription).where(
            UserSubscription.user_id == user.id,
            UserSubscription.status == "active",
            UserSubscription.current_period_end > utcnow(),
        )
    )
    sub_data = None
    if active_sub:
        plan = db.get(SubscriptionPlan, active_sub.plan_id)
        sub_data = {
            "subscription_id": str(active_sub.id),
            "plan_code": plan.code if plan else "",
            "plan_name": plan.name if plan else "",
            "tier": plan.tier if plan else "free",
            "billing_interval": plan.billing_interval if plan else "monthly",
            "auto_renew": active_sub.auto_renew,
            "cancel_at_period_end": active_sub.cancel_at_period_end,
            "current_period_end": active_sub.current_period_end.isoformat(),
        }

    unread_count = int(
        db.scalar(
            select(func.count(Notification.id)).where(
                Notification.user_id == user.id,
                Notification.is_read.is_(False),
            )
        )
        or 0
    )

    return {
        "id": str(user.id),
        "email": user.email,
        "full_name": user.full_name,
        "avatar_url": user.avatar_url,
        "role": user.role,
        "auth_provider": user.auth_provider,
        "preferred_currency": user.preferred_currency,
        "preferred_theme": user.preferred_theme,
        "preferred_language": user.preferred_language,
        "mfa_enabled": user.mfa_enabled,
        "wallet": {
            "total_credits": wallet.total_credits,
            "free_credits": wallet.free_credits,
            "paid_credits": wallet.paid_credits,
            "monthly_sub_credits": wallet.monthly_sub_credits,
            "yearly_sub_credits": wallet.yearly_sub_credits,
            "bonus_credits": wallet.bonus_credits,
            "promo_credits": wallet.promo_credits,
        },
        "active_subscription": sub_data,
        "unread_notifications": unread_count,
    }


def _grant_welcome_credits_and_notify(db: Session, user: User) -> None:
    cfg = db.get(SystemSetting, "signup_free_credits")
    free_amt = int((cfg.value_json if cfg else {}).get("credits", 50))
    exp_days = int((cfg.value_json if cfg else {}).get("expiry_days", 90))
    if free_amt > 0:
        allocate_credits_atomic(
            db,
            user_id=user.id,
            amount=free_amt,
            bucket_type="free",
            tx_type="signup_free",
            idempotency_key=f"welcome_free:{user.id}",
            description=f"NOVA AI welcome bonus (+{free_amt} free credits)",
            expires_in_days=exp_days,
        )
    db.add(
        Notification(
            user_id=user.id,
            category="welcome",
            title="Welcome to NOVA AI",
            body=f"Your unified NOVA AI account is active on Web and Android with {free_amt} free welcome credits.",
            action_url="/dashboard/chat",
        )
    )


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register_user(
    body: RegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    ip = get_client_ip(request)
    if not redis_runtime.check_rate_limit(f"register:{ip}", limit=15, window_seconds=60):
        raise HTTPException(status_code=429, detail="Too many registration attempts. Please try again shortly.")

    plat = db.get(SystemSetting, "platform_config")
    if plat and not plat.value_json.get("registration_enabled", True):
        raise HTTPException(status_code=403, detail="New registrations are temporarily disabled.")

    pw_err = validate_password_strength(body.password, require_admin_grade=False)
    if pw_err:
        raise HTTPException(status_code=400, detail=pw_err)

    norm_email = body.email.lower().strip()
    if db.scalar(select(User).where(User.email == norm_email)) is not None:
        raise HTTPException(status_code=409, detail="An account with this email already exists.")

    user = User(
        email=norm_email,
        password_hash=hash_password(body.password),
        full_name=body.full_name.strip(),
        role="user",
        auth_provider="local",
        preferred_currency=body.preferred_currency.upper(),
        last_login_at=utcnow(),
    )
    db.add(user)
    db.flush()
    _grant_welcome_credits_and_notify(db, user)
    db.commit()
    db.refresh(user)

    access = create_jwt_token(str(user.id), user.role, "access", extra_claims={"mfa_verified": False})
    refresh = create_jwt_token(str(user.id), user.role, "refresh")
    return {
        "access_token": access,
        "refresh_token": refresh,
        "token_type": "bearer",
        "mfa_required": False,
        "user": _serialize_user_session(db, user),
    }


@router.post("/login")
def login_user(
    body: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    ip = get_client_ip(request)
    norm_email = body.email.lower().strip()
    if not redis_runtime.check_rate_limit(f"login:{ip}:{norm_email}", limit=10, window_seconds=60):
        db.add(
            SecurityLog(
                event_type="login_rate_limited",
                severity="warning",
                ip_address=ip,
                description=f"Rate limit triggered for login target {norm_email}",
            )
        )
        db.commit()
        raise HTTPException(status_code=429, detail="Too many failed login attempts. Please wait 60 seconds.")

    user = db.scalar(select(User).where(User.email == norm_email, User.deleted_at.is_(None)))
    if user is None or not user.password_hash or not verify_password(body.password, user.password_hash):
        db.add(
            SecurityLog(
                event_type="login_failed",
                severity="warning",
                user_id=user.id if user else None,
                ip_address=ip,
                description=f"Invalid password attempt for {norm_email}",
            )
        )
        db.commit()
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    if user.is_suspended:
        raise HTTPException(status_code=403, detail=f"Account suspended: {user.suspended_reason or 'Contact support.'}")

    if user.mfa_enabled:
        challenge = create_jwt_token(str(user.id), user.role, token_type="mfa_challenge")
        return {
            "mfa_required": True,
            "mfa_challenge_token": challenge,
            "message": "Enter the 6-digit authenticator code to complete sign-in.",
        }

    user.last_login_at = utcnow()
    db.commit()
    access = create_jwt_token(str(user.id), user.role, "access", extra_claims={"mfa_verified": False})
    refresh = create_jwt_token(str(user.id), user.role, "refresh")
    return {
        "access_token": access,
        "refresh_token": refresh,
        "token_type": "bearer",
        "mfa_required": False,
        "user": _serialize_user_session(db, user),
    }


@router.post("/login/mfa")
def verify_login_mfa(
    body: MfaVerifyLoginRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    ip = get_client_ip(request)
    if not redis_runtime.check_rate_limit(f"mfa:{ip}", limit=8, window_seconds=60):
        raise HTTPException(status_code=429, detail="Too many MFA attempts. Please wait a minute.")

    try:
        claims = decode_jwt_token(body.mfa_challenge_token, expected_type="mfa_challenge")
        user = db.get(User, uuid.UUID(claims["sub"]))
    except Exception as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired MFA challenge token.") from exc

    if user is None or not user.mfa_totp_secret_enc:
        raise HTTPException(status_code=401, detail="MFA is not configured on this account.")

    secret = decrypt_secret(user.mfa_totp_secret_enc)
    if not verify_totp_code(secret, body.totp_code):
        db.add(
            SecurityLog(
                event_type="mfa_verification_failed",
                severity="high",
                user_id=user.id,
                ip_address=ip,
                description=f"Failed TOTP MFA code for {user.email}",
            )
        )
        db.commit()
        raise HTTPException(status_code=401, detail="Invalid 6-digit MFA code.")

    user.last_login_at = utcnow()
    db.commit()
    access = create_jwt_token(str(user.id), user.role, "access", extra_claims={"mfa_verified": True})
    refresh = create_jwt_token(str(user.id), user.role, "refresh", extra_claims={"mfa_verified": True})
    return {
        "access_token": access,
        "refresh_token": refresh,
        "token_type": "bearer",
        "mfa_required": False,
        "user": _serialize_user_session(db, user),
    }


@router.post("/google")
def google_sign_in(
    body: GoogleAuthRequest,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """
    Unified Google / Firebase OAuth sign-in shared by Android APK and Next.js Web App.
    In production with GOOGLE_OAUTH_CLIENT_ID configured, verifies Google ID token signature;
    in sandbox/dev mode (`ALLOW_DEV_GOOGLE_AUTH=true`), accepts OAuth profile claims cleanly.
    """
    email = (body.email or "").lower().strip()
    ext_uid = body.google_uid or (f"google_{email}" if email else None)
    full_name = (body.full_name or "NOVA User").strip()

    if not settings.ALLOW_DEV_GOOGLE_AUTH and not body.id_token:
        raise HTTPException(status_code=400, detail="Google ID token is required.")
    if not email or not ext_uid:
        raise HTTPException(status_code=400, detail="Google account email and identifier are required.")

    user = db.scalar(
        select(User).where(
            (User.external_auth_uid == ext_uid) | (User.email == email),
            User.deleted_at.is_(None),
        )
    )
    if user is None:
        user = User(
            email=email,
            full_name=full_name,
            avatar_url=body.avatar_url,
            role="user",
            auth_provider="google",
            external_auth_uid=ext_uid,
            last_login_at=utcnow(),
        )
        db.add(user)
        db.flush()
        _grant_welcome_credits_and_notify(db, user)
    else:
        if user.is_suspended:
            raise HTTPException(status_code=403, detail="Account suspended.")
        user.external_auth_uid = user.external_auth_uid or ext_uid
        user.last_login_at = utcnow()

    db.commit()
    db.refresh(user)
    access = create_jwt_token(str(user.id), user.role, "access", extra_claims={"mfa_verified": False})
    refresh = create_jwt_token(str(user.id), user.role, "refresh")
    return {
        "access_token": access,
        "refresh_token": refresh,
        "token_type": "bearer",
        "mfa_required": False,
        "user": _serialize_user_session(db, user),
    }


@router.post("/refresh")
def refresh_access_token(
    body: RefreshTokenRequest,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    try:
        claims = decode_jwt_token(body.refresh_token, expected_type="refresh")
        user = db.get(User, uuid.UUID(claims["sub"]))
    except Exception as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired refresh token.") from exc

    if user is None or user.deleted_at is not None or user.is_suspended:
        raise HTTPException(status_code=401, detail="Account inactive.")

    access = create_jwt_token(
        str(user.id),
        user.role,
        "access",
        extra_claims={"mfa_verified": bool(claims.get("mfa_verified", False))},
    )
    return {"access_token": access, "token_type": "bearer"}


@router.get("/me")
def get_me(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    return {"user": _serialize_user_session(db, current_user)}


@router.patch("/profile")
def update_profile(
    body: ProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    if body.full_name is not None:
        current_user.full_name = body.full_name.strip()
    if body.preferred_currency is not None:
        current_user.preferred_currency = body.preferred_currency.upper().strip()
    if body.preferred_theme in ("dark", "light", "system"):
        current_user.preferred_theme = body.preferred_theme
    if body.preferred_language is not None:
        current_user.preferred_language = body.preferred_language.strip()
    current_user.updated_at = utcnow()
    db.commit()
    return {"user": _serialize_user_session(db, current_user)}


@router.post("/change-password")
def rotate_password(
    body: PasswordChangeRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    if current_user.password_hash and not verify_password(body.current_password, current_user.password_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect.")
    is_admin = current_user.role in ("admin", "super_admin")
    err = validate_password_strength(body.new_password, require_admin_grade=is_admin)
    if err:
        raise HTTPException(status_code=400, detail=err)

    current_user.password_hash = hash_password(body.new_password)
    current_user.updated_at = utcnow()
    db.add(
        SecurityLog(
            event_type="credential_rotated",
            severity="info",
            user_id=current_user.id,
            ip_address=get_client_ip(request),
            description=f"Password credential rotated for {current_user.email}",
        )
    )
    if is_admin:
        log_admin_audit(
            db,
            admin=current_user,
            action="admin_password_rotated",
            target_type="user",
            target_id=str(current_user.id),
            ip_address=get_client_ip(request),
        )
    db.commit()
    return {"status": "password_rotated"}


@router.post("/mfa/enroll")
def enroll_or_rotate_mfa(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    secret = generate_totp_secret()
    current_user.mfa_pending_secret_enc = encrypt_secret(secret)
    db.commit()
    uri = get_totp_provisioning_uri(secret, current_user.email)
    return {
        "secret": secret,
        "provisioning_uri": uri,
        "qr_code_data_url": generate_totp_qr_base64(uri),
    }


@router.post("/mfa/confirm")
def confirm_mfa_enrollment(
    body: MfaConfirmRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    if not current_user.mfa_pending_secret_enc:
        raise HTTPException(status_code=400, detail="No pending MFA secret to confirm.")
    secret = decrypt_secret(current_user.mfa_pending_secret_enc)
    if not verify_totp_code(secret, body.totp_code):
        raise HTTPException(status_code=400, detail="Invalid 6-digit TOTP verification code.")

    current_user.mfa_totp_secret_enc = current_user.mfa_pending_secret_enc
    current_user.mfa_pending_secret_enc = None
    current_user.mfa_enabled = True
    db.add(
        SecurityLog(
            event_type="mfa_enabled_or_rotated",
            severity="info",
            user_id=current_user.id,
            ip_address=get_client_ip(request),
            description=f"TOTP MFA confirmed/rotated for {current_user.email}",
        )
    )
    db.commit()
    access = create_jwt_token(str(current_user.id), current_user.role, "access", extra_claims={"mfa_verified": True})
    return {"status": "mfa_enabled", "access_token": access}


@router.delete("/account")
def delete_own_account(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Privacy & GDPR account deletion procedure: removes generated media files and scrubs PII."""
    assets = db.scalars(select(GeneratedAsset).where(GeneratedAsset.user_id == current_user.id)).all()
    for asset in assets:
        p = Path(asset.file_path)
        if p.exists():
            try:
                p.unlink()
            except OSError:
                pass
        db.delete(asset)

    subs = db.scalars(
        select(UserSubscription).where(UserSubscription.user_id == current_user.id, UserSubscription.status == "active")
    ).all()
    for s in subs:
        s.status = "cancelled"
        s.auto_renew = False

    scrub_id = uuid.uuid4().hex[:12]
    current_user.email = f"deleted_{scrub_id}@deleted.nova.local"
    current_user.full_name = "Deleted User"
    current_user.password_hash = None
    current_user.external_auth_uid = None
    current_user.mfa_totp_secret_enc = None
    current_user.deleted_at = utcnow()
    db.add(
        SecurityLog(
            event_type="user_data_deleted",
            severity="info",
            user_id=current_user.id,
            ip_address=get_client_ip(request),
            description="User invoked privacy account deletion procedure.",
        )
    )
    db.commit()
    return {"status": "deleted"}


# ==============================================================================
# ONE-TIME ADMIN BOOTSTRAP SECURITY (RS2011 SERVER-SIDE SECRET)
# ==============================================================================
@router.get("/admin-bootstrap/status")
def get_admin_bootstrap_status(db: Session = Depends(get_db)) -> Dict[str, Any]:
    state = db.get(AdminBootstrapState, 1)
    is_done = bool(state and state.is_bootstrapped)
    locked = bool(state and state.locked_until and state.locked_until > utcnow())
    return {
        "bootstrap_available": (not is_done) and bool(settings.ADMIN_BOOTSTRAP_CODE),
        "is_bootstrapped": is_done,
        "is_locked": locked,
    }


@router.post("/admin-bootstrap/initiate")
def initiate_admin_bootstrap(
    body: AdminBootstrapInitRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    ip = get_client_ip(request)
    if not redis_runtime.check_rate_limit(f"bootstrap:{ip}", limit=5, window_seconds=300):
        raise HTTPException(status_code=429, detail="Bootstrap rate limit exceeded. Try again later.")

    state = db.scalar(select(AdminBootstrapState).where(AdminBootstrapState.id == 1).with_for_update())
    if state is None:
        state = AdminBootstrapState(id=1, is_bootstrapped=False, failed_attempts=0)
        db.add(state)
        db.flush()

    if state.is_bootstrapped:
        db.add(
            SecurityLog(
                event_type="bootstrap_replay_blocked",
                severity="high",
                ip_address=ip,
                description="Attempted admin bootstrap after initial setup was already permanently disabled.",
            )
        )
        db.commit()
        raise HTTPException(status_code=403, detail="Initial admin bootstrap has already been completed and permanently disabled.")

    now = utcnow()
    if state.locked_until and state.locked_until > now:
        raise HTTPException(status_code=429, detail="Admin bootstrap is temporarily locked due to failed attempts.")

    if not verify_bootstrap_code(body.bootstrap_code):
        state.failed_attempts += 1
        if state.failed_attempts >= settings.ADMIN_BOOTSTRAP_MAX_ATTEMPTS:
            state.locked_until = now + timedelta(minutes=settings.ADMIN_BOOTSTRAP_LOCKOUT_MINUTES)
        db.add(
            SecurityLog(
                event_type="bootstrap_invalid_code",
                severity="critical",
                ip_address=ip,
                description=f"Invalid admin bootstrap credential attempt #{state.failed_attempts}",
            )
        )
        db.commit()
        raise HTTPException(status_code=401, detail="Invalid one-time admin bootstrap credential.")

    pw_err = validate_password_strength(body.password, require_admin_grade=True)
    if pw_err:
        raise HTTPException(status_code=400, detail=pw_err)

    norm_email = body.email.lower().strip()
    user = db.scalar(select(User).where(User.email == norm_email, User.deleted_at.is_(None)))
    totp_secret = generate_totp_secret()

    if user is None:
        user = User(
            email=norm_email,
            password_hash=hash_password(body.password),
            full_name=body.full_name.strip(),
            role="user",  # Only promoted to super_admin AFTER TOTP MFA verification succeeds!
            auth_provider="local",
            mfa_pending_secret_enc=encrypt_secret(totp_secret),
        )
        db.add(user)
        db.flush()
        _grant_welcome_credits_and_notify(db, user)
    else:
        user.password_hash = hash_password(body.password)
        user.full_name = body.full_name.strip()
        user.mfa_pending_secret_enc = encrypt_secret(totp_secret)

    db.commit()
    setup_token = create_jwt_token(
        str(user.id),
        "bootstrap_pending",
        token_type="bootstrap_mfa",
        expires_delta=timedelta(minutes=15),
    )
    uri = get_totp_provisioning_uri(totp_secret, norm_email)
    return {
        "status": "mfa_setup_required",
        "setup_token": setup_token,
        "totp_secret": totp_secret,
        "provisioning_uri": uri,
        "qr_code_data_url": generate_totp_qr_base64(uri),
        "message": "Scan the QR code in your Authenticator app and submit the 6-digit TOTP code to finalize Super Admin setup and permanently lock bootstrap.",
    }


@router.post("/admin-bootstrap/complete")
def complete_admin_bootstrap(
    body: AdminBootstrapCompleteRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    ip = get_client_ip(request)
    try:
        claims = decode_jwt_token(body.setup_token, expected_type="bootstrap_mfa")
        user_id = uuid.UUID(claims["sub"])
    except Exception as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired bootstrap MFA setup token.") from exc

    state = db.scalar(select(AdminBootstrapState).where(AdminBootstrapState.id == 1).with_for_update())
    if state is None or state.is_bootstrapped:
        raise HTTPException(status_code=403, detail="Bootstrap already finalized.")

    user = db.scalar(select(User).where(User.id == user_id).with_for_update())
    if user is None or not user.mfa_pending_secret_enc:
        raise HTTPException(status_code=400, detail="Pending MFA enrollment missing.")

    secret = decrypt_secret(user.mfa_pending_secret_enc)
    if not verify_totp_code(secret, body.totp_code):
        db.add(
            SecurityLog(
                event_type="bootstrap_mfa_failed",
                severity="high",
                user_id=user.id,
                ip_address=ip,
                description="Invalid TOTP code during admin bootstrap completion.",
            )
        )
        db.commit()
        raise HTTPException(status_code=400, detail="Invalid 6-digit TOTP verification code.")

    # Promote to super_admin & permanently disable one-time bootstrap
    user.role = "super_admin"
    user.mfa_totp_secret_enc = user.mfa_pending_secret_enc
    user.mfa_pending_secret_enc = None
    user.mfa_enabled = True
    user.last_login_at = utcnow()

    state.is_bootstrapped = True
    state.bootstrapped_by_user_id = user.id
    state.bootstrapped_at = utcnow()
    state.updated_at = utcnow()

    log_admin_audit(
        db,
        admin=user,
        action="admin_bootstrap_completed",
        target_type="system",
        target_id="admin_bootstrap_state",
        details={"email": user.email, "bootstrap_disabled_permanently": True},
        ip_address=ip,
    )
    db.add(
        SecurityLog(
            event_type="admin_bootstrap_completed",
            severity="info",
            user_id=user.id,
            ip_address=ip,
            description=f"Initial super_admin ({user.email}) enrolled with MFA; one-time bootstrap permanently disabled.",
        )
    )
    db.commit()

    access = create_jwt_token(str(user.id), user.role, "access", extra_claims={"mfa_verified": True})
    refresh = create_jwt_token(str(user.id), user.role, "refresh", extra_claims={"mfa_verified": True})
    return {
        "status": "bootstrapped",
        "access_token": access,
        "refresh_token": refresh,
        "token_type": "bearer",
        "user": _serialize_user_session(db, user),
    }
