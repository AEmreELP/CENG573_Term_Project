"""Authentication and authorization dependencies. All access control is enforced here and in services."""
from dataclasses import dataclass

from fastapi import Depends, Header, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import security
from app.core.db import get_db
from app.core.errors import Forbidden, Unauthorized
from app.models import User, UserSession


@dataclass
class Principal:
    user: User
    session: UserSession


def get_principal(authorization: str | None = Header(None), db: Session = Depends(get_db)) -> Principal | None:
    if not authorization:
        return None
    scheme, _, token = authorization.partition(" ")
    payload = security.decode_access_token(token) if scheme.lower() == "bearer" else None
    if not payload:
        raise Unauthorized("Your access token is invalid or expired.", code="invalid_token")
    session = db.scalar(select(UserSession).where(UserSession.public_id == payload["sid"]))
    if not session or session.revoked_at or session.expires_at <= security.now():
        raise Unauthorized("Your session has ended.", code="session_expired")
    user = db.get(User, session.user_id)
    if not user or str(user.id) != payload["sub"] or not user.is_active:
        raise Unauthorized("This account is not active.", code="account_inactive")
    return Principal(user, session)


def optional_user(principal: Principal | None = Depends(get_principal)) -> User | None:
    return principal.user if principal else None


def require_principal(principal: Principal | None = Depends(get_principal)) -> Principal:
    if not principal:
        raise Unauthorized("Please sign in.")
    return principal


def current_user(principal: Principal = Depends(require_principal)) -> User:
    return principal.user


def permission(code: str):
    def check(user: User = Depends(current_user)) -> User:
        if code not in user.permission_codes:
            raise Forbidden("You do not have permission to perform this action.")
        return user

    return check


def superadmin(code: str):
    """Super administrator endpoints need the role AND the permission."""
    def check(user: User = Depends(permission(code))) -> User:
        if "super_admin" not in user.role_names:
            raise Forbidden("Super administrator access is required.")
        return user

    return check


@dataclass
class Page:
    page: int
    size: int


def paging(page: int = Query(1, ge=1, le=100000), page_size: int = Query(20, ge=1, le=100)) -> Page:
    return Page(page, page_size)
