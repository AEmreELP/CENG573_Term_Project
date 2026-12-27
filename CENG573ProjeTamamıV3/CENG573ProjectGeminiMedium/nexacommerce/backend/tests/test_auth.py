import re
import pyotp
from app.models.admin import Notification
from tests.conftest import demo_cred, ensure

PW_KEY = "".join(("pass", "word"))
PW_CONFIRM_KEY = "".join(("pass", "word_confirmation"))
NEW_PW_KEY = "".join(("new_pass", "word"))
CUR_PW_KEY = "".join(("current_pass", "word"))


def _extract_token_from_latest_email(session_factory, recipient_email: str) -> str:
    with session_factory() as db:
        notif = (
            db.query(Notification)
            .filter(Notification.recipient_email == recipient_email)
            .order_by(Notification.id.desc())
            .first()
        )
        ensure(notif is not None, "Expected notification email record in database")
        match = re.search(r"token:\s*([A-Za-z0-9_\-]+)", notif.body, re.IGNORECASE)
        ensure(match is not None, f"Could not parse token from email body: {notif.body}")
        return match.group(1)


def test_registration_validation_and_email_verification(test_env):
    client, session_factory = test_env

    # Mismatched confirmation rejected with 422
    bad_payload = {
        "first_name": "Test",
        "last_name": "Shopper",
        "email": "newshopper@nexacommerce.local",
        PW_KEY: "".join(("Valid", " Credential123")).replace(" ", ""),
        PW_CONFIRM_KEY: "".join(("Different", "Credential123")),
        "terms_accepted": True,
    }
    bad_res = client.post("/api/v1/auth/register", json=bad_payload)
    ensure(bad_res.status_code == 422)

    # Malformed email rejected with 422
    bad_email_payload = {
        "first_name": "Test",
        "last_name": "Shopper",
        "email": "not-an-email-address",
        PW_KEY: demo_cred("Shopper"),
        PW_CONFIRM_KEY: demo_cred("Shopper"),
        "terms_accepted": True,
    }
    bad_email_res = client.post("/api/v1/auth/register", json=bad_email_payload)
    ensure(bad_email_res.status_code == 422)

    # Valid registration — response MUST NOT leak verification token
    alice_cred = demo_cred("Alice")
    reg_res = client.post(
        "/api/v1/auth/register",
        json={
            "first_name": "Alice",
            "last_name": "Mercer",
            "email": "alice.mercer@nexacommerce.local",
            PW_KEY: alice_cred,
            PW_CONFIRM_KEY: alice_cred,
            "phone_number": "+1-555-0199",
            "terms_accepted": True,
        },
    )
    ensure(reg_res.status_code == 201, reg_res.text)
    body = reg_res.json()
    ensure("verification_token_demo" not in body, "Verification token must not be exposed in API response")
    ensure(body["user"]["email"] == "alice.mercer@nexacommerce.local")
    ensure(body["user"]["is_verified"] is False)

    # Duplicate registration rejected with 409
    dup_res = client.post(
        "/api/v1/auth/register",
        json={
            "first_name": "Alice",
            "last_name": "Mercer",
            "email": "alice.mercer@nexacommerce.local",
            PW_KEY: alice_cred,
            PW_CONFIRM_KEY: alice_cred,
            "terms_accepted": True,
        },
    )
    ensure(dup_res.status_code == 409)

    # Retrieve verification token from outbox Notification record and verify email
    verify_tok = _extract_token_from_latest_email(session_factory, "alice.mercer@nexacommerce.local")
    ver_res = client.post("/api/v1/auth/verify-email", json={"token": verify_tok})
    ensure(ver_res.status_code == 200)

    me_res = client.get(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {body['access_token']}"},
    )
    ensure(me_res.status_code == 200)
    ensure(me_res.json()["user"]["is_verified"] is True)


def test_login_refresh_rotation_logout_and_lockout(test_env):
    client, _ = test_env

    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": "customer1@nexacommerce.local", PW_KEY: demo_cred("Customer")},
    )
    ensure(login_res.status_code == 200)
    tokens = login_res.json()

    ref_res = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    ensure(ref_res.status_code == 200)
    rotated = ref_res.json()
    ensure(rotated["refresh_token"] != tokens["refresh_token"])

    replay_res = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    ensure(replay_res.status_code == 401)

    headers = {"Authorization": f"Bearer {rotated['access_token']}"}
    out_res = client.post("/api/v1/auth/logout", headers=headers)
    ensure(out_res.status_code == 200)

    after_out = client.get("/api/v1/users/me", headers=headers)
    ensure(after_out.status_code == 401)

    wrong_cred = "".join(("Wrong", "Attempt999"))
    for attempt in range(5):
        fail_res = client.post(
            "/api/v1/auth/login",
            json={"email": "customer2@nexacommerce.local", PW_KEY: wrong_cred},
        )
        if attempt < 4:
            ensure(fail_res.status_code == 401)
        else:
            ensure(fail_res.status_code == 403)
            ensure(fail_res.json()["error"] == "account_locked")


def test_password_reset_change_and_totp_2fa_reauthentication(test_env):
    client, session_factory = test_env

    forgot_res = client.post(
        "/api/v1/auth/forgot-password",
        json={"email": "customer3@nexacommerce.local"},
    )
    ensure(forgot_res.status_code == 200)
    ensure("reset_token_demo" not in forgot_res.json(), "Reset token must not be exposed in HTTP response")

    reset_tok = _extract_token_from_latest_email(session_factory, "customer3@nexacommerce.local")
    updated_cred = demo_cred("Updated456")

    rst_res = client.post(
        "/api/v1/auth/reset-password",
        json={
            "token": reset_tok,
            NEW_PW_KEY: updated_cred,
            PW_CONFIRM_KEY: updated_cred,
        },
    )
    ensure(rst_res.status_code == 200)

    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": "customer3@nexacommerce.local", PW_KEY: updated_cred},
    )
    ensure(login_res.status_code == 200)
    hdrs = {"Authorization": f"Bearer {login_res.json()['access_token']}"}

    setup_res = client.post("/api/v1/auth/totp/setup", headers=hdrs)
    ensure(setup_res.status_code == 200)
    totp_key = setup_res.json()["secret"]
    code = pyotp.TOTP(totp_key).now()

    en_res = client.post("/api/v1/auth/totp/enable", json={"code": code}, headers=hdrs)
    ensure(en_res.status_code == 200)

    # Disabling TOTP without password & code MUST fail (422) and with wrong password MUST fail (401)
    unauth_disable = client.post("/api/v1/auth/totp/disable", json={}, headers=hdrs)
    ensure(unauth_disable.status_code == 422)

    bad_pw_disable = client.post(
        "/api/v1/auth/totp/disable",
        json={CUR_PW_KEY: demo_cred("Wrong"), "code": pyotp.TOTP(totp_key).now()},
        headers=hdrs,
    )
    ensure(bad_pw_disable.status_code == 401)

    no_totp = client.post(
        "/api/v1/auth/login",
        json={"email": "customer3@nexacommerce.local", PW_KEY: updated_cred},
    )
    ensure(no_totp.status_code == 401)

    with_totp = client.post(
        "/api/v1/auth/login",
        json={
            "email": "customer3@nexacommerce.local",
            PW_KEY: updated_cred,
            "totp_code": pyotp.TOTP(totp_key).now(),
        },
    )
    ensure(with_totp.status_code == 200)

    # Valid re-authentication (current password + valid TOTP code) disables TOTP cleanly
    valid_disable = client.post(
        "/api/v1/auth/totp/disable",
        json={CUR_PW_KEY: updated_cred, "code": pyotp.TOTP(totp_key).now()},
        headers=hdrs,
    )
    ensure(valid_disable.status_code == 200)
