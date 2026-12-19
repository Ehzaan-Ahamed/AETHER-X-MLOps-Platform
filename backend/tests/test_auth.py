from __future__ import annotations


def test_register_login_and_me(client):
    payload = {
        "email": "newuser@aetherx.ai",
        "password": "StrongPass123",
        "full_name": "New User",
        "role": "ml_engineer",
    }
    response = client.post("/api/auth/register", json=payload)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["access_token"]
    assert body["user"]["email"] == "newuser@aetherx.ai"
    assert body["user"]["role"] == "ml_engineer"

    login = client.post("/api/auth/login", json={"email": payload["email"], "password": payload["password"]})
    assert login.status_code == 200
    token = login.json()["access_token"]

    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == payload["email"]


def test_self_registration_cannot_create_admin(client):
    response = client.post(
        "/api/auth/register",
        json={"email": "sneaky@aetherx.ai", "password": "Sneaky12345", "role": "admin"},
    )
    assert response.status_code == 422


def test_duplicate_email_rejected(client):
    payload = {"email": "dupe@aetherx.ai", "password": "StrongPass123", "role": "viewer"}
    assert client.post("/api/auth/register", json=payload).status_code == 201
    assert client.post("/api/auth/register", json=payload).status_code == 409


def test_wrong_password_rejected(client):
    client.post("/api/auth/register", json={"email": "wrongpw@aetherx.ai", "password": "StrongPass123"})
    response = client.post("/api/auth/login", json={"email": "wrongpw@aetherx.ai", "password": "NotThePassword1"})
    assert response.status_code == 401


def test_weak_password_rejected(client):
    response = client.post("/api/auth/register", json={"email": "weak@aetherx.ai", "password": "12345678"})
    assert response.status_code == 422


def test_protected_route_requires_token(client):
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer not-a-token"}).status_code == 401


def test_admin_can_list_users_and_engineer_cannot(client, admin_headers, engineer_headers):
    assert client.get("/api/auth/users", headers=admin_headers).status_code == 200
    assert client.get("/api/auth/users", headers=engineer_headers).status_code == 403
