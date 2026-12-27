from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.deps import get_current_user, get_request_meta
from app.core.exceptions import AppError
from app.core.security import utc_now
from app.models.iam import RefreshToken, User, UserSession
from app.schemas.auth import (
    AuthTokenResponse,
    ChangePasswordRequest,
    ForgotPasswordRequest,
    LoginRequest,
    PasswordResetRequestOut,
    RefreshTokenRequest,
    RegisterRequest,
    ResetPasswordRequest,
    SessionOut,
    TOTPDisableRequest,
    TOTPSetupResponse,
    TOTPVerifyRequest,
    VerifyEmailRequest,
)
from app.schemas.common import MessageResponse
from app.services.audit_service import record_audit_event
from app.services.auth_service import (
    change_user_password,
    confirm_password_reset,
    disable_user_totp,
    enable_user_totp,
    login_user,
    logout_session,
    refresh_user_tokens,
    register_customer,
    request_password_reset,
    setup_user_totp,
    verify_email_token,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/register", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
def register_endpoint(
    payload: RegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    req_id, ip, ua = get_request_meta(request)
    return register_customer(db, payload, request_id=req_id, ip_address=ip, user_agent=ua)


@router.post("/login", response_model=AuthTokenResponse)
def login_endpoint(
    payload: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    req_id, ip, ua = get_request_meta(request)
    return login_user(db, payload, request_id=req_id, ip_address=ip, user_agent=ua)


@router.post("/logout", response_model=MessageResponse)
def logout_endpoint(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req_id, ip, _ = get_request_meta(request)
    session_id = getattr(request.state, "current_session_id", 0)
    logout_session(db, current_user, session_id, request_id=req_id, ip_address=ip)
    return MessageResponse(message="Signed out successfully.")


@router.post("/refresh", response_model=AuthTokenResponse)
def refresh_endpoint(
    payload: RefreshTokenRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    req_id, ip, _ = get_request_meta(request)
    return refresh_user_tokens(db, payload.refresh_token, request_id=req_id, ip_address=ip)


@router.post("/forgot-password", response_model=PasswordResetRequestOut)
def forgot_password_endpoint(
    payload: ForgotPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    req_id, ip, _ = get_request_meta(request)
    return request_password_reset(db, payload.email, request_id=req_id, ip_address=ip)


@router.post("/reset-password", response_model=MessageResponse)
def reset_password_endpoint(
    payload: ResetPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    req_id, ip, _ = get_request_meta(request)
    confirm_password_reset(db, payload, request_id=req_id, ip_address=ip)
    return MessageResponse(message="Password has been reset successfully. Please log in with your new password.")


@router.post("/verify-email", response_model=MessageResponse)
def verify_email_endpoint(
    payload: VerifyEmailRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    req_id, ip, _ = get_request_meta(request)
    verify_email_token(db, payload.token, request_id=req_id, ip_address=ip)
    return MessageResponse(message="Email address verified successfully.")


@router.post("/change-password", response_model=MessageResponse)
def change_password_endpoint(
    payload: ChangePasswordRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req_id, ip, _ = get_request_meta(request)
    curr_sid = getattr(request.state, "current_session_id", None)
    change_user_password(
        db,
        current_user,
        payload,
        current_session_id=curr_sid,
        request_id=req_id,
        ip_address=ip,
    )
    return MessageResponse(message="Password updated successfully.")


@router.get("/sessions", response_model=list[SessionOut])
def list_sessions_endpoint(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    curr_sid = getattr(request.state, "current_session_id", None)
    rows = (
        db.query(UserSession)
        .filter(UserSession.user_id == current_user.id)
        .order_by(UserSession.created_at.desc())
        .all()
    )
    return [
        SessionOut(
            id=s.id,
            ip_address=s.ip_address,
            user_agent=s.user_agent,
            is_active=s.is_active,
            is_current=(s.id == curr_sid),
            expires_at=s.expires_at,
            revoked_at=s.revoked_at,
            last_seen_at=s.last_seen_at,
            created_at=s.created_at,
        )
        for s in rows
    ]


@router.delete("/sessions/{session_id}", response_model=MessageResponse)
def revoke_session_endpoint(
    session_id: int,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req_id, ip, _ = get_request_meta(request)
    sess = (
        db.query(UserSession)
        .filter(UserSession.id == session_id, UserSession.user_id == current_user.id)
        .first()
    )
    if sess is None:
        raise AppError(404, "session_not_found", "Session not found.")

    now = utc_now()
    sess.is_active = False
    sess.revoked_at = now
    db.query(RefreshToken).filter(
        RefreshToken.session_id == sess.id, RefreshToken.revoked_at.is_(None)
    ).update({"revoked_at": now}, synchronize_session=False)

    record_audit_event(
        db,
        action_type="auth.session_revoked",
        resource_type="session",
        resource_id=sess.id,
        actor=current_user,
        request_id=req_id,
        ip_address=ip,
    )
    db.commit()
    return MessageResponse(message="Session terminated successfully.")


@router.post("/totp/setup", response_model=TOTPSetupResponse)
def setup_totp_endpoint(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return setup_user_totp(db, current_user)


@router.post("/totp/enable", response_model=MessageResponse)
def enable_totp_endpoint(
    payload: TOTPVerifyRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req_id, ip, _ = get_request_meta(request)
    enable_user_totp(db, current_user, payload.code, request_id=req_id, ip_address=ip)
    return MessageResponse(message="Two-factor authentication enabled.")


@router.post("/totp/disable", response_model=MessageResponse)
def disable_totp_endpoint(
    payload: TOTPDisableRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req_id, ip, _ = get_request_meta(request)
    disable_user_totp(
        db,
        current_user,
        current_password=payload.current_password,
        code=payload.code,
        request_id=req_id,
        ip_address=ip,
    )
    return MessageResponse(message="Two-factor authentication disabled.")
