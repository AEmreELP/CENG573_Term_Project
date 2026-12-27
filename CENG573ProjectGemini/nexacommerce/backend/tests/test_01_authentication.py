from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pyotp
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.iam import User, UserSession
from tests.conftest import login_headers


def test_registration_and_email_verification(client: TestClient) -> None:
    # Reject mismatched passwords
    bad = client.post(
        "/api/v1/auth/register",
        json={
            "first_name": "Clara",
            "last_name": "Oswald",
            "email": "clara@nexacommerce.demo",
            "password": "Password123",
            "password_confirmation": "Mismatch999",
            "terms_accepted": True,
        },
    )
    assert bad.status_code == 422

    # Valid registration
    res = client.post(
        "/api/v1/auth/register",
        json={
            "first_name": "Clara",
            "last_name": "Oswald",
            "email": "clara@nexacommerce.demo",
            "password": "Password123",
            "password_confirmation": "Password123",
            "phone": "+1-555-0199",
            "terms_accepted": True,
        },
    )
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["user"]["email"] == "clara@nexacommerce.demo"
    assert body["user"]["is_verified"] is False
    assert "customer" in body["user"]["roles"]
    verify_token = body["verification_token_preview"]
    assert verify_token

    # Verify email
    v_res = client.post("/api/v1/auth/verify-email", json={"token": verify_token})
    assert v_res.status_code == 200

    me = client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert me.status_code == 200
    assert me.json()["is_verified"] is True


def test_login_logout_refresh_and_replay_protection(
    client: TestClient, seeded_accounts: dict[str, User]
) -> None:
    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": "alice@nexacommerce.demo", "password": "AlicePass123!"},
    )
    assert login_res.status_code == 200
    tokens = login_res.json()
    access_token = tokens["access_token"]
    refresh_token = tokens["refresh_token"]

    # Rotate refresh token
    ref_res = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_token})
    assert ref_res.status_code == 200
    new_tokens = ref_res.json()
    assert new_tokens["refresh_token"] != refresh_token

    # Replay of old refresh token must fail
    replay = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_token})
    assert replay.status_code == 401

    # Logout revokes active session
    headers = {"Authorization": f"Bearer {new_tokens['access_token']}"}
    out = client.post("/api/v1/auth/logout", headers=headers)
    assert out.status_code == 200

    after_logout = client.get("/api/v1/users/me", headers=headers)
    assert after_logout.status_code == 401


def test_password_reset_lifecycle(client: TestClient, seeded_accounts: dict[str, User]) -> None:
    forgot = client.post("/api/v1/auth/forgot-password", json={"email": "alice@nexacommerce.demo"})
    assert forgot.status_code == 200
    reset_token = forgot.json()["reset_token_preview"]
    assert reset_token

    reset = client.post(
        "/api/v1/auth/reset-password",
        json={
            "token": reset_token,
            "new_password": "NewAlicePassword99!",
            "password_confirmation": "NewAlicePassword99!",
        },
    )
    assert reset.status_code == 200

    # Old password fails, new password succeeds
    old_login = client.post("/api/v1/auth/login", json={"email": "alice@nexacommerce.demo", "password": "AlicePass123!"})
    assert old_login.status_code == 401

    new_login = client.post(
        "/api/v1/auth/login",
        json={"email": "alice@nexacommerce.demo", "password": "NewAlicePassword99!"},
    )
    assert new_login.status_code == 200


def test_session_expiration_and_account_deactivation_and_lockout(
    client: TestClient, db_session: Session, seeded_accounts: dict[str, User]
) -> None:
    # 1. Session expiration check
    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": "bob@nexacommerce.demo", "password": "BobPass123!"},
    )
    assert login_res.status_code == 200
    sid = login_res.json()["session_id"]
    headers = {"Authorization": f"Bearer {login_res.json()['access_token']}"}

    sess_row = db_session.get(UserSession, sid)
    assert sess_row is not None
    sess_row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=5)
    db_session.commit()

    expired_req = client.get("/api/v1/users/me", headers=headers)
    assert expired_req.status_code == 401
    assert expired_req.json()["error"]["code"] == "SESSION_EXPIRED"

    # 2. Failed login lockout after 5 consecutive failures
    for _ in range(5):
        fail_res = client.post("/api/v1/auth/login", json={"email": "bob@nexacommerce.demo", "password": "WrongPassword1"})
        assert fail_res.status_code == 401

    locked_res = client.post("/api/v1/auth/login", json={"email": "bob@nexacommerce.demo", "password": "BobPass123!"})
    assert locked_res.status_code == 403
    assert locked_res.json()["error"]["code"] == "ACCOUNT_LOCKED"

    # 3. Account deactivation blocks access
    alice_headers = login_headers(client, "alice@nexacommerce.demo", "AlicePass123!")
    super_headers = login_headers(client, "root@nexacommerce.demo", "RootPass123!")
    alice = seeded_accounts["customer1"]

    deact = client.patch(
        f"/api/v1/superadmin/admins/{alice.id}",
        headers=super_headers,
        json={"is_active": False},
    )
    assert deact.status_code == 200

    blocked = client.get("/api/v1/users/me", headers=alice_headers)
    assert blocked.status_code in (401, 403)


def test_optional_totp_enrollment_and_login(
    client: TestClient, seeded_accounts: dict[str, User]
) -> None:
    headers = login_headers(client, "alice@nexacommerce.demo", "AlicePass123!")
    setup_res = client.post("/api/v1/auth/totp/setup", headers=headers)
    assert setup_res.status_code == 200
    secret = setup_res.json()["secret"]

    code = pyotp.TOTP(secret).now()
    en_res = client.post("/api/v1/auth/totp/enable", headers=headers, json={"code": code})
    assert en_res.status_code == 200

    # Login without TOTP code now prompts TOTP_REQUIRED
    no_totp = client.post("/api/v1/auth/login", json={"email": "alice@nexacommerce.demo", "password": "AlicePass123!"})
    assert no_totp.status_code == 401
    assert no_totp.json()["error"]["code"] == "TOTP_REQUIRED"

    # Login with valid TOTP succeeds
    with_totp = client.post(
        "/api/v1/auth/login",
        json={"email": "alice@nexacommerce.demo", "password": "AlicePass123!", "totp_code": pyotp.TOTP(secret).now()},
    )
    assert with_totp.status_code == 200
