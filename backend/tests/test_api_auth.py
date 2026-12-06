from fastapi.testclient import TestClient


def test_register_login_me_and_logout(client: TestClient) -> None:
    # Unauthenticated /me fails with 401
    unauth = client.get("/api/auth/me")
    assert unauth.status_code == 401
    assert unauth.json()["code"] == "AUTHENTICATION_REQUIRED"

    # Register
    reg = client.post(
        "/api/auth/register",
        json={
            "email": "elena@aidetective.local",
            "username": "elena",
            "full_name": "Elena Vance",
            "password": "Password123!",
            "role": "LEAD_DETECTIVE",
        },
    )
    assert reg.status_code == 201
    reg_payload = reg.json()
    assert reg_payload["token_type"] == "bearer"
    assert reg_payload["user"]["username"] == "elena"
    assert "password_hash" not in reg_payload["user"]

    # Duplicate email/username returns 409
    dup = client.post(
        "/api/auth/register",
        json={
            "email": "elena@aidetective.local",
            "username": "elena2",
            "full_name": "Elena Duplicate",
            "password": "Password123!",
        },
    )
    assert dup.status_code == 409
    assert dup.json()["code"] == "USER_ALREADY_EXISTS"

    # Self-registration as ADMIN is rejected by schema validation
    admin_attempt = client.post(
        "/api/auth/register",
        json={
            "email": "attacker@aidetective.local",
            "username": "attacker",
            "full_name": "Attacker",
            "password": "Password123!",
            "role": "ADMIN",
        },
    )
    assert admin_attempt.status_code == 422

    # Login by email and username
    login_res = client.post(
        "/api/auth/login",
        json={"identifier": "elena@aidetective.local", "password": "Password123!"},
    )
    assert login_res.status_code == 200
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Bad password returns 401
    bad_login = client.post(
        "/api/auth/login",
        json={"identifier": "elena", "password": "WrongPassword!"},
    )
    assert bad_login.status_code == 401
    assert bad_login.json()["code"] == "INVALID_CREDENTIALS"

    # /me returns current user
    me_res = client.get("/api/auth/me", headers=headers)
    assert me_res.status_code == 200
    assert me_res.json()["email"] == "elena@aidetective.local"

    # Logout revokes token
    logout_res = client.post("/api/auth/logout", headers=headers)
    assert logout_res.status_code == 200
    assert logout_res.json()["ok"] is True

    # Reusing revoked token returns 401
    after_logout = client.get("/api/auth/me", headers=headers)
    assert after_logout.status_code == 401
    assert after_logout.json()["code"] == "TOKEN_REVOKED"
