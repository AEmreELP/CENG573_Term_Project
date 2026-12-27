import re
from datetime import timedelta

import pyotp
from sqlalchemy import select, update

from app.core.security import now
from app.models import Notification, User, UserSession
from tests.conftest import PASSWORD, Actor

REGISTRATION = {"first_name": "New", "last_name": "Person", "email": "new@test.example", "password": PASSWORD,
                "password_confirmation": PASSWORD, "accept_terms": True}


def token_from_mail(db, kind):
    body = db.scalar(select(Notification.body).where(Notification.kind == kind).order_by(Notification.id.desc()))
    return re.search(r"token=([\w-]+)", body).group(1)


def login(client, email, password=PASSWORD, **extra):
    return client.post("/api/v1/auth/login", json={"email": email, "password": password, **extra})


def test_registration_verification_and_login(client, db):
    response = client.post("/api/v1/auth/register", json=REGISTRATION)
    assert response.status_code == 201
    assert response.json()["roles"] == ["customer"] and not response.json()["email_verified"]
    assert client.post("/api/v1/auth/register", json=REGISTRATION).status_code == 409
    token = token_from_mail(db, "email_verification")
    assert client.post("/api/v1/auth/verify-email", json={"token": token}).status_code == 200
    assert client.post("/api/v1/auth/verify-email", json={"token": token}).status_code == 422  # single use
    ok = login(client, "new@test.example")
    assert ok.json()["user"]["email_verified"] is True
    assert ok.json()["refresh_token"] is None and "nexa_refresh" in ok.cookies


def test_registration_validation(client):
    for change in ({"password": "weak", "password_confirmation": "weak"}, {"password_confirmation": "Other12345!"},
                   {"accept_terms": False}, {"email": "nope"}, {"is_admin": True}):
        response = client.post("/api/v1/auth/register", json={**REGISTRATION, **change})
        assert response.status_code == 422, change
        assert response.json()["error"]["code"] == "validation_error"


def test_logout_revokes_access(customer):
    customer.get("/users/me")
    customer.post("/auth/logout")
    customer.get("/users/me", 401)


def test_refresh_rotation_and_reuse_detection(customer, client):
    first = customer.refresh_token
    rotated = client.post("/api/v1/auth/refresh", json={"refresh_token": first}, headers={"X-Client": "api"})
    assert rotated.status_code == 200 and rotated.json()["refresh_token"] != first
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": first}).status_code == 401
    # Reuse of an old token kills the whole session, including the newest token.
    newest = rotated.json()["refresh_token"]
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": newest}).status_code == 401
    customer.get("/users/me", 401)


def test_expired_session(customer, db):
    db.execute(update(UserSession).values(expires_at=now() - timedelta(seconds=1)))
    db.commit()
    customer.get("/users/me", 401)


def test_password_reset_revokes_sessions(customer, client, db):
    for email in (customer.email, "ghost@test.example"):
        assert client.post("/api/v1/auth/forgot-password", json={"email": email}).status_code == 200
    token = token_from_mail(db, "password_reset")
    body = {"token": token, "password": "Fresh-Password-9"}
    assert client.post("/api/v1/auth/reset-password", json=body).status_code == 200
    customer.get("/users/me", 401)
    assert login(client, customer.email).status_code == 401
    assert login(client, customer.email, "Fresh-Password-9").status_code == 200


def test_lockout_after_repeated_failures(customer, client, db):
    for _ in range(5):
        assert login(client, customer.email, "Wrong-Password-1").status_code == 401
    assert login(client, customer.email).json()["error"]["code"] == "account_locked"
    assert db.get(User, customer.id).locked_until > now()


def test_deactivation(customer, admin, client):
    admin.patch(f"/admin/users/{customer.id}", {"is_active": False})
    customer.get("/users/me", 401)
    assert login(client, customer.email).json()["error"]["code"] == "account_inactive"


def test_totp(customer, client):
    secret = customer.post("/auth/totp/setup")["secret"]
    customer.post("/auth/totp/enable", {"otp": pyotp.TOTP(secret).now()})
    assert login(client, customer.email).json()["error"]["code"] == "otp_required"
    next_code = pyotp.TOTP(secret).at(now() + timedelta(seconds=30))
    assert login(client, customer.email, otp=next_code).status_code == 200
    assert login(client, customer.email, otp=next_code).status_code == 401  # replay


def test_session_list_and_termination(customer):
    other = Actor("second@test.example")
    sessions = customer.get("/auth/sessions")
    assert len(sessions) == 1 and sessions[0]["current"]
    other.call("DELETE", f"/auth/sessions/{sessions[0]['id']}", 404)  # not theirs
    customer.call("DELETE", f"/auth/sessions/{sessions[0]['id']}", 204)
    customer.get("/users/me", 401)
