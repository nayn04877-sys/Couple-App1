from __future__ import annotations


def test_root_and_health(client):
    assert client.get("/").json()["app"]
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"


def test_registration_creates_unique_user(client, unique_suffix):
    payload = {
        "email": f"new{unique_suffix}@forgelab.dev",
        "username": f"new{unique_suffix}",
        "password": "StrongPass1",
        "full_name": "New Person",
    }
    response = client.post("/api/v1/auth/register", json=payload)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["public_id"].startswith("FL-")
    assert body["verification_token"]
    assert body["email_verified"] is False
    assert "password" not in body


def test_registration_rejects_duplicate_email(client, unique_suffix):
    payload = {
        "email": f"dup{unique_suffix}@forgelab.dev",
        "username": f"dup{unique_suffix}",
        "password": "StrongPass1",
    }
    assert client.post("/api/v1/auth/register", json=payload).status_code == 201
    duplicate = client.post("/api/v1/auth/register", json={**payload, "username": f"other{unique_suffix}"})
    assert duplicate.status_code == 409


def test_registration_validation(client, unique_suffix):
    weak = {"email": f"weak{unique_suffix}@forgelab.dev", "username": f"weak{unique_suffix}", "password": "onlyletters"}
    assert client.post("/api/v1/auth/register", json=weak).status_code == 422
    bad_email = {"email": "not-an-email", "username": f"bad{unique_suffix}", "password": "StrongPass1"}
    assert client.post("/api/v1/auth/register", json=bad_email).status_code == 422
    bad_username = {"email": f"ok{unique_suffix}@forgelab.dev", "username": "bad name!", "password": "StrongPass1"}
    assert client.post("/api/v1/auth/register", json=bad_username).status_code == 422


def test_email_verification_flow(client, unique_suffix):
    payload = {"email": f"verify{unique_suffix}@forgelab.dev", "username": f"verify{unique_suffix}", "password": "StrongPass1"}
    created = client.post("/api/v1/auth/register", json=payload).json()
    token = created["verification_token"]
    assert client.post("/api/v1/auth/verify-email", json={"token": token}).status_code == 200
    assert client.post("/api/v1/auth/verify-email", json={"token": token}).status_code == 400
    login = client.post("/api/v1/auth/login", json={"email_or_username": payload["username"], "password": "StrongPass1"})
    assert login.status_code == 200
    me = client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {login.json()['access_token']}"})
    assert me.json()["email_verified"] is True


def test_login_wrong_password(client):
    response = client.post("/api/v1/auth/login", json={"email_or_username": "user1", "password": "WrongPass1"})
    assert response.status_code == 401


def test_login_email_or_username(client, unique_suffix):
    payload = {"email": f"either{unique_suffix}@forgelab.dev", "username": f"either{unique_suffix}", "password": "EitherPass1"}
    assert client.post("/api/v1/auth/register", json=payload).status_code == 201
    by_email = client.post("/api/v1/auth/login", json={"email_or_username": payload["email"], "password": "EitherPass1"})
    by_username = client.post("/api/v1/auth/login", json={"email_or_username": payload["username"], "password": "EitherPass1"})
    assert by_email.status_code == 200
    assert by_username.status_code == 200


def test_protected_endpoint_requires_token(client):
    assert client.get("/api/v1/users/me").status_code == 401
    assert client.get("/api/v1/users/me", headers={"Authorization": "Bearer invalid"}).status_code == 401


def test_refresh_token_rotation(client, unique_suffix):
    payload = {"email": f"rot{unique_suffix}@forgelab.dev", "username": f"rot{unique_suffix}", "password": "RotatePass1"}
    client.post("/api/v1/auth/register", json=payload)
    tokens = client.post("/api/v1/auth/login", json={"email_or_username": payload["username"], "password": "RotatePass1"}).json()
    first = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert first.status_code == 200, first.text
    new_refresh = first.json()["refresh_token"]
    assert new_refresh != tokens["refresh_token"]
    replay = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert replay.status_code == 401


def test_password_reset_flow(client, unique_suffix):
    payload = {"email": f"reset{unique_suffix}@forgelab.dev", "username": f"reset{unique_suffix}", "password": "OldPass123"}
    client.post("/api/v1/auth/register", json=payload)
    forgot = client.post("/api/v1/auth/forgot-password", json={"email": payload["email"]})
    assert forgot.status_code == 200
    message = forgot.json()["message"]
    token = message.split("Reset token (development): ")[-1].strip()
    reset = client.post("/api/v1/auth/reset-password", json={"token": token, "new_password": "NewPass123"})
    assert reset.status_code == 200, reset.text
    assert client.post("/api/v1/auth/login", json={"email_or_username": payload["username"], "password": "OldPass123"}).status_code == 401
    assert client.post("/api/v1/auth/login", json={"email_or_username": payload["username"], "password": "NewPass123"}).status_code == 200
    assert client.post("/api/v1/auth/reset-password", json={"token": token, "new_password": "OtherPass123"}).status_code == 400


def test_forgot_password_unknown_email_is_generic(client):
    response = client.post("/api/v1/auth/forgot-password", json={"email": "missing@forgelab.dev"})
    assert response.status_code == 200
    assert "If the account exists" in response.json()["message"]


def test_change_password_and_session_revocation(client, unique_suffix):
    payload = {"email": f"change{unique_suffix}@forgelab.dev", "username": f"change{unique_suffix}", "password": "StartPass1"}
    client.post("/api/v1/auth/register", json=payload)
    first = client.post("/api/v1/auth/login", json={"email_or_username": payload["username"], "password": "StartPass1"}).json()
    second = client.post("/api/v1/auth/login", json={"email_or_username": payload["username"], "password": "StartPass1"}).json()
    change = client.post(
        "/api/v1/auth/change-password",
        json={"current_password": "StartPass1", "new_password": "UpdatedPass1"},
        headers={"Authorization": f"Bearer {first['access_token']}"},
    )
    assert change.status_code == 200
    assert client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {second['access_token']}"}).status_code == 401
    assert client.post("/api/v1/auth/login", json={"email_or_username": payload["username"], "password": "UpdatedPass1"}).status_code == 200


def test_sessions_and_logout(client, unique_suffix):
    payload = {"email": f"session{unique_suffix}@forgelab.dev", "username": f"session{unique_suffix}", "password": "SessionPass1"}
    client.post("/api/v1/auth/register", json=payload)
    tokens = client.post("/api/v1/auth/login", json={"email_or_username": payload["username"], "password": "SessionPass1"}).json()
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    sessions = client.get("/api/v1/auth/sessions", headers=headers)
    assert sessions.status_code == 200 and len(sessions.json()) >= 1
    history = client.get("/api/v1/auth/login-history", headers=headers)
    assert history.status_code == 200
    assert client.post("/api/v1/auth/logout", headers=headers).status_code == 200
    assert client.get("/api/v1/users/me", headers=headers).status_code == 401


def test_login_history_records_sessions(client, unique_suffix):
    payload = {"email": f"hist{unique_suffix}@forgelab.dev", "username": f"hist{unique_suffix}", "password": "HistoryPass1"}
    client.post("/api/v1/auth/register", json=payload)
    tokens = client.post("/api/v1/auth/login", json={"email_or_username": payload["username"], "password": "HistoryPass1"}).json()
    response = client.get("/api/v1/auth/login-history", headers={"Authorization": f"Bearer {tokens['access_token']}"})
    assert response.status_code == 200
    assert all("ip_address" in row for row in response.json())


def test_rate_limiter_unit():
    from fastapi import HTTPException
    import pytest

    from app.core.rate_limit import SlidingWindowLimiter

    limiter = SlidingWindowLimiter()
    for _ in range(3):
        limiter.check("unit", 3)
    with pytest.raises(HTTPException) as exc:
        limiter.check("unit", 3)
    assert exc.value.status_code == 429
