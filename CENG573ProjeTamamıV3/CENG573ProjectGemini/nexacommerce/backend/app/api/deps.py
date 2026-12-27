from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone

from fastapi import Depends, Header, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.database import get_db
from app.core.exceptions import AuthenticationError, AuthorizationError
from app.core.rbac import ROLE_SUPERADMIN
from app.core.security import decode_token
from app.models.iam import Permission, Role, RolePermission, User, UserRole, UserSession

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass
class RequestContext:
    request_id: str
    ip_address: str
    user_agent: str
    guest_cart_token: str | None
    session_id: str | None = None


def get_request_context(
    request: Request,
    x_guest_cart_token: str | None = Header(default=None, alias="X-Guest-Cart-Token"),
) -> RequestContext:
    forwarded = request.headers.get("X-Forwarded-For")
    ip = forwarded.split(",")[0].strip() if forwarded else (request.client.host if request.client else "127.0.0.1")
    ua = request.headers.get("User-Agent", "unknown")[:512]
    req_id = getattr(request.state, "request_id", "-")
    return RequestContext(
        request_id=req_id,
        ip_address=ip,
        user_agent=ua,
        guest_cart_token=x_guest_cart_token,
    )


def _ensure_aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def get_optional_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
    ctx: RequestContext = Depends(get_request_context),
) -> User | None:
    if credentials is None or not credentials.credentials:
        return None

    payload = decode_token(credentials.credentials, expected_type="access")
    user_id = int(payload["sub"])
    session_id = str(payload.get("sid", ""))

    session_obj = db.get(UserSession, session_id)
    now = datetime.now(timezone.utc)
    if session_obj is None or not session_obj.is_active:
        raise AuthenticationError("Session has been revoked or terminated.", code="SESSION_REVOKED")
    exp = _ensure_aware(session_obj.expires_at)
    if exp and exp < now:
        session_obj.is_active = False
        db.commit()
        raise AuthenticationError("Session has expired.", code="SESSION_EXPIRED")

    stmt = (
        select(User)
        .options(selectinload(User.user_roles).selectinload(UserRole.role))
        .where(User.id == user_id, User.deleted_at.is_(None))
    )
    user = db.scalar(stmt)
    if user is None:
        raise AuthenticationError("User account not found.", code="ACCOUNT_NOT_FOUND")
    if not user.is_active:
        raise AuthorizationError("Account has been deactivated.", code="ACCOUNT_DEACTIVATED")

    locked_until = _ensure_aware(user.locked_until)
    if user.is_locked and locked_until and locked_until > now:
        raise AuthorizationError("Account is temporarily locked.", code="ACCOUNT_LOCKED")
    if user.is_locked and (locked_until is None or locked_until <= now):
        user.is_locked = False
        user.failed_login_count = 0

    session_obj.last_seen_at = now
    ctx.session_id = session_id
    return user


def get_current_user(user: User | None = Depends(get_optional_user)) -> User:
    if user is None:
        raise AuthenticationError("Authentication credentials were not provided.", code="UNAUTHENTICATED")
    return user


def user_has_permission(db: Session, user: User, permission_code: str) -> bool:
    role_names = set(user.role_names)
    if ROLE_SUPERADMIN in role_names:
        return True
    role_ids = [ur.role_id for ur in user.user_roles]
    if not role_ids:
        return False
    stmt = (
        select(Permission.id)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .where(RolePermission.role_id.in_(role_ids), Permission.code == permission_code)
    )
    return db.scalar(stmt) is not None


def require_roles(*allowed_roles: str) -> Callable[..., User]:
    allowed = set(allowed_roles)

    def dependency(user: User = Depends(get_current_user)) -> User:
        user_roles = set(user.role_names)
        if ROLE_SUPERADMIN in user_roles or (user_roles & allowed):
            return user
        raise AuthorizationError(
            f"Access requires one of the following roles: {', '.join(sorted(allowed))}.",
            code="INSUFFICIENT_ROLE",
        )

    return dependency


def require_permission(permission_code: str) -> Callable[..., User]:
    def dependency(
        user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> User:
        if user_has_permission(db, user, permission_code):
            return user
        raise AuthorizationError(
            f"Missing required permission: {permission_code}.",
            code="MISSING_PERMISSION",
        )

    return dependency


def assert_owner_or_staff(user: User, owner_user_id: int) -> None:
    roles = set(user.role_names)
    if user.id == owner_user_id or "administrator" in roles or ROLE_SUPERADMIN in roles:
        return
    raise AuthorizationError("You do not have access to this resource.", code="NOT_RESOURCE_OWNER")
