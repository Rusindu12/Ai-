from __future__ import annotations

import uuid
from typing import Optional

from fastapi import Depends, HTTPException, Query, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.security import decode_jwt_token
from app.db.models import AuditLog, SecurityLog, User
from app.db.session import get_db

bearer_scheme = HTTPBearer(auto_error=False)


def get_client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "127.0.0.1"


def get_current_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    token_query: Optional[str] = Query(default=None, alias="access_token"),
    db: Session = Depends(get_db),
) -> User:
    raw_token = credentials.credentials if credentials else token_query
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials were not provided.",
        )

    try:
        payload = decode_jwt_token(raw_token, expected_type="access")
        user_uuid = uuid.UUID(str(payload["sub"]))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token.",
        ) from exc

    user = db.get(User, user_uuid)
    if user is None or user.deleted_at is not None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account not found or deleted.",
        )
    if user.is_suspended:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Account suspended: {user.suspended_reason or 'Contact NOVA AI support.'}",
        )

    request.state.jwt_claims = payload
    return user


def require_admin(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> User:
    if current_user.role not in ("admin", "super_admin"):
        db.add(
            SecurityLog(
                event_type="unauthorized_admin_access",
                severity="high",
                user_id=current_user.id,
                ip_address=get_client_ip(request),
                description=f"Non-admin user {current_user.email} attempted to access {request.url.path}",
            )
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator role required.",
        )

    claims = getattr(request.state, "jwt_claims", {}) or {}
    if current_user.mfa_enabled and not claims.get("mfa_verified", False):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Multi-factor authentication verification is required for administrator access.",
        )
    return current_user


def log_admin_audit(
    db: Session,
    *,
    admin: User,
    action: str,
    target_type: str,
    target_id: Optional[str] = None,
    details: Optional[dict] = None,
    ip_address: Optional[str] = None,
) -> None:
    db.add(
        AuditLog(
            actor_user_id=admin.id,
            action=action,
            target_type=target_type,
            target_id=str(target_id) if target_id else None,
            details_json=details or {},
            ip_address=ip_address,
        )
    )
