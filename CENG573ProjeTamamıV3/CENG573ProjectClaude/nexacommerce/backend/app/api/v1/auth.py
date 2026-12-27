import pyotp
from fastapi import APIRouter, Cookie, Depends, Header, Request, Response
from sqlalchemy.orm import Session

from app.api.deps import Principal, require_principal
from app.core import redis, security
from app.core.config import settings
from app.core.db import get_db
from app.core.errors import Invalid, NotFound, TooManyRequests, Unauthorized
from app.models import User, UserSession
from app.schemas import common as s
from app.schemas.responses import TokenOut, UserOut
from app.services import audit, auth, cart

router = APIRouter(prefix="/auth", tags=["Authentication"])
COOKIE = "nexa_refresh"


def user_out(user: User) -> dict:
    return {"id": user.id, "email": user.email, "first_name": user.first_name, "last_name": user.last_name,
            "phone": user.phone, "is_active": user.is_active, "email_verified": bool(user.email_verified_at),
            "totp_enabled": user.totp_enabled, "roles": sorted(user.role_names),
            "permissions": sorted(user.permission_codes)}


def client_ip(request: Request) -> str:
    # Uvicorn runs with --proxy-headers behind Nginx, so this is the real client address.
    return request.client.host if request.client else "unknown"


def throttle(request: Request, scope: str) -> None:
    if redis.over_rate_limit(f"{scope}:{client_ip(request)}", settings.LOGIN_RATE_LIMIT_PER_MINUTE):
        raise TooManyRequests("Too many requests. Please wait a minute.")


def token_response(response: Response, user, access: str, refresh: str, client: str | None) -> dict:
    response.set_cookie(COOKIE, refresh, httponly=True, secure=settings.COOKIE_SECURE, samesite="strict",
                        path="/api/v1/auth", max_age=settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS * 86400)
    # Browsers keep the refresh token in the HttpOnly cookie only; API clients opt in to receive it.
    return {"access_token": access, "token_type": "bearer",  # nosec B105 - OAuth token type, not a secret
            "user": user_out(user),
            "refresh_token": refresh if client == "api" else None}


@router.post("/register", status_code=201, response_model=UserOut)
def register(body: s.Register, request: Request, db: Session = Depends(get_db),
             x_cart_token: str | None = Header(None)):
    throttle(request, "register")
    user = auth.register(db, body)
    cart.merge_guest_cart(db, user, x_cart_token)
    db.commit()
    redis.wake_worker()
    return user_out(user)


@router.post("/login", response_model=TokenOut)
def login(body: s.Login, request: Request, response: Response, db: Session = Depends(get_db),
          x_cart_token: str | None = Header(None), x_client: str | None = Header(None),
          user_agent: str | None = Header(None)):
    throttle(request, "login")
    user, access, refresh = auth.login(db, body.email, body.password, body.otp, client_ip(request), user_agent)
    cart.merge_guest_cart(db, user, x_cart_token)
    db.commit()
    return token_response(response, user, access, refresh, x_client)


@router.post("/refresh", response_model=TokenOut)
def refresh(response: Response, body: s.Refresh | None = None, db: Session = Depends(get_db),
            nexa_refresh: str | None = Cookie(None), x_client: str | None = Header(None)):
    token = (body.refresh_token if body else None) or nexa_refresh
    if not token:
        raise Unauthorized("Please sign in.", code="invalid_refresh_token")
    user, access, new = auth.refresh(db, token)
    db.commit()
    return token_response(response, user, access, new, x_client)


@router.post("/logout", response_model=s.Message)
def logout(response: Response, principal: Principal = Depends(require_principal), db: Session = Depends(get_db)):
    principal.session.revoked_at = security.now()
    audit.record(db, principal.user, "auth.logout", "session", principal.session.id)
    db.commit()
    response.delete_cookie(COOKIE, path="/api/v1/auth")
    return {"message": "Signed out."}


@router.post("/forgot-password", response_model=s.Message)
def forgot(body: s.Email, request: Request, db: Session = Depends(get_db)):
    throttle(request, "forgot")
    auth.forgot_password(db, body.email)
    db.commit()
    redis.wake_worker()
    return {"message": "If the account exists, a reset link has been sent."}


@router.post("/reset-password", response_model=s.Message)
def reset(body: s.ResetPassword, db: Session = Depends(get_db)):
    auth.reset_password(db, body.token, body.password)
    db.commit()
    return {"message": "Password updated. Please sign in."}


@router.post("/verify-email", response_model=s.Message)
def verify(body: s.Token, db: Session = Depends(get_db)):
    auth.verify_email(db, body.token)
    db.commit()
    return {"message": "Email verified."}


@router.post("/resend-verification", response_model=s.Message)
def resend(request: Request, principal: Principal = Depends(require_principal), db: Session = Depends(get_db)):
    throttle(request, "resend")
    if not principal.user.email_verified_at:
        auth.send_verification(db, principal.user)
        db.commit()
    return {"message": "Verification email sent."}


@router.post("/change-password", response_model=s.Message)
def change_password(body: s.ChangePassword, principal: Principal = Depends(require_principal),
                    db: Session = Depends(get_db)):
    auth.change_password(db, principal.user, principal.session.id, body.current_password, body.new_password)
    db.commit()
    return {"message": "Password changed. Other sessions were signed out."}


@router.get("/me", response_model=UserOut)
def me(principal: Principal = Depends(require_principal)):
    return user_out(principal.user)


@router.get("/sessions")
def sessions(principal: Principal = Depends(require_principal), db: Session = Depends(get_db)):
    return [{"id": x.id, "ip_address": x.ip_address, "user_agent": x.user_agent,
             "created_at": x.created_at.isoformat(), "last_seen_at": x.last_seen_at.isoformat(),
             "current": x.id == principal.session.id} for x in auth.active_sessions(db, principal.user.id)]


@router.delete("/sessions/{session_id}", status_code=204)
def end_session(session_id: int, principal: Principal = Depends(require_principal), db: Session = Depends(get_db)):
    session = db.get(UserSession, session_id) if session_id < 2**31 else None
    if not session or session.user_id != principal.user.id:
        raise NotFound("Session was not found.")
    session.revoked_at = session.revoked_at or security.now()
    audit.record(db, principal.user, "auth.session_revoked", "session", session.id)
    db.commit()


@router.post("/totp/setup")
def totp_setup(principal: Principal = Depends(require_principal), db: Session = Depends(get_db)):
    user = principal.user
    if user.totp_enabled:
        raise Invalid("Two-factor authentication is already enabled.")
    secret = pyotp.random_base32()
    user.totp_secret = security.encrypt(secret)
    db.commit()
    return {"secret": secret,
            "uri": pyotp.TOTP(secret).provisioning_uri(user.email, issuer_name=settings.APP_NAME)}


@router.post("/totp/{action}", response_model=s.Message)
def totp_toggle(action: str, body: s.Otp, principal: Principal = Depends(require_principal),
                db: Session = Depends(get_db)):
    user = principal.user
    if action not in ("enable", "disable"):
        raise NotFound("Unknown action.")
    if not user.totp_secret or (step := auth.verify_totp(user, body.otp)) is None:
        raise Invalid("Invalid one-time code.", code="invalid_otp")
    user.totp_last_step, user.totp_enabled = step, action == "enable"
    if action == "disable":
        user.totp_secret = None
    audit.record(db, user, f"auth.totp_{action}", "user", user.id)
    db.commit()
    return {"message": f"Two-factor authentication {action}d."}
