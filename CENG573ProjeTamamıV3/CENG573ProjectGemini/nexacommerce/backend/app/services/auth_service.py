from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import RequestContext
from app.core.config import settings
from app.core.exceptions import AppException, AuthenticationError, AuthorizationError, ConflictError, NotFoundError
from app.core.rbac import ROLE_CUSTOMER, ROLE_SUPERADMIN, PERMISSIONS_CATALOG, ensure_default_roles_and_permissions
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    generate_secure_token,
    generate_totp_secret,
    get_totp_provisioning_uri,
    hash_password,
    hash_token,
    verify_password,
    verify_totp_code,
)
from app.models.customer import CustomerProfile, NotificationPreference, Wishlist
from app.models.iam import (
    EmailVerificationToken,
    LoginAttempt,
    PasswordResetToken,
    Permission,
    RefreshToken,
    RolePermission,
    User,
    UserRole,
    UserSession,
)
from app.models.shopping import Cart, CartItem
from app.schemas.auth import (
    AuthTokensResponse,
    ChangePasswordRequest,
    ForgotPasswordResponse,
    LoginRequest,
    RegisterRequest,
    ResetPasswordRequest,
    SessionResponse,
    TotpSetupResponse,
    UserSummaryResponse,
)
from app.services.audit_service import record_audit_event
from app.services.notification_service import create_and_dispatch_notification


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def build_user_summary(db: Session, user: User) -> UserSummaryResponse:
    role_names = user.role_names
    if ROLE_SUPERADMIN in role_names:
        perm_codes = [code for code, _, _ in PERMISSIONS_CATALOG]
    else:
        role_ids = [ur.role_id for ur in user.user_roles]
        if role_ids:
            stmt = (
                select(Permission.code)
                .join(RolePermission, RolePermission.permission_id == Permission.id)
                .where(RolePermission.role_id.in_(role_ids))
            )
            perm_codes = sorted(set(db.scalars(stmt).all()))
        else:
            perm_codes = []

    return UserSummaryResponse(
        id=user.id,
        email=user.email,
        first_name=user.first_name,
        last_name=user.last_name,
        phone=user.phone,
        is_active=user.is_active,
        is_verified=user.is_verified,
        totp_enabled=user.totp_enabled,
        last_login_at=user.last_login_at,
        avatar_file_id=user.avatar_file_id,
        roles=role_names,
        permissions=perm_codes,
        created_at=user.created_at,
    )


def merge_guest_cart(db: Session, user_id: int, guest_token: str | None) -> None:
    if not guest_token:
        return
    guest_cart = db.scalar(
        select(Cart)
        .options(selectinload(Cart.items))
        .where(Cart.guest_token == guest_token, Cart.status == "active")
    )
    if guest_cart is None or not guest_cart.items:
        return

    user_cart = db.scalar(
        select(Cart)
        .options(selectinload(Cart.items))
        .where(Cart.user_id == user_id, Cart.status == "active")
    )
    if user_cart is None:
        guest_cart.user_id = user_id
        guest_cart.guest_token = None
        db.flush()
        return

    existing_map = {(item.product_id, item.variant_id): item for item in user_cart.items}
    for g_item in list(guest_cart.items):
        key = (g_item.product_id, g_item.variant_id)
        if key in existing_map:
            existing_map[key].quantity += g_item.quantity
        else:
            db.add(
                CartItem(
                    cart_id=user_cart.id,
                    product_id=g_item.product_id,
                    variant_id=g_item.variant_id,
                    quantity=g_item.quantity,
                    unit_price_snapshot=g_item.unit_price_snapshot,
                )
            )
    if user_cart.coupon_id is None and guest_cart.coupon_id is not None:
        user_cart.coupon_id = guest_cart.coupon_id
    guest_cart.status = "merged"
    guest_cart.guest_token = None
    db.flush()


def _issue_session_and_tokens(
    db: Session,
    user: User,
    ctx: RequestContext,
    verification_token_preview: str | None = None,
) -> AuthTokensResponse:
    now = datetime.now(timezone.utc)
    session_id = uuid.uuid4().hex
    refresh_raw, jti, refresh_exp = create_refresh_token(user.id, session_id)
    access_raw, access_exp = create_access_token(user.id, session_id, user.role_names)

    session_obj = UserSession(
        id=session_id,
        user_id=user.id,
        ip_address=ctx.ip_address,
        user_agent=ctx.user_agent,
        is_active=True,
        expires_at=refresh_exp,
        last_seen_at=now,
    )
    db.add(session_obj)
    db.flush()

    db.add(
        RefreshToken(
            user_id=user.id,
            session_id=session_id,
            token_hash=hash_token(refresh_raw),
            jti=jti,
            is_revoked=False,
            expires_at=refresh_exp,
        )
    )
    db.flush()

    return AuthTokensResponse(
        access_token=access_raw,
        refresh_token=refresh_raw,
        expires_at=access_exp,
        refresh_expires_at=refresh_exp,
        session_id=session_id,
        user=build_user_summary(db, user),
        verification_token_preview=verification_token_preview,
    )


def register_user(db: Session, payload: RegisterRequest, ctx: RequestContext) -> AuthTokensResponse:
    roles_map = ensure_default_roles_and_permissions(db)
    email_norm = payload.email.strip().lower()
    existing = db.scalar(select(User).where(User.email == email_norm))
    if existing is not None:
        raise ConflictError("An account with this email address already exists.", code="EMAIL_ALREADY_REGISTERED")

    now = datetime.now(timezone.utc)
    user = User(
        email=email_norm,
        password_hash=hash_password(payload.password),
        first_name=payload.first_name.strip(),
        last_name=payload.last_name.strip(),
        phone=payload.phone.strip() if payload.phone else None,
        terms_accepted=payload.terms_accepted,
        terms_accepted_at=now,
        is_active=True,
        is_verified=False,
        last_login_at=now,
    )
    db.add(user)
    db.flush()

    customer_role = roles_map[ROLE_CUSTOMER]
    db.add(UserRole(user_id=user.id, role_id=customer_role.id))
    db.add(CustomerProfile(user_id=user.id, preferred_currency=settings.DEFAULT_CURRENCY))
    db.add(NotificationPreference(user_id=user.id))
    db.add(Wishlist(user_id=user.id, name="Saved Items"))
    db.flush()

    db.refresh(user)
    _ = [ur.role for ur in user.user_roles]

    raw_verify_token = generate_secure_token(24)
    db.add(
        EmailVerificationToken(
            user_id=user.id,
            token_hash=hash_token(raw_verify_token),
            is_used=False,
            expires_at=now + timedelta(hours=48),
        )
    )

    guest_token = payload.guest_cart_token or ctx.guest_cart_token
    merge_guest_cart(db, user.id, guest_token)

    verify_url = f"{settings.FRONTEND_URL}/verify-email?token={raw_verify_token}"
    create_and_dispatch_notification(
        db,
        notification_type="account_registration",
        user=user,
        context={"verification_token": raw_verify_token, "verify_url": verify_url},
    )

    record_audit_event(
        db,
        action_type="auth.register",
        resource_type="user",
        resource_id=user.id,
        actor=user,
        ip_address=ctx.ip_address,
        metadata={"email": user.email},
    )

    tokens = _issue_session_and_tokens(
        db,
        user,
        ctx,
        verification_token_preview=(
            raw_verify_token
            if (settings.EXPOSE_TOKEN_PREVIEW or settings.APP_ENV.strip().lower() == "testing")
            else None
        ),
    )
    db.commit()
    return tokens


def login_user(db: Session, payload: LoginRequest, ctx: RequestContext) -> AuthTokensResponse:
    email_norm = payload.email.strip().lower()
    stmt = (
        select(User)
        .options(selectinload(User.user_roles).selectinload(UserRole.role))
        .where(User.email == email_norm, User.deleted_at.is_(None))
    )
    user = db.scalar(stmt)
    now = datetime.now(timezone.utc)

    if user is None:
        db.add(
            LoginAttempt(
                user_id=None,
                email=email_norm,
                ip_address=ctx.ip_address,
                user_agent=ctx.user_agent,
                succeeded=False,
                failure_reason="account_not_found",
            )
        )
        record_audit_event(
            db,
            action_type="auth.login_failed",
            resource_type="user",
            actor_email=email_norm,
            ip_address=ctx.ip_address,
            outcome="failure",
            metadata={"reason": "account_not_found"},
        )
        db.commit()
        raise AuthenticationError("Invalid email address or password.")

    if not user.is_active:
        record_audit_event(
            db,
            action_type="auth.login_blocked",
            resource_type="user",
            resource_id=user.id,
            actor=user,
            ip_address=ctx.ip_address,
            outcome="denied",
            metadata={"reason": "account_deactivated"},
        )
        db.commit()
        raise AuthorizationError("This account has been deactivated.", code="ACCOUNT_DEACTIVATED")

    locked_until = _aware(user.locked_until)
    if user.is_locked and locked_until and locked_until > now:
        db.add(
            LoginAttempt(
                user_id=user.id,
                email=email_norm,
                ip_address=ctx.ip_address,
                user_agent=ctx.user_agent,
                succeeded=False,
                failure_reason="account_locked",
            )
        )
        db.commit()
        raise AuthorizationError("Account is temporarily locked due to repeated failed login attempts.", code="ACCOUNT_LOCKED")

    if not verify_password(payload.password, user.password_hash):
        user.failed_login_count += 1
        reason = "invalid_password"
        if user.failed_login_count >= settings.MAX_FAILED_LOGIN_ATTEMPTS:
            user.is_locked = True
            user.locked_until = now + timedelta(minutes=settings.ACCOUNT_LOCKOUT_MINUTES)
            reason = "account_locked_threshold_reached"
        db.add(
            LoginAttempt(
                user_id=user.id,
                email=email_norm,
                ip_address=ctx.ip_address,
                user_agent=ctx.user_agent,
                succeeded=False,
                failure_reason=reason,
            )
        )
        record_audit_event(
            db,
            action_type="auth.login_failed",
            resource_type="user",
            resource_id=user.id,
            actor=user,
            ip_address=ctx.ip_address,
            outcome="failure",
            metadata={"reason": reason, "failed_count": user.failed_login_count},
        )
        db.commit()
        raise AuthenticationError("Invalid email address or password.")

    if user.totp_enabled:
        if not user.totp_secret or not payload.totp_code:
            raise AuthenticationError("Two-factor authentication code is required.", code="TOTP_REQUIRED")
        if not verify_totp_code(user.totp_secret, payload.totp_code):
            db.add(
                LoginAttempt(
                    user_id=user.id,
                    email=email_norm,
                    ip_address=ctx.ip_address,
                    user_agent=ctx.user_agent,
                    succeeded=False,
                    failure_reason="invalid_totp",
                )
            )
            db.commit()
            raise AuthenticationError("Invalid two-factor authentication code.", code="INVALID_TOTP")

    user.failed_login_count = 0
    user.is_locked = False
    user.locked_until = None
    user.last_login_at = now

    db.add(
        LoginAttempt(
            user_id=user.id,
            email=email_norm,
            ip_address=ctx.ip_address,
            user_agent=ctx.user_agent,
            succeeded=True,
        )
    )

    guest_token = payload.guest_cart_token or ctx.guest_cart_token
    merge_guest_cart(db, user.id, guest_token)

    pref = db.scalar(select(NotificationPreference).where(NotificationPreference.user_id == user.id))
    if pref and pref.login_alert_enabled:
        create_and_dispatch_notification(
            db,
            notification_type="login_alert",
            user=user,
            context={"ip_address": ctx.ip_address},
        )

    record_audit_event(
        db,
        action_type="auth.login",
        resource_type="user",
        resource_id=user.id,
        actor=user,
        ip_address=ctx.ip_address,
    )

    tokens = _issue_session_and_tokens(db, user, ctx)
    db.commit()
    return tokens


def logout_user(db: Session, user: User, ctx: RequestContext) -> None:
    now = datetime.now(timezone.utc)
    if ctx.session_id:
        sess = db.get(UserSession, ctx.session_id)
        if sess and sess.user_id == user.id:
            sess.is_active = False
            sess.revoked_at = now
            sess.revoked_reason = "user_logout"
            for rt in sess.refresh_tokens:
                rt.is_revoked = True
                rt.revoked_at = now

    record_audit_event(
        db,
        action_type="auth.logout",
        resource_type="session",
        resource_id=ctx.session_id,
        actor=user,
        ip_address=ctx.ip_address,
    )
    db.commit()


def refresh_user_tokens(db: Session, raw_refresh_token: str, ctx: RequestContext) -> AuthTokensResponse:
    payload = decode_token(raw_refresh_token, expected_type="refresh")
    user_id = int(payload["sub"])
    session_id = str(payload["sid"])
    token_digest = hash_token(raw_refresh_token)
    now = datetime.now(timezone.utc)

    rt = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == token_digest))
    if rt is None or rt.is_revoked:
        raise AuthenticationError("Refresh token has been revoked or already rotated.", code="REFRESH_REVOKED")
    if (_aware(rt.expires_at) or now) < now:
        raise AuthenticationError("Refresh token has expired.", code="REFRESH_EXPIRED")

    sess = db.get(UserSession, session_id)
    if sess is None or not sess.is_active or (_aware(sess.expires_at) or now) < now:
        raise AuthenticationError("Session is no longer active.", code="SESSION_INACTIVE")

    user = db.scalar(
        select(User)
        .options(selectinload(User.user_roles).selectinload(UserRole.role))
        .where(User.id == user_id, User.deleted_at.is_(None))
    )
    if user is None or not user.is_active:
        raise AuthorizationError("Account is inactive.", code="ACCOUNT_DEACTIVATED")

    new_refresh_raw, new_jti, new_refresh_exp = create_refresh_token(user.id, session_id)
    new_access_raw, new_access_exp = create_access_token(user.id, session_id, user.role_names)

    rt.is_revoked = True
    rt.revoked_at = now
    rt.replaced_by_jti = new_jti

    sess.last_seen_at = now
    sess.expires_at = new_refresh_exp

    db.add(
        RefreshToken(
            user_id=user.id,
            session_id=session_id,
            token_hash=hash_token(new_refresh_raw),
            jti=new_jti,
            is_revoked=False,
            expires_at=new_refresh_exp,
        )
    )
    db.commit()

    return AuthTokensResponse(
        access_token=new_access_raw,
        refresh_token=new_refresh_raw,
        expires_at=new_access_exp,
        refresh_expires_at=new_refresh_exp,
        session_id=session_id,
        user=build_user_summary(db, user),
    )


def request_password_reset(db: Session, email: str, ctx: RequestContext) -> ForgotPasswordResponse:
    email_norm = email.strip().lower()
    user = db.scalar(select(User).where(User.email == email_norm, User.deleted_at.is_(None)))
    preview_token: str | None = None
    now = datetime.now(timezone.utc)

    if user is not None and user.is_active:
        raw_token = generate_secure_token(24)
        db.add(
            PasswordResetToken(
                user_id=user.id,
                token_hash=hash_token(raw_token),
                is_used=False,
                expires_at=now + timedelta(hours=1),
            )
        )
        reset_url = f"{settings.FRONTEND_URL}/reset-password?token={raw_token}"
        create_and_dispatch_notification(
            db,
            notification_type="password_reset",
            user=user,
            context={"reset_token": raw_token, "reset_url": reset_url},
        )
        record_audit_event(
            db,
            action_type="auth.password_reset_requested",
            resource_type="user",
            resource_id=user.id,
            actor=user,
            ip_address=ctx.ip_address,
        )
        if settings.EXPOSE_TOKEN_PREVIEW or settings.APP_ENV.strip().lower() == "testing":
            preview_token = raw_token
        db.commit()

    return ForgotPasswordResponse(
        message="If an active account matches that email, password recovery instructions have been sent.",
        reset_token_preview=preview_token,
    )


def confirm_password_reset(db: Session, payload: ResetPasswordRequest, ctx: RequestContext) -> None:
    now = datetime.now(timezone.utc)
    digest = hash_token(payload.token.strip())
    prt = db.scalar(select(PasswordResetToken).where(PasswordResetToken.token_hash == digest))
    if prt is None or prt.is_used or (_aware(prt.expires_at) or now) < now:
        raise AppException("Invalid or expired password reset token.", status_code=400, code="INVALID_RESET_TOKEN")

    user = db.get(User, prt.user_id)
    if user is None or not user.is_active:
        raise NotFoundError("Account not found.")

    user.password_hash = hash_password(payload.new_password)
    user.failed_login_count = 0
    user.is_locked = False
    user.locked_until = None
    prt.is_used = True
    prt.used_at = now

    active_sessions = db.scalars(
        select(UserSession).where(UserSession.user_id == user.id, UserSession.is_active.is_(True))
    ).all()
    for sess in active_sessions:
        sess.is_active = False
        sess.revoked_at = now
        sess.revoked_reason = "password_reset"

    create_and_dispatch_notification(db, notification_type="password_changed", user=user)
    record_audit_event(
        db,
        action_type="auth.password_reset_completed",
        resource_type="user",
        resource_id=user.id,
        actor=user,
        ip_address=ctx.ip_address,
    )
    db.commit()


def verify_email_token(db: Session, raw_token: str, ctx: RequestContext) -> None:
    now = datetime.now(timezone.utc)
    digest = hash_token(raw_token.strip())
    evt = db.scalar(select(EmailVerificationToken).where(EmailVerificationToken.token_hash == digest))
    if evt is None or evt.is_used or (_aware(evt.expires_at) or now) < now:
        raise AppException("Invalid or expired email verification token.", status_code=400, code="INVALID_VERIFICATION_TOKEN")

    user = db.get(User, evt.user_id)
    if user is None:
        raise NotFoundError("User not found.")

    user.is_verified = True
    evt.is_used = True
    evt.used_at = now

    create_and_dispatch_notification(db, notification_type="email_verification", user=user)
    record_audit_event(
        db,
        action_type="auth.email_verified",
        resource_type="user",
        resource_id=user.id,
        actor=user,
        ip_address=ctx.ip_address,
    )
    db.commit()


def change_user_password(db: Session, user: User, payload: ChangePasswordRequest, ctx: RequestContext) -> None:
    if not verify_password(payload.current_password, user.password_hash):
        raise AuthenticationError("Current password is incorrect.", code="INVALID_CURRENT_PASSWORD")

    now = datetime.now(timezone.utc)
    user.password_hash = hash_password(payload.new_password)

    other_sessions = db.scalars(
        select(UserSession).where(
            UserSession.user_id == user.id,
            UserSession.is_active.is_(True),
            UserSession.id != (ctx.session_id or ""),
        )
    ).all()
    for sess in other_sessions:
        sess.is_active = False
        sess.revoked_at = now
        sess.revoked_reason = "password_changed"

    create_and_dispatch_notification(db, notification_type="password_changed", user=user)
    record_audit_event(
        db,
        action_type="auth.password_changed",
        resource_type="user",
        resource_id=user.id,
        actor=user,
        ip_address=ctx.ip_address,
    )
    db.commit()


def list_user_sessions(db: Session, user: User, current_session_id: str | None) -> list[SessionResponse]:
    rows = db.scalars(
        select(UserSession)
        .where(UserSession.user_id == user.id)
        .order_by(UserSession.last_seen_at.desc())
    ).all()
    return [
        SessionResponse(
            id=row.id,
            ip_address=row.ip_address,
            user_agent=row.user_agent,
            is_active=row.is_active,
            is_current=(row.id == current_session_id),
            expires_at=row.expires_at,
            last_seen_at=row.last_seen_at,
            created_at=row.created_at,
        )
        for row in rows
    ]


def terminate_user_session(db: Session, user: User, session_id: str, ctx: RequestContext) -> None:
    sess = db.get(UserSession, session_id)
    if sess is None or sess.user_id != user.id:
        raise NotFoundError("Session not found.")
    now = datetime.now(timezone.utc)
    sess.is_active = False
    sess.revoked_at = now
    sess.revoked_reason = "terminated_by_user"
    for rt in sess.refresh_tokens:
        rt.is_revoked = True
        rt.revoked_at = now

    record_audit_event(
        db,
        action_type="auth.session_revoked",
        resource_type="session",
        resource_id=session_id,
        actor=user,
        ip_address=ctx.ip_address,
    )
    db.commit()


def setup_totp_for_user(db: Session, user: User) -> TotpSetupResponse:
    if user.totp_enabled:
        raise AppException(
            "Two-factor authentication is already enabled. Disable it first before enrolling a new secret.",
            status_code=400,
            code="TOTP_ALREADY_ENABLED",
        )
    secret = generate_totp_secret()
    user.totp_secret = secret
    db.commit()
    return TotpSetupResponse(
        secret=secret,
        provisioning_uri=get_totp_provisioning_uri(user.email, secret),
    )


def enable_totp_for_user(db: Session, user: User, code: str, ctx: RequestContext) -> None:
    if not user.totp_secret or not verify_totp_code(user.totp_secret, code):
        raise AppException("Invalid TOTP verification code.", status_code=400, code="INVALID_TOTP")
    user.totp_enabled = True
    record_audit_event(
        db,
        action_type="auth.totp_enabled",
        resource_type="user",
        resource_id=user.id,
        actor=user,
        ip_address=ctx.ip_address,
    )
    db.commit()


def disable_totp_for_user(db: Session, user: User, code: str, ctx: RequestContext) -> None:
    if not user.totp_enabled or not user.totp_secret:
        raise AppException(
            "Two-factor authentication is not currently enabled.",
            status_code=400,
            code="TOTP_NOT_ENABLED",
        )
    if not verify_totp_code(user.totp_secret, code):
        raise AppException("Invalid TOTP verification code.", status_code=400, code="INVALID_TOTP")
    user.totp_enabled = False
    user.totp_secret = None
    record_audit_event(
        db,
        action_type="auth.totp_disabled",
        resource_type="user",
        resource_id=user.id,
        actor=user,
        ip_address=ctx.ip_address,
    )
    db.commit()
