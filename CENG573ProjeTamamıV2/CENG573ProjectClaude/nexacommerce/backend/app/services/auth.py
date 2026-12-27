"""Registration, sessions, refresh rotation, password lifecycle and TOTP."""
import hmac
from datetime import timedelta

import pyotp
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core import security
from app.core.config import settings
from app.core.errors import Conflict, Forbidden, Invalid, Unauthorized
from app.core.security import now
from app.models import (CustomerProfile, EmailVerificationToken, LoginAttempt, NotificationPreference,
                        PasswordResetToken, RefreshToken, Role, User, UserSession)
from app.services import audit, notifications

_DUMMY_HASH = security.hash_password("timing-equalizer-password")


def find_user(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(User.email == email.strip().lower()))


def _one_time_token(db: Session, model, user: User, lifetime: timedelta) -> str:
    db.execute(update(model).where(model.user_id == user.id, model.used_at.is_(None)).values(used_at=now()))
    token = security.new_token()
    db.add(model(user_id=user.id, token_hash=security.hash_token(token), expires_at=now() + lifetime))
    return token


def _consume(db: Session, model, token: str) -> User:
    row = db.scalar(select(model).where(model.token_hash == security.hash_token(token)).with_for_update())
    if not row or row.used_at or row.expires_at <= now():
        raise Invalid("This link is invalid or has expired.", code="invalid_token")
    row.used_at = now()
    return db.get(User, row.user_id)


def send_verification(db: Session, user: User) -> None:
    token = _one_time_token(db, EmailVerificationToken, user, timedelta(days=2))
    notifications.queue(db, user, "email_verification", link=f"{settings.FRONTEND_URL}/verify-email?token={token}")


def register(db: Session, data) -> User:
    if find_user(db, data.email):
        raise Conflict("An account with this email already exists.", code="email_taken")
    role = db.scalar(select(Role).where(Role.name == "customer"))
    user = User(email=data.email.lower(), password_hash=security.hash_password(data.password),
                first_name=data.first_name, last_name=data.last_name, phone=data.phone, terms_accepted_at=now(),
                roles=[role])
    db.add(user)
    db.flush()
    db.add_all([CustomerProfile(user_id=user.id), NotificationPreference(user_id=user.id)])
    notifications.queue(db, user, "registration")
    send_verification(db, user)
    audit.record(db, user, "auth.register", "user", user.id)
    return user


def _issue(db: Session, session: UserSession) -> str:
    token = security.new_token()
    db.add(RefreshToken(session_id=session.id, token_hash=security.hash_token(token), expires_at=session.expires_at))
    return token


def login(db: Session, email: str, password: str, otp: str | None, ip: str | None, agent: str | None):
    """Returns (user, access, refresh). Failed attempts are committed before raising."""
    user = db.scalar(select(User).where(User.email == email.strip().lower()).with_for_update())

    def fail(reason: str, error: Exception):
        db.add(LoginAttempt(email=email.lower()[:255], user_id=user.id if user else None, ip_address=ip,
                            success=False, reason=reason))
        audit.record(db, user, "auth.login", "user", user.id if user else None, outcome="failure", reason=reason)
        db.commit()
        raise error

    invalid = Unauthorized("Invalid email or password.", code="invalid_credentials")
    if user is None:
        security.verify_password(password, _DUMMY_HASH)
        fail("unknown_email", invalid)
    if user.locked_until and user.locked_until > now():
        fail("locked", Forbidden("Too many failed attempts. Try again later.", code="account_locked"))

    def count_failure():
        user.failed_logins += 1
        if user.failed_logins >= settings.LOGIN_MAX_FAILURES:
            user.locked_until = now() + timedelta(minutes=settings.LOGIN_LOCK_MINUTES)
            user.failed_logins = 0

    if not security.verify_password(password, user.password_hash):
        count_failure()
        fail("bad_password", invalid)
    if not user.is_active:
        fail("inactive", Forbidden("This account has been deactivated.", code="account_inactive"))
    if user.totp_enabled:
        if not otp:
            raise Unauthorized("A one-time code is required.", code="otp_required")
        step = verify_totp(user, otp)
        if step is None:
            count_failure()
            fail("bad_otp", Unauthorized("Invalid one-time code.", code="invalid_otp"))
        user.totp_last_step = step
    user.failed_logins, user.locked_until, user.last_login_at = 0, None, now()
    session = UserSession(public_id=security.new_token()[:48], user_id=user.id, ip_address=ip,
                          user_agent=(agent or "")[:255], last_seen_at=now(),
                          expires_at=now() + timedelta(days=settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS))
    db.add(session)
    db.flush()
    refresh = _issue(db, session)
    db.add(LoginAttempt(email=user.email, user_id=user.id, ip_address=ip, success=True))
    audit.record(db, user, "auth.login", "user", user.id)
    notifications.queue(db, user, "login_alert", ip=ip or "unknown")
    return user, security.create_access_token(user.id, session.public_id), refresh


def verify_totp(user: User, code: str) -> int | None:
    """Accepts the previous/current/next step once. Returns the step used, or None."""
    totp = pyotp.TOTP(security.decrypt(user.totp_secret))
    current = int(now().timestamp()) // totp.interval
    for step in (current - 1, current, current + 1):
        if hmac.compare_digest(totp.generate_otp(step), code) and step > (user.totp_last_step or 0):
            return step
    return None


def refresh(db: Session, token: str):
    """Rotates the refresh token. Reusing an old token revokes the whole session."""
    row = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == security.hash_token(token))
                    .with_for_update())
    if row is None:
        raise Unauthorized("Please sign in again.", code="invalid_refresh_token")
    session = db.get(UserSession, row.session_id, with_for_update=True)
    user = db.get(User, session.user_id)
    if row.used_at:
        session.revoked_at = session.revoked_at or now()
        audit.record(db, user, "auth.refresh_reuse", "session", session.id, outcome="failure")
        db.commit()
        raise Unauthorized("Please sign in again.", code="invalid_refresh_token")
    if session.revoked_at or row.expires_at <= now() or not user.is_active:
        raise Unauthorized("Your session has expired.", code="session_expired")
    row.used_at, session.last_seen_at = now(), now()
    return user, security.create_access_token(user.id, session.public_id), _issue(db, session)


def revoke_sessions(db: Session, user_id: int, except_session_id: int | None = None) -> int:
    stmt = update(UserSession).where(UserSession.user_id == user_id, UserSession.revoked_at.is_(None))
    if except_session_id:
        stmt = stmt.where(UserSession.id != except_session_id)
    return db.execute(stmt.values(revoked_at=now())).rowcount


def forgot_password(db: Session, email: str) -> None:
    user = find_user(db, email)
    if user and user.is_active:
        token = _one_time_token(db, PasswordResetToken, user, timedelta(hours=1))
        notifications.queue(db, user, "password_reset", link=f"{settings.FRONTEND_URL}/reset-password?token={token}")
        audit.record(db, user, "auth.password_reset_requested", "user", user.id)


def reset_password(db: Session, token: str, password: str) -> None:
    user = _consume(db, PasswordResetToken, token)
    user.password_hash = security.hash_password(password)
    user.failed_logins, user.locked_until = 0, None
    revoke_sessions(db, user.id)
    notifications.queue(db, user, "password_changed")
    audit.record(db, user, "auth.password_reset", "user", user.id)


def verify_email(db: Session, token: str) -> None:
    user = _consume(db, EmailVerificationToken, token)
    user.email_verified_at = user.email_verified_at or now()
    audit.record(db, user, "auth.email_verified", "user", user.id)


def change_password(db: Session, user: User, session_id: int, current: str, new: str) -> None:
    if not security.verify_password(current, user.password_hash):
        raise Invalid("The current password is incorrect.", code="invalid_credentials")
    user.password_hash = security.hash_password(new)
    revoke_sessions(db, user.id, except_session_id=session_id)
    notifications.queue(db, user, "password_changed")
    audit.record(db, user, "auth.password_change", "user", user.id)


def active_sessions(db: Session, user_id: int) -> list[UserSession]:
    return list(db.scalars(select(UserSession).where(
        UserSession.user_id == user_id, UserSession.revoked_at.is_(None), UserSession.expires_at > func.now())
        .order_by(UserSession.last_seen_at.desc())))
