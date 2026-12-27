import pyotp


def test_registration_validation_and_email_verification(test_env):
    client, _ = test_env

    # Mismatched password confirmation rejected with 422
    bad_res = client.post(
        "/api/v1/auth/register",
        json={
            "first_name": "Test",
            "last_name": "Shopper",
            "email": "newshopper@nexacommerce.local",
            "password": "ValidPassword123",
            "password_confirmation": "DifferentPassword123",
            "terms_accepted": True,
        },
    )
    assert bad_res.status_code == 422

    # Malformed email address rejected with 422
    bad_email_res = client.post(
        "/api/v1/auth/register",
        json={
            "first_name": "Test",
            "last_name": "Shopper",
            "email": "not-an-email-address",
            "password": "ValidPassword123",
            "password_confirmation": "ValidPassword123",
            "terms_accepted": True,
        },
    )
    assert bad_email_res.status_code == 422

    # Valid registration
    reg_res = client.post(
        "/api/v1/auth/register",
        json={
            "first_name": "Alice",
            "last_name": "Mercer",
            "email": "alice.mercer@nexacommerce.local",
            "password": "ValidPassword123!",
            "password_confirmation": "ValidPassword123!",
            "phone_number": "+1-555-0199",
            "terms_accepted": True,
        },
    )
    assert reg_res.status_code == 201, reg_res.text
    body = reg_res.json()
    assert body["user"]["email"] == "alice.mercer@nexacommerce.local"
    assert body["user"]["is_verified"] is False
    verify_tok = body["verification_token_demo"]
    assert verify_tok

    # Duplicate registration rejected with 409
    dup_res = client.post(
        "/api/v1/auth/register",
        json={
            "first_name": "Alice",
            "last_name": "Mercer",
            "email": "alice.mercer@nexacommerce.local",
            "password": "ValidPassword123!",
            "password_confirmation": "ValidPassword123!",
            "terms_accepted": True,
        },
    )
    assert dup_res.status_code == 409

    # Verify email token
    ver_res = client.post("/api/v1/auth/verify-email", json={"token": verify_tok})
    assert ver_res.status_code == 200

    me_res = client.get(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {body['access_token']}"},
    )
    assert me_res.status_code == 200
    assert me_res.json()["user"]["is_verified"] is True


def test_login_refresh_rotation_logout_and_lockout(test_env):
    client, _ = test_env

    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": "customer1@nexacommerce.local", "password": "DemoCustomer123!"},
    )
    assert login_res.status_code == 200
    tokens = login_res.json()

    # Rotate refresh token
    ref_res = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert ref_res.status_code == 200
    rotated = ref_res.json()
    assert rotated["refresh_token"] != tokens["refresh_token"]

    # Old refresh token must now be rejected
    replay_res = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert replay_res.status_code == 401

    # Logout invalidates active session
    headers = {"Authorization": f"Bearer {rotated['access_token']}"}
    out_res = client.post("/api/v1/auth/logout", headers=headers)
    assert out_res.status_code == 200

    after_out = client.get("/api/v1/users/me", headers=headers)
    assert after_out.status_code == 401

    # Lockout after 5 failed attempts on customer2
    for attempt in range(5):
        fail_res = client.post(
            "/api/v1/auth/login",
            json={"email": "customer2@nexacommerce.local", "password": "WrongPassword999"},
        )
        if attempt < 4:
            assert fail_res.status_code == 401
        else:
            assert fail_res.status_code == 403
            assert fail_res.json()["error"] == "account_locked"


def test_password_reset_change_and_totp_2fa(test_env):
    client, _ = test_env

    # Forgot + reset password on customer3
    forgot_res = client.post(
        "/api/v1/auth/forgot-password",
        json={"email": "customer3@nexacommerce.local"},
    )
    assert forgot_res.status_code == 200
    reset_tok = forgot_res.json()["reset_token_demo"]
    assert reset_tok

    rst_res = client.post(
        "/api/v1/auth/reset-password",
        json={
            "token": reset_tok,
            "new_password": "UpdatedPassword456!",
            "password_confirmation": "UpdatedPassword456!",
        },
    )
    assert rst_res.status_code == 200

    # Login with new password and enable TOTP
    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": "customer3@nexacommerce.local", "password": "UpdatedPassword456!"},
    )
    assert login_res.status_code == 200
    hdrs = {"Authorization": f"Bearer {login_res.json()['access_token']}"}

    setup_res = client.post("/api/v1/auth/totp/setup", headers=hdrs)
    assert setup_res.status_code == 200
    secret = setup_res.json()["secret"]
    code = pyotp.TOTP(secret).now()

    en_res = client.post("/api/v1/auth/totp/enable", json={"code": code}, headers=hdrs)
    assert en_res.status_code == 200

    # Subsequent login without TOTP fails, with TOTP succeeds
    no_totp = client.post(
        "/api/v1/auth/login",
        json={"email": "customer3@nexacommerce.local", "password": "UpdatedPassword456!"},
    )
    assert no_totp.status_code == 401

    with_totp = client.post(
        "/api/v1/auth/login",
        json={
            "email": "customer3@nexacommerce.local",
            "password": "UpdatedPassword456!",
            "totp_code": pyotp.TOTP(secret).now(),
        },
    )
    assert with_totp.status_code == 200
