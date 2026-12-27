from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import RequestContext, get_current_user, get_db, get_request_context
from app.models.iam import User
from app.schemas.auth import (
    AuthTokensResponse,
    ChangePasswordRequest,
    ForgotPasswordRequest,
    ForgotPasswordResponse,
    LoginRequest,
    RefreshTokenRequest,
    RegisterRequest,
    ResetPasswordRequest,
    SessionResponse,
    TotpSetupResponse,
    TotpVerifyRequest,
    VerifyEmailRequest,
)
from app.schemas.common import MessageResponse
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/register", response_model=AuthTokensResponse, status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterRequest,
    db: Session = Depends(get_db),
    ctx: RequestContext = Depends(get_request_context),
) -> AuthTokensResponse:
    """Register a new customer account, dispatch email verification, and issue session tokens."""
    return auth_service.register_user(db, payload, ctx)


@router.post("/login", response_model=AuthTokensResponse)
def login(
    payload: LoginRequest,
    db: Session = Depends(get_db),
    ctx: RequestContext = Depends(get_request_context),
) -> AuthTokensResponse:
    """Authenticate an existing account with lockout enforcement, optional TOTP, and guest cart migration."""
    return auth_service.login_user(db, payload, ctx)


@router.post("/logout", response_model=MessageResponse)
def logout(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    ctx: RequestContext = Depends(get_request_context),
) -> MessageResponse:
    """Revoke the active user session and invalidate its refresh tokens."""
    auth_service.logout_user(db, user, ctx)
    return MessageResponse(message="Logged out successfully.")


@router.post("/refresh", response_model=AuthTokensResponse)
def refresh_tokens(
    payload: RefreshTokenRequest,
    db: Session = Depends(get_db),
    ctx: RequestContext = Depends(get_request_context),
) -> AuthTokensResponse:
    """Rotate refresh token and issue a fresh access token."""
    return auth_service.refresh_user_tokens(db, payload.refresh_token, ctx)


@router.post("/forgot-password", response_model=ForgotPasswordResponse)
def forgot_password(
    payload: ForgotPasswordRequest,
    db: Session = Depends(get_db),
    ctx: RequestContext = Depends(get_request_context),
) -> ForgotPasswordResponse:
    """Initiate password recovery email for an account."""
    return auth_service.request_password_reset(db, payload.email, ctx)


@router.post("/reset-password", response_model=MessageResponse)
def reset_password(
    payload: ResetPasswordRequest,
    db: Session = Depends(get_db),
    ctx: RequestContext = Depends(get_request_context),
) -> MessageResponse:
    """Confirm password reset using a valid reset token and revoke existing sessions."""
    auth_service.confirm_password_reset(db, payload, ctx)
    return MessageResponse(message="Password has been reset successfully.")


@router.post("/verify-email", response_model=MessageResponse)
def verify_email(
    payload: VerifyEmailRequest,
    db: Session = Depends(get_db),
    ctx: RequestContext = Depends(get_request_context),
) -> MessageResponse:
    """Confirm email address verification using token."""
    auth_service.verify_email_token(db, payload.token, ctx)
    return MessageResponse(message="Email address verified successfully.")


@router.post("/change-password", response_model=MessageResponse)
def change_password(
    payload: ChangePasswordRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    ctx: RequestContext = Depends(get_request_context),
) -> MessageResponse:
    """Update authenticated user's password and terminate other active sessions."""
    auth_service.change_user_password(db, user, payload, ctx)
    return MessageResponse(message="Password updated successfully.")


@router.get("/sessions", response_model=list[SessionResponse])
def get_sessions(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    ctx: RequestContext = Depends(get_request_context),
) -> list[SessionResponse]:
    """List sessions belonging to the authenticated account."""
    return auth_service.list_user_sessions(db, user, ctx.session_id)


@router.delete("/sessions/{session_id}", response_model=MessageResponse)
def delete_session(
    session_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    ctx: RequestContext = Depends(get_request_context),
) -> MessageResponse:
    """Revoke a specific session belonging to the authenticated account."""
    auth_service.terminate_user_session(db, user, session_id, ctx)
    return MessageResponse(message="Session terminated.")


@router.post("/totp/setup", response_model=TotpSetupResponse)
def setup_totp(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TotpSetupResponse:
    """Generate a TOTP secret and otpauth URI for optional two-factor authentication."""
    return auth_service.setup_totp_for_user(db, user)


@router.post("/totp/enable", response_model=MessageResponse)
def enable_totp(
    payload: TotpVerifyRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    ctx: RequestContext = Depends(get_request_context),
) -> MessageResponse:
    """Verify code and enable TOTP two-factor authentication."""
    auth_service.enable_totp_for_user(db, user, payload.code, ctx)
    return MessageResponse(message="Two-factor authentication enabled.")


@router.post("/totp/disable", response_model=MessageResponse)
def disable_totp(
    payload: TotpVerifyRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    ctx: RequestContext = Depends(get_request_context),
) -> MessageResponse:
    """Disable TOTP two-factor authentication."""
    auth_service.disable_totp_for_user(db, user, payload.code, ctx)
    return MessageResponse(message="Two-factor authentication disabled.")
