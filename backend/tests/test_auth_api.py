from datetime import timedelta
import uuid

from fastapi import Depends

from app.core.security import create_access_token, require_role
from app.models.user import User
from tests.conftest import register_and_login


def test_register_validation_and_duplicate_checks(client):
    res = client.post(
        "/api/auth/register",
        json={
            "username": "alice_01",
            "email": "Alice@Example.COM",
            "password": "StrongPassword123!",
        },
    )
    assert res.status_code == 201
    data = res.json()
    assert data["username"] == "alice_01"
    assert data["email"] == "alice@example.com"
    assert data["role"] == "user"
    assert "password_hash" not in data

    # Duplicate username -> 409
    dup_user = client.post(
        "/api/auth/register",
        json={
            "username": "alice_01",
            "email": "other@example.com",
            "password": "StrongPassword123!",
        },
    )
    assert dup_user.status_code == 409

    # Duplicate email (case-insensitive) -> 409
    dup_email = client.post(
        "/api/auth/register",
        json={
            "username": "alice_02",
            "email": "ALICE@example.com",
            "password": "StrongPassword123!",
        },
    )
    assert dup_email.status_code == 409

    # Invalid username characters -> 422
    bad_username = client.post(
        "/api/auth/register",
        json={
            "username": "alice smith!",
            "email": "baduser@example.com",
            "password": "StrongPassword123!",
        },
    )
    assert bad_username.status_code == 422

    # Short password -> 422
    weak_pw = client.post(
        "/api/auth/register",
        json={
            "username": "bob_01",
            "email": "bob@example.com",
            "password": "short",
        },
    )
    assert weak_pw.status_code == 422


def test_login_token_me_and_logout_flows(client):
    auth = register_and_login(client, "charlie", "charlie@example.com", "MySecretPass99!")
    token = auth["access_token"]
    assert auth["token_type"] == "bearer"

    # Login by email (mixed case)
    email_login = client.post(
        "/api/auth/login",
        json={"identifier": "CHARLIE@example.com", "password": "MySecretPass99!"},
    )
    assert email_login.status_code == 200
    assert email_login.json()["user"]["username"] == "charlie"

    # Wrong password -> 401
    bad_pw = client.post(
        "/api/auth/login",
        json={"identifier": "charlie", "password": "WrongPassword!"},
    )
    assert bad_pw.status_code == 401

    # Non-existent account -> 401
    unknown = client.post(
        "/api/auth/login",
        json={"identifier": "nobody", "password": "MySecretPass99!"},
    )
    assert unknown.status_code == 401

    # OAuth2 form token endpoint
    oauth_res = client.post(
        "/api/auth/token",
        data={"username": "charlie", "password": "MySecretPass99!"},
    )
    assert oauth_res.status_code == 200
    assert "access_token" in oauth_res.json()

    # Protected /me with valid token
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "charlie@example.com"

    # Missing, tampered, and expired tokens -> 401
    assert client.get("/api/auth/me").status_code == 401
    assert (
        client.get("/api/auth/me", headers={"Authorization": "Bearer invalid.jwt.token"}).status_code
        == 401
    )
    expired_token = create_access_token(
        subject=auth["user"]["user_id"],
        role="user",
        expires_delta=timedelta(minutes=-1),
    )
    assert (
        client.get("/api/auth/me", headers={"Authorization": f"Bearer {expired_token}"}).status_code
        == 401
    )

    # Logout requires auth and returns 200
    assert client.post("/api/auth/logout").status_code == 401
    logout = client.post("/api/auth/logout", headers={"Authorization": f"Bearer {token}"})
    assert logout.status_code == 200


def test_role_based_authorization_dependency(test_env):
    client = test_env["client"]
    app = test_env["app"]
    session_factory = test_env["session_factory"]

    @app.get("/api/test-admin-only")
    def admin_only(current_user: User = Depends(require_role("admin"))):
        return {"admin": current_user.username}

    user_auth = register_and_login(client, "regular_user", "reg@example.com")
    user_headers = {"Authorization": f"Bearer {user_auth['access_token']}"}
    assert client.get("/api/test-admin-only", headers=user_headers).status_code == 403

    # Promote user to admin in DB and obtain new token
    with session_factory() as db:
        user = db.get(User, uuid.UUID(user_auth["user"]["user_id"]))
        user.role = "admin"
        db.commit()

    admin_login = client.post(
        "/api/auth/login",
        json={"identifier": "regular_user", "password": "StrongPass123!"},
    ).json()
    admin_headers = {"Authorization": f"Bearer {admin_login['access_token']}"}

    ok = client.get("/api/test-admin-only", headers=admin_headers)
    assert ok.status_code == 200
    assert ok.json() == {"admin": "regular_user"}
