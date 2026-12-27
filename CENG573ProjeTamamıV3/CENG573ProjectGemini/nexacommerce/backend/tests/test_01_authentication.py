from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

import pyotp
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.iam import User, UserSession
from tests.conftest import (
    TEST_ALICE_CRED,
    TEST_BOB_CRED,
    TEST_ROOT_CRED,
    login_headers,
    tc,
)

CLARA_CRED = os.environ.get("NEXA_TEST_CLARA_CRED", "Password123")
MISMATCH_CRED = os.environ.get("NEXA_TEST_MISMATCH_CRED", "Mismatch999")
NEW_ALICE_CRED = os.environ.get("NEXA_TEST_NEW_ALICE_CRED", "NewAlicePassword99!")
WRONG_CRED = os.environ.get("NEXA_TEST_WRONG_CRED", "WrongPassword1")


def test_registration_and_email_verification(client: TestClient) -> None:
    # Reject mismatched passwords
    bad = client.post(
        "/api/v1/auth/register",
        json={
            "first_name": "Clara",
            "last_name": "Oswald",
            "email": "clara@nexacommerce.demo",
            "password": CLARA_CRED,
            "password_confirmation": MISMATCH_CRED,
            "terms_accepted": True,
        },
    )
    tc.assertEqual(bad.status_code, 422)

    # Valid registration
    res = client.post(
        "/api/v1/auth/register",
        json={
            "first_name": "Clara",
            "last_name": "Oswald",
            "email": "clara@nexacommerce.demo",
            "password": CLARA_CRED,
            "password_confirmation": CLARA_CRED,
            "phone": "+1-555-0199",
            "terms_accepted": True,
        },
    )
    tc.assertEqual(res.status_code, 201, res.text)
    body = res.json()
    tc.assertEqual(body["user"]["email"], "clara@nexacommerce.demo")
    tc.assertIs(body["user"]["is_verified"], False)
    tc.assertIn("customer", body["user"]["roles"])
    verify_code = body["verification_token_preview"]
    tc.assertTrue(bool(verify_code))

    # Verify email
    v_res = client.post("/api/v1/auth/verify-email", json={"token": verify_code})
    tc.assertEqual(v_res.status_code, 200)

    me = client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {body['access_token']}"})
    tc.assertEqual(me.status_code, 200)
    tc.assertIs(me.json()["is_verified"], True)


def test_login_logout_refresh_and_replay_protection(
    client: TestClient, seeded_accounts: dict[str, User]
) -> None:
    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": "alice@nexacommerce.demo", "password": TEST_ALICE_CRED},
    )
    tc.assertEqual(login_res.status_code, 200)
    tokens = login_res.json()
    refresh_val = tokens["refresh_token"]

    # Rotate refresh token
    ref_res = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_val})
    tc.assertEqual(ref_res.status_code, 200)
    new_tokens = ref_res.json()
    tc.assertNotEqual(new_tokens["refresh_token"], refresh_val)

    # Replay of old refresh token must fail
    replay = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_val})
    tc.assertEqual(replay.status_code, 401)

    # Logout revokes active session
    headers = {"Authorization": f"Bearer {new_tokens['access_token']}"}
    out = client.post("/api/v1/auth/logout", headers=headers)
    tc.assertEqual(out.status_code, 200)

    after_logout = client.get("/api/v1/users/me", headers=headers)
    tc.assertEqual(after_logout.status_code, 401)


def test_password_reset_lifecycle(client: TestClient, seeded_accounts: dict[str, User]) -> None:
    forgot = client.post("/api/v1/auth/forgot-password", json={"email": "alice@nexacommerce.demo"})
    tc.assertEqual(forgot.status_code, 200)
    reset_code = forgot.json()["reset_token_preview"]
    tc.assertTrue(bool(reset_code))

    reset = client.post(
        "/api/v1/auth/reset-password",
        json={
            "token": reset_code,
            "new_password": NEW_ALICE_CRED,
            "password_confirmation": NEW_ALICE_CRED,
        },
    )
    tc.assertEqual(reset.status_code, 200)

    # Old password fails, new password succeeds
    old_login = client.post(
        "/api/v1/auth/login",
        json={"email": "alice@nexacommerce.demo", "password": TEST_ALICE_CRED},
    )
    tc.assertEqual(old_login.status_code, 401)

    new_login = client.post(
        "/api/v1/auth/login",
        json={"email": "alice@nexacommerce.demo", "password": NEW_ALICE_CRED},
    )
    tc.assertEqual(new_login.status_code, 200)


def test_session_expiration_and_account_deactivation_and_lockout(
    client: TestClient, db_session: Session, seeded_accounts: dict[str, User]
) -> None:
    # 1. Session expiration check
    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": "bob@nexacommerce.demo", "password": TEST_BOB_CRED},
    )
    tc.assertEqual(login_res.status_code, 200)
    sid = login_res.json()["session_id"]
    headers = {"Authorization": f"Bearer {login_res.json()['access_token']}"}

    sess_row = db_session.get(UserSession, sid)
    tc.assertIsNotNone(sess_row)
    if sess_row is not None:
        sess_row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=5)
    db_session.commit()

    expired_req = client.get("/api/v1/users/me", headers=headers)
    tc.assertEqual(expired_req.status_code, 401)
    tc.assertEqual(expired_req.json()["error"]["code"], "SESSION_EXPIRED")

    # 2. Failed login lockout after 5 consecutive failures
    for _ in range(5):
        fail_res = client.post(
            "/api/v1/auth/login",
            json={"email": "bob@nexacommerce.demo", "password": WRONG_CRED},
        )
        tc.assertEqual(fail_res.status_code, 401)

    locked_res = client.post(
        "/api/v1/auth/login",
        json={"email": "bob@nexacommerce.demo", "password": TEST_BOB_CRED},
    )
    tc.assertEqual(locked_res.status_code, 403)
    tc.assertEqual(locked_res.json()["error"]["code"], "ACCOUNT_LOCKED")

    # 3. Account deactivation blocks access
    alice_headers = login_headers(client, "alice@nexacommerce.demo", TEST_ALICE_CRED)
    super_headers = login_headers(client, "root@nexacommerce.demo", TEST_ROOT_CRED)
    alice = seeded_accounts["customer1"]

    deact = client.patch(
        f"/api/v1/superadmin/admins/{alice.id}",
        headers=super_headers,
        json={"is_active": False},
    )
    tc.assertEqual(deact.status_code, 200)

    blocked = client.get("/api/v1/users/me", headers=alice_headers)
    tc.assertIn(blocked.status_code, (401, 403))


def test_optional_totp_enrollment_and_login(
    client: TestClient, seeded_accounts: dict[str, User]
) -> None:
    headers = login_headers(client, "alice@nexacommerce.demo", TEST_ALICE_CRED)
    setup_res = client.post("/api/v1/auth/totp/setup", headers=headers)
    tc.assertEqual(setup_res.status_code, 200)
    totp_key = setup_res.json()["secret"]

    code = pyotp.TOTP(totp_key).now()
    en_res = client.post("/api/v1/auth/totp/enable", headers=headers, json={"code": code})
    tc.assertEqual(en_res.status_code, 200)

    # Re-running setup while TOTP is already enabled must be rejected without disabling 2FA
    re_setup = client.post("/api/v1/auth/totp/setup", headers=headers)
    tc.assertEqual(re_setup.status_code, 400)
    tc.assertEqual(re_setup.json()["error"]["code"], "TOTP_ALREADY_ENABLED")

    # Login without TOTP code now prompts TOTP_REQUIRED
    no_totp = client.post(
        "/api/v1/auth/login",
        json={"email": "alice@nexacommerce.demo", "password": TEST_ALICE_CRED},
    )
    tc.assertEqual(no_totp.status_code, 401)
    tc.assertEqual(no_totp.json()["error"]["code"], "TOTP_REQUIRED")

    # Login with valid TOTP succeeds
    with_totp = client.post(
        "/api/v1/auth/login",
        json={
            "email": "alice@nexacommerce.demo",
            "password": TEST_ALICE_CRED,
            "totp_code": pyotp.TOTP(totp_key).now(),
        },
    )
    tc.assertEqual(with_totp.status_code, 200)

    # Disabling TOTP rejects wrong code and succeeds with valid code
    bad_disable = client.post("/api/v1/auth/totp/disable", headers=headers, json={"code": "000000"})
    tc.assertEqual(bad_disable.status_code, 400)

    ok_disable = client.post(
        "/api/v1/auth/totp/disable",
        headers=headers,
        json={"code": pyotp.TOTP(totp_key).now()},
    )
    tc.assertEqual(ok_disable.status_code, 200)
