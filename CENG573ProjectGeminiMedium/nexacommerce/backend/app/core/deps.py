from datetime import datetime, timezone
from typing import Callable, Optional
import jwt
from fastapi import Depends, Request
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.exceptions import AppError
from app.core.security import decode_access_token, utc_now
from app.models.iam import User, UserSession


def ensure_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def get_request_meta(request: Request) -> tuple[str, str, str]:
    request_id = getattr(request.state, "request_id", None) or request.headers.get("X-Request-ID", "local")
    forwarded = request.headers.get("X-Forwarded-For")
    ip_addr = (
        forwarded.split(",")[0].strip()
        if forwarded
        else (request.client.host if request.client else "127.0.0.1")
    )
    user_agent = (request.headers.get("User-Agent") or "unknown")[:500]
    return request_id, ip_addr, user_agent


def _extract_bearer_token(request: Request) -> Optional[str]:
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        return None
    token = auth_header[7:].strip()
    return token or None


def get_current_user(
    request: Request,
    db: Session = Depends(get_db),
) -> User:
    token = _extract_bearer_token(request)
    if not token:
        raise AppError(401, "unauthorized", "Authentication credentials were not provided.")

    try:
        payload = decode_access_token(token)
    except jwt.ExpiredSignatureError:
        raise AppError(401, "token_expired", "Access token has expired.")
    except jwt.PyJWTError:
        raise AppError(401, "invalid_token", "Invalid authentication token.")

    if payload.get("type") != "access":
        raise AppError(401, "invalid_token_type", "Token is not a valid access token.")

    try:
        user_id = int(payload["sub"])
        session_id = int(payload["sid"])
    except (KeyError, ValueError, TypeError):
        raise AppError(401, "invalid_token_payload", "Malformed authentication token payload.")

    session = (
        db.query(UserSession)
        .filter(UserSession.id == session_id, UserSession.user_id == user_id)
        .first()
    )
    now = utc_now()
    if session is None or not session.is_active or session.revoked_at is not None:
        raise AppError(401, "session_revoked", "Your session has been revoked or signed out.")

    exp_at = ensure_utc(session.expires_at)
    if exp_at is not None and exp_at < now:
        session.is_active = False
        session.revoked_at = now
        db.commit()
        raise AppError(401, "session_expired", "Your session has expired. Please sign in again.")

    user = db.query(User).filter(User.id == user_id, User.deleted_at.is_(None)).first()
    if user is None:
        raise AppError(401, "user_not_found", "Account associated with this token no longer exists.")

    if not user.is_active:
        raise AppError(403, "account_deactivated", "Your account has been deactivated.")

    if user.is_locked:
        locked_until = ensure_utc(user.locked_until)
        if locked_until is not None and locked_until <= now:
            user.is_locked = False
            user.locked_until = None
            user.failed_login_count = 0
            db.commit()
        else:
            raise AppError(403, "account_locked", "Your account is temporarily locked.")

    session.last_seen_at = now
    request.state.current_session_id = session.id
    db.commit()
    return user


def get_current_user_optional(
    request: Request,
    db: Session = Depends(get_db),
) -> Optional[User]:
    token = _extract_bearer_token(request)
    if not token:
        return None
    try:
        return get_current_user(request=request, db=db)
    except AppError:
        return None


def require_roles(*allowed_roles: str) -> Callable:
    allowed_set = set(allowed_roles)

    def _checker(current_user: User = Depends(get_current_user)) -> User:
        user_roles = set(current_user.role_names)
        if not user_roles.intersection(allowed_set):
            raise AppError(
                403,
                "insufficient_role",
                f"Access denied. Required role(s): {', '.join(sorted(allowed_set))}.",
            )
        return current_user

    return _checker


def require_permissions(*required_codes: str) -> Callable:
    required_set = set(required_codes)

    def _checker(current_user: User = Depends(get_current_user)) -> User:
        if "super_admin" in current_user.role_names:
            return current_user
        granted = current_user.permission_codes
        missing = required_set - granted
        if missing:
            raise AppError(
                403,
                "insufficient_permissions",
                f"Access denied. Missing required permission(s): {', '.join(sorted(missing))}.",
            )
        return current_user

    return _checker
