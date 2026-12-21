from app.core.config import get_settings
from tests.conftest import register_and_login


def _login_fixed_admin(client) -> dict:
    settings = get_settings()
    res = client.post(
        "/api/auth/login",
        json={
            "identifier": settings.ADMIN_USERNAME,
            "password": settings.ADMIN_PASSWORD,
        },
    )
    assert res.status_code == 200, res.text
    return res.json()


def test_fixed_admin_seeded_and_rbac_enforced(client):
    settings = get_settings()
    admin_auth = _login_fixed_admin(client)
    assert admin_auth["user"]["username"] == settings.ADMIN_USERNAME
    assert admin_auth["user"]["role"] == "admin"
    assert admin_auth["user"]["is_active"] is True

    alice = register_and_login(client, "alice", "alice@example.com")
    alice_h = {"Authorization": f"Bearer {alice['access_token']}"}

    # Regular user cannot access any admin endpoints -> 403
    assert client.get("/api/admin/overview", headers=alice_h).status_code == 403
    assert client.get("/api/admin/users", headers=alice_h).status_code == 403
    assert (
        client.patch(
            f"/api/admin/users/{alice['user']['user_id']}/status",
            headers=alice_h,
            json={"is_active": False},
        ).status_code
        == 403
    )


def test_admin_view_users_block_unblock_and_enforce_session_rejection(client):
    admin_auth = _login_fixed_admin(client)
    admin_h = {"Authorization": f"Bearer {admin_auth['access_token']}"}
    admin_id = admin_auth["user"]["user_id"]

    alice = register_and_login(client, "alice", "alice@example.com")
    bob = register_and_login(client, "bob", "bob@example.com")
    alice_h = {"Authorization": f"Bearer {alice['access_token']}"}

    # Alice uploads a file so storage stats are non-zero
    up = client.post(
        "/api/files/upload",
        headers=alice_h,
        files={"file": ("notes.txt", b"Hello encrypted world", "text/plain")},
    )
    assert up.status_code == 201

    # Admin overview reflects users and files
    overview = client.get("/api/admin/overview", headers=admin_h)
    assert overview.status_code == 200
    ov_data = overview.json()
    assert ov_data["total_users"] == 3  # fixed admin + alice + bob
    assert ov_data["active_users"] == 3
    assert ov_data["blocked_users"] == 0
    assert ov_data["total_files"] == 1
    assert ov_data["total_storage_bytes"] == len(b"Hello encrypted world")

    # Admin lists all users and sees Alice's file count
    settings = get_settings()
    users_res = client.get("/api/admin/users", headers=admin_h)
    assert users_res.status_code == 200
    users_by_name = {u["username"]: u for u in users_res.json()["items"]}
    assert set(users_by_name.keys()) == {settings.ADMIN_USERNAME, "alice", "bob"}
    assert users_by_name["alice"]["file_count"] == 1
    assert users_by_name["bob"]["file_count"] == 0

    # Admin cannot block themselves -> 400
    self_block = client.patch(
        f"/api/admin/users/{admin_id}/status",
        headers=admin_h,
        json={"is_active": False},
    )
    assert self_block.status_code == 400

    # Admin blocks Alice
    block_res = client.patch(
        f"/api/admin/users/{alice['user']['user_id']}/status",
        headers=admin_h,
        json={"is_active": False},
    )
    assert block_res.status_code == 200
    assert block_res.json()["is_active"] is False

    # Alice's existing JWT is rejected immediately on /me and /files -> 403
    assert client.get("/api/auth/me", headers=alice_h).status_code == 403
    assert client.get("/api/files", headers=alice_h).status_code == 403

    # Alice cannot log in while blocked -> 403
    blocked_login = client.post(
        "/api/auth/login",
        json={"identifier": "alice", "password": "StrongPass123!"},
    )
    assert blocked_login.status_code == 403
    assert "blocked" in blocked_login.json()["detail"].lower()

    # Filter blocked users works
    blocked_list = client.get("/api/admin/users?status=blocked", headers=admin_h).json()
    assert blocked_list["total"] == 1
    assert blocked_list["items"][0]["username"] == "alice"

    # Admin unblocks Alice -> she can log in and access her files again
    unblock_res = client.patch(
        f"/api/admin/users/{alice['user']['user_id']}/status",
        headers=admin_h,
        json={"is_active": True},
    )
    assert unblock_res.status_code == 200
    assert unblock_res.json()["is_active"] is True

    relogin = client.post(
        "/api/auth/login",
        json={"identifier": "alice", "password": "StrongPass123!"},
    )
    assert relogin.status_code == 200
    new_alice_h = {"Authorization": f"Bearer {relogin.json()['access_token']}"}
    assert client.get("/api/files", headers=new_alice_h).json()["total"] == 1

    # Audit logs recorded user_blocked, user_unblocked, and blocked login attempt
    logs = client.get("/api/logs", headers=admin_h).json()["items"]
    actions = {entry["action"] for entry in logs}
    assert {"user_blocked", "user_unblocked", "unauthorized_access"}.issubset(actions)


def test_admin_permanently_delete_user_cleans_up_files_and_logs(test_env):
    client = test_env["client"]
    storage_dir = test_env["storage_dir"]

    admin_auth = _login_fixed_admin(client)
    admin_h = {"Authorization": f"Bearer {admin_auth['access_token']}"}
    admin_id = admin_auth["user"]["user_id"]

    bob = register_and_login(client, "bob_delete", "bob_delete@example.com")
    bob_h = {"Authorization": f"Bearer {bob['access_token']}"}
    bob_id = bob["user"]["user_id"]

    up = client.post(
        "/api/files/upload",
        headers=bob_h,
        files={"file": ("bob_secret.txt", b"Secret content to delete", "text/plain")},
    )
    assert up.status_code == 201
    file_id = up.json()["file_id"]
    enc_path = storage_dir / f"{file_id}.enc"
    assert enc_path.is_file()

    # Non-admin cannot delete users -> 403
    assert client.delete(f"/api/admin/users/{bob_id}", headers=bob_h).status_code == 403

    # Admin cannot delete themselves -> 400
    assert client.delete(f"/api/admin/users/{admin_id}", headers=admin_h).status_code == 400

    # Admin permanently deletes Bob
    del_res = client.delete(f"/api/admin/users/{bob_id}", headers=admin_h)
    assert del_res.status_code == 200
    assert "permanently deleted" in del_res.json()["message"].lower()

    # User, file row, encrypted file on disk, and active token are all gone
    assert not enc_path.exists()
    assert client.get("/api/auth/me", headers=bob_h).status_code == 401
    assert (
        client.post(
            "/api/auth/login",
            json={"identifier": "bob_delete", "password": "StrongPass123!"},
        ).status_code
        == 401
    )
    users = client.get("/api/admin/users", headers=admin_h).json()["items"]
    assert all(u["user_id"] != bob_id for u in users)

    # Audit log recorded user_deleted
    logs = client.get("/api/logs?action=user_deleted", headers=admin_h).json()["items"]
    assert len(logs) == 1
    assert "bob_delete" in (logs[0]["details"] or "")
