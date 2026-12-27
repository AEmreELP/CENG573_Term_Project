from datetime import timedelta
import secrets
from typing import Optional
import pyotp
from sqlalchemy.orm import Session
from app.core.config import get_settings
from app.core.deps import ensure_utc
from app.core.exceptions import AppError
from app.core.security import (
    create_access_token,
    generate_opaque_token,
    generate_totp_secret,
    hash_opaque_token,
    hash_password,
    utc_now,
    verify_password,
    verify_totp_code,
)
from app.integrations.email_service import send_templated_notification
from app.models.customer import CustomerProfile, NotificationPreference, Wishlist
from app.models.iam import (
    EmailVerificationToken,
    LoginAttempt,
    PasswordResetToken,
    Permission,
    RefreshToken,
    Role,
    User,
    UserSession,
)
from app.schemas.auth import (
    AuthTokenResponse,
    ChangePasswordRequest,
    LoginRequest,
    PasswordResetRequestOut,
    RegisterRequest,
    ResetPasswordRequest,
    TOTPSetupResponse,
    UserSummaryOut,
)
from app.services.audit_service import record_audit_event

DEFAULT_ROLE_DEFINITIONS: dict[str, tuple[str, list[tuple[str, str, str]]]] = {
    "guest": ("Unauthenticated storefront visitor", []),
    "customer": (
        "Registered storefront customer",
        [
            ("profile:manage_own", "Manage Own Profile", "customer"),
            ("orders:manage_own", "Create and View Own Orders", "orders"),
            ("reviews:manage_own", "Create and Edit Own Reviews", "catalog"),
            ("support:manage_own", "Create and Reply to Own Tickets", "support"),
        ],
    ),
    "admin": (
        "Storefront and operations administrator",
        [
            ("products:write", "Manage Products & Categories", "catalog"),
            ("inventory:write", "Manage Inventory", "inventory"),
            ("customers:read", "View Customer Accounts", "customers"),
            ("customers:write", "Update Customer Properties", "customers"),
            ("orders:write", "Manage Orders & Statuses", "orders"),
            ("returns:write", "Process Return Requests", "orders"),
            ("refunds:write", "Process Authorized Refunds", "finance"),
            ("coupons:write", "Manage Coupons & Promotions", "marketing"),
            ("reviews:moderate", "Moderate Product Reviews", "catalog"),
            ("support:respond", "Respond to Support Tickets", "support"),
            ("reports:export", "Generate Reports & Exports", "reports"),
            ("logs:operational", "View Operational Logs", "admin"),
        ],
    ),
    "super_admin": (
        "Platform super administrator with full governance rights",
        [
            ("admins:manage", "Manage Administrator Accounts", "superadmin"),
            ("roles:manage", "Manage Roles & Permissions", "superadmin"),
            ("settings:manage", "Manage System & Financial Settings", "superadmin"),
            ("integrations:manage", "Configure External Integrations", "superadmin"),
            ("sessions:revoke_any", "Revoke Any Active Session", "superadmin"),
            ("audit:read_all", "View System-Wide Audit Logs", "superadmin"),
            ("finance:reports", "View System-Wide Financial Reports", "superadmin"),
        ],
    ),
}


def ensure_default_roles_exist(db: Session) -> dict[str, Role]:
    existing_roles = {r.name: r for r in db.query(Role).all()}
    existing_perms = {p.code: p for p in db.query(Permission).all()}

    # Collect all permissions so super_admin inherits everything as well
    for role_name, (desc, perm_tuples) in DEFAULT_ROLE_DEFINITIONS.items():
        if role_name not in existing_roles:
            role_obj = Role(name=role_name, description=desc, is_system=True)
            db.add(role_obj)
            db.flush()
            existing_roles[role_name] = role_obj
        for code, pname, mod in perm_tuples:
            if code not in existing_perms:
                p_obj = Permission(code=code, name=pname, module=mod, description=pname)
                db.add(p_obj)
                db.flush()
                existing_perms[code] = p_obj

    for role_name, (_, perm_tuples) in DEFAULT_ROLE_DEFINITIONS.items():
        role_obj = existing_roles[role_name]
        current_codes = {p.code for p in role_obj.permissions}
        if role_name == "super_admin":
            for code, p_obj in existing_perms.items():
                if code not in current_codes:
                    role_obj.permissions.append(p_obj)
        else:
            for code, _, _ in perm_tuples:
                if code not in current_codes:
                    role_obj.permissions.append(existing_perms[code])
    db.flush()
    return existing_roles


def serialize_user_summary(user: User) -> UserSummaryOut:
    return UserSummaryOut(
        id=user.id,
        email=user.email,
        first_name=user.first_name,
        last_name=user.last_name,
        phone_number=user.phone_number,
        is_active=user.is_active,
        is_verified=user.is_verified,
        is_locked=user.is_locked,
        totp_enabled=user.totp_enabled,
        avatar_file_id=user.avatar_file_id,
        roles=sorted(user.role_names),
        permissions=sorted(user.permission_codes),
        last_login_at=user.last_login_at,
        created_at=user.created_at,
    )


def _issue_session_and_tokens(
    db: Session,
    user: User,
    ip_address: str,
    user_agent: str,
) -> AuthTokenResponse:
    settings = get_settings()
    now = utc_now()
    session_exp = now + timedelta(days=settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS)
    session = UserSession(
        user_id=user.id,
        session_token_jti=secrets.token_hex(16),
        ip_address=ip_address,
        user_agent=user_agent,
        is_active=True,
        expires_at=session_exp,
        last_seen_at=now,
    )
    db.add(session)
    db.flush()

    raw_refresh = generate_opaque_token(36)
    refresh_row = RefreshToken(
        user_id=user.id,
        session_id=session.id,
        token_hash=hash_opaque_token(raw_refresh),
        expires_at=session_exp,
    )
    db.add(refresh_row)
    db.flush()

    access_token, _ = create_access_token(
        user_id=user.id,
        session_id=session.id,
        roles=user.role_names,
    )
    return AuthTokenResponse(
        access_token=access_token,
        refresh_token=raw_refresh,
        expires_in=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        session_id=session.id,
        user=serialize_user_summary(user),
    )


def register_customer(
    db: Session,
    payload: RegisterRequest,
    *,
    request_id: str,
    ip_address: str,
    user_agent: str,
) -> AuthTokenResponse:
    normalized_email = payload.email.strip().lower()
    existing = db.query(User).filter(User.email == normalized_email).first()
    if existing is not None:
        raise AppError(409, "email_already_registered", "An account with this email address already exists.")

    roles_map = ensure_default_roles_exist(db)
    user = User(
        email=normalized_email,
        password_hash=hash_password(payload.password),
        first_name=payload.first_name.strip(),
        last_name=payload.last_name.strip(),
        phone_number=payload.phone_number.strip() if payload.phone_number else None,
        terms_accepted=payload.terms_accepted,
        is_active=True,
        is_verified=False,
        last_login_at=utc_now(),
    )
    user.roles.append(roles_map["customer"])
    db.add(user)
    db.flush()

    db.add(CustomerProfile(user_id=user.id))
    db.add(NotificationPreference(user_id=user.id))
    db.add(Wishlist(user_id=user.id, name="My Wishlist"))

    raw_verify_token = generate_opaque_token(24)
    db.add(
        EmailVerificationToken(
            user_id=user.id,
            token_hash=hash_opaque_token(raw_verify_token),
            expires_at=utc_now() + timedelta(hours=24),
        )
    )

    send_templated_notification(
        db,
        user_id=user.id,
        recipient_email=user.email,
        notification_type="registration",
        context={"first_name": user.first_name, "token": raw_verify_token},
    )

    record_audit_event(
        db,
        action_type="auth.register",
        resource_type="user",
        resource_id=user.id,
        actor=user,
        request_id=request_id,
        ip_address=ip_address,
        metadata={"email": user.email},
    )

    token_resp = _issue_session_and_tokens(
        db,
        user=user,
        ip_address=ip_address,
        user_agent=user_agent,
    )
    db.commit()
    return token_resp


def login_user(
    db: Session,
    payload: LoginRequest,
    *,
    request_id: str,
    ip_address: str,
    user_agent: str,
) -> AuthTokenResponse:
    settings = get_settings()
    now = utc_now()
    normalized_email = payload.email.strip().lower()
    user = db.query(User).filter(User.email == normalized_email, User.deleted_at.is_(None)).first()

    if user is None:
        db.add(
            LoginAttempt(
                user_id=None,
                email=normalized_email,
                ip_address=ip_address,
                user_agent=user_agent,
                succeeded=False,
                failure_reason="unknown_email",
            )
        )
        record_audit_event(
            db,
            action_type="auth.login_failed",
            resource_type="user",
            actor_role="guest",
            request_id=request_id,
            ip_address=ip_address,
            outcome="failure",
            metadata={"email": normalized_email, "reason": "unknown_email"},
        )
        db.commit()
        raise AppError(401, "invalid_credentials", "Invalid email address or password.")

    # Auto-unlock if lockout window elapsed
    if user.is_locked:
        locked_until = ensure_utc(user.locked_until)
        if locked_until is not None and locked_until <= now:
            user.is_locked = False
            user.locked_until = None
            user.failed_login_count = 0
        else:
            db.add(
                LoginAttempt(
                    user_id=user.id,
                    email=normalized_email,
                    ip_address=ip_address,
                    user_agent=user_agent,
                    succeeded=False,
                    failure_reason="account_locked",
                )
            )
            db.commit()
            raise AppError(
                403,
                "account_locked",
                "Account is temporarily locked due to repeated failed sign-in attempts.",
            )

    if not user.is_active:
        db.add(
            LoginAttempt(
                user_id=user.id,
                email=normalized_email,
                ip_address=ip_address,
                user_agent=user_agent,
                succeeded=False,
                failure_reason="account_deactivated",
            )
        )
        db.commit()
        raise AppError(403, "account_deactivated", "Your account has been deactivated.")

    if not verify_password(payload.password, user.password_hash):
        user.failed_login_count += 1
        reason = "invalid_password"
        if user.failed_login_count >= settings.MAX_FAILED_LOGIN_ATTEMPTS:
            user.is_locked = True
            user.locked_until = now + timedelta(minutes=settings.LOCKOUT_MINUTES)
            reason = "account_locked_threshold_reached"

        db.add(
            LoginAttempt(
                user_id=user.id,
                email=normalized_email,
                ip_address=ip_address,
                user_agent=user_agent,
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
            request_id=request_id,
            ip_address=ip_address,
            outcome="failure",
            metadata={"failed_login_count": user.failed_login_count, "locked": user.is_locked},
        )
        db.commit()
        if user.is_locked:
            raise AppError(
                403,
                "account_locked",
                "Too many failed login attempts. Your account has been temporarily locked.",
            )
        raise AppError(401, "invalid_credentials", "Invalid email address or password.")

    if user.totp_enabled:
        if not payload.totp_code or not verify_totp_code(user.totp_secret or "", payload.totp_code):
            db.add(
                LoginAttempt(
                    user_id=user.id,
                    email=normalized_email,
                    ip_address=ip_address,
                    user_agent=user_agent,
                    succeeded=False,
                    failure_reason="invalid_totp",
                )
            )
            db.commit()
            raise AppError(401, "totp_required_or_invalid", "A valid two-factor authentication code is required.")

    user.failed_login_count = 0
    user.is_locked = False
    user.locked_until = None
    user.last_login_at = now

    db.add(
        LoginAttempt(
            user_id=user.id,
            email=normalized_email,
            ip_address=ip_address,
            user_agent=user_agent,
            succeeded=True,
        )
    )

    if payload.guest_cart_token:
        from app.services.cart_service import merge_guest_cart_into_user

        merge_guest_cart_into_user(db, user=user, guest_token=payload.guest_cart_token)

    send_templated_notification(
        db,
        user_id=user.id,
        recipient_email=user.email,
        notification_type="login_alert",
        context={"first_name": user.first_name, "ip_address": ip_address},
    )

    record_audit_event(
        db,
        action_type="auth.login_succeeded",
        resource_type="user",
        resource_id=user.id,
        actor=user,
        request_id=request_id,
        ip_address=ip_address,
    )

    token_resp = _issue_session_and_tokens(db, user=user, ip_address=ip_address, user_agent=user_agent)
    db.commit()
    return token_resp


def refresh_user_tokens(
    db: Session,
    raw_refresh_token: str,
    *,
    request_id: str,
    ip_address: str,
) -> AuthTokenResponse:
    settings = get_settings()
    now = utc_now()
    token_hash = hash_opaque_token(raw_refresh_token)
    rt = db.query(RefreshToken).filter(RefreshToken.token_hash == token_hash).first()

    if rt is None or rt.revoked_at is not None:
        raise AppError(401, "invalid_refresh_token", "Refresh token is invalid or has already been rotated.")

    rt_exp = ensure_utc(rt.expires_at)
    if rt_exp is not None and rt_exp < now:
        rt.revoked_at = now
        db.commit()
        raise AppError(401, "refresh_token_expired", "Refresh token has expired.")

    session = db.query(UserSession).filter(UserSession.id == rt.session_id).first()
    if session is None or not session.is_active or session.revoked_at is not None:
        raise AppError(401, "session_revoked", "Session associated with refresh token is inactive.")

    user = db.query(User).filter(User.id == rt.user_id, User.deleted_at.is_(None)).first()
    if user is None or not user.is_active or user.is_locked:
        raise AppError(403, "account_unavailable", "User account is inactive or locked.")

    new_raw_refresh = generate_opaque_token(36)
    new_hash = hash_opaque_token(new_raw_refresh)
    new_exp = now + timedelta(days=settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS)

    rt.revoked_at = now
    rt.replaced_by_hash = new_hash
    session.expires_at = new_exp
    session.last_seen_at = now

    db.add(
        RefreshToken(
            user_id=user.id,
            session_id=session.id,
            token_hash=new_hash,
            expires_at=new_exp,
        )
    )
    access_token, _ = create_access_token(
        user_id=user.id,
        session_id=session.id,
        roles=user.role_names,
    )
    record_audit_event(
        db,
        action_type="auth.token_refreshed",
        resource_type="session",
        resource_id=session.id,
        actor=user,
        request_id=request_id,
        ip_address=ip_address,
    )
    db.commit()

    return AuthTokenResponse(
        access_token=access_token,
        refresh_token=new_raw_refresh,
        expires_in=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        session_id=session.id,
        user=serialize_user_summary(user),
    )


def logout_session(
    db: Session,
    user: User,
    session_id: int,
    *,
    request_id: str,
    ip_address: str,
) -> None:
    now = utc_now()
    session = (
        db.query(UserSession)
        .filter(UserSession.id == session_id, UserSession.user_id == user.id)
        .first()
    )
    if session is not None:
        session.is_active = False
        session.revoked_at = now
        db.query(RefreshToken).filter(
            RefreshToken.session_id == session.id,
            RefreshToken.revoked_at.is_(None),
        ).update({"revoked_at": now}, synchronize_session=False)

    record_audit_event(
        db,
        action_type="auth.logout",
        resource_type="session",
        resource_id=session_id,
        actor=user,
        request_id=request_id,
        ip_address=ip_address,
    )
    db.commit()


def request_password_reset(
    db: Session,
    email: str,
    *,
    request_id: str,
    ip_address: str,
) -> PasswordResetRequestOut:
    normalized = email.strip().lower()
    user = db.query(User).filter(User.email == normalized, User.deleted_at.is_(None)).first()

    if user is not None and user.is_active:
        raw_token = generate_opaque_token(24)
        db.add(
            PasswordResetToken(
                user_id=user.id,
                token_hash=hash_opaque_token(raw_token),
                expires_at=utc_now() + timedelta(minutes=30),
            )
        )
        send_templated_notification(
            db,
            user_id=user.id,
            recipient_email=user.email,
            notification_type="password_reset",
            context={"first_name": user.first_name, "token": raw_token},
        )
        record_audit_event(
            db,
            action_type="auth.password_reset_requested",
            resource_type="user",
            resource_id=user.id,
            actor=user,
            request_id=request_id,
            ip_address=ip_address,
        )
        db.commit()

    return PasswordResetRequestOut(
        message="If an account with that email exists, password reset instructions have been sent.",
    )


def confirm_password_reset(
    db: Session,
    payload: ResetPasswordRequest,
    *,
    request_id: str,
    ip_address: str,
) -> None:
    now = utc_now()
    t_hash = hash_opaque_token(payload.token.strip())
    reset_row = (
        db.query(PasswordResetToken)
        .filter(PasswordResetToken.token_hash == t_hash, PasswordResetToken.used_at.is_(None))
        .first()
    )
    if reset_row is None:
        raise AppError(400, "invalid_reset_token", "Password reset token is invalid or already used.")

    exp_at = ensure_utc(reset_row.expires_at)
    if exp_at is not None and exp_at < now:
        raise AppError(400, "expired_reset_token", "Password reset token has expired.")

    user = db.query(User).filter(User.id == reset_row.user_id, User.deleted_at.is_(None)).first()
    if user is None:
        raise AppError(404, "user_not_found", "Account not found.")

    reset_row.used_at = now
    user.password_hash = hash_password(payload.new_password)
    user.is_locked = False
    user.locked_until = None
    user.failed_login_count = 0

    # Revoke all active sessions on password reset
    db.query(UserSession).filter(
        UserSession.user_id == user.id, UserSession.is_active.is_(True)
    ).update({"is_active": False, "revoked_at": now}, synchronize_session=False)
    db.query(RefreshToken).filter(
        RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None)
    ).update({"revoked_at": now}, synchronize_session=False)

    send_templated_notification(
        db,
        user_id=user.id,
        recipient_email=user.email,
        notification_type="password_changed",
        context={"first_name": user.first_name},
    )
    record_audit_event(
        db,
        action_type="auth.password_reset_confirmed",
        resource_type="user",
        resource_id=user.id,
        actor=user,
        request_id=request_id,
        ip_address=ip_address,
    )
    db.commit()


def verify_email_token(
    db: Session,
    raw_token: str,
    *,
    request_id: str,
    ip_address: str,
) -> None:
    now = utc_now()
    t_hash = hash_opaque_token(raw_token.strip())
    v_row = (
        db.query(EmailVerificationToken)
        .filter(
            EmailVerificationToken.token_hash == t_hash,
            EmailVerificationToken.verified_at.is_(None),
        )
        .first()
    )
    if v_row is None:
        raise AppError(400, "invalid_verification_token", "Email verification token is invalid or already used.")

    exp_at = ensure_utc(v_row.expires_at)
    if exp_at is not None and exp_at < now:
        raise AppError(400, "expired_verification_token", "Email verification token has expired.")

    user = db.query(User).filter(User.id == v_row.user_id).first()
    if user is None:
        raise AppError(404, "user_not_found", "User account not found.")

    v_row.verified_at = now
    user.is_verified = True
    record_audit_event(
        db,
        action_type="auth.email_verified",
        resource_type="user",
        resource_id=user.id,
        actor=user,
        request_id=request_id,
        ip_address=ip_address,
    )
    db.commit()


def change_user_password(
    db: Session,
    user: User,
    payload: ChangePasswordRequest,
    *,
    current_session_id: Optional[int],
    request_id: str,
    ip_address: str,
) -> None:
    if not verify_password(payload.current_password, user.password_hash):
        raise AppError(400, "incorrect_current_password", "Current password is incorrect.")

    now = utc_now()
    user.password_hash = hash_password(payload.new_password)

    # Revoke other sessions while keeping current session active
    q = db.query(UserSession).filter(UserSession.user_id == user.id, UserSession.is_active.is_(True))
    if current_session_id is not None:
        q = q.filter(UserSession.id != current_session_id)
    for other_sess in q.all():
        other_sess.is_active = False
        other_sess.revoked_at = now
        db.query(RefreshToken).filter(
            RefreshToken.session_id == other_sess.id, RefreshToken.revoked_at.is_(None)
        ).update({"revoked_at": now}, synchronize_session=False)

    send_templated_notification(
        db,
        user_id=user.id,
        recipient_email=user.email,
        notification_type="password_changed",
        context={"first_name": user.first_name},
    )
    record_audit_event(
        db,
        action_type="auth.password_changed",
        resource_type="user",
        resource_id=user.id,
        actor=user,
        request_id=request_id,
        ip_address=ip_address,
    )
    db.commit()


def setup_user_totp(db: Session, user: User) -> TOTPSetupResponse:
    settings = get_settings()
    secret = generate_totp_secret()
    user.totp_secret = secret
    db.commit()
    uri = pyotp.TOTP(secret).provisioning_uri(name=user.email, issuer_name=settings.APP_NAME)
    return TOTPSetupResponse(secret=secret, otpauth_uri=uri)


def enable_user_totp(
    db: Session,
    user: User,
    code: str,
    *,
    request_id: str,
    ip_address: str,
) -> None:
    if not user.totp_secret or not verify_totp_code(user.totp_secret, code):
        raise AppError(400, "invalid_totp_code", "Invalid authenticator verification code.")
    user.totp_enabled = True
    record_audit_event(
        db,
        action_type="auth.totp_enabled",
        resource_type="user",
        resource_id=user.id,
        actor=user,
        request_id=request_id,
        ip_address=ip_address,
    )
    db.commit()


def disable_user_totp(
    db: Session,
    user: User,
    *,
    current_password: str,
    code: str,
    request_id: str,
    ip_address: str,
) -> None:
    if not user.totp_enabled or not user.totp_secret:
        raise AppError(400, "totp_not_enabled", "Two-factor authentication is not currently enabled.")
    if not verify_password(current_password, user.password_hash):
        raise AppError(401, "invalid_password", "Current password verification failed.")
    if not verify_totp_code(user.totp_secret, code):
        raise AppError(401, "invalid_totp_code", "Valid two-factor authenticator code is required to disable 2FA.")

    setattr(user, "totp_enabled", False)
    user.totp_secret = None
    record_audit_event(
        db,
        action_type="auth.totp_disabled",
        resource_type="user",
        resource_id=user.id,
        actor=user,
        request_id=request_id,
        ip_address=ip_address,
    )
    db.commit()
