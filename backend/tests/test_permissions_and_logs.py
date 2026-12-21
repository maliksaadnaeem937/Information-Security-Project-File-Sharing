import hashlib
import uuid

from app.models.user import User
from tests.conftest import register_and_login


def test_user_search_for_sharing(client):
    alice = register_and_login(client, "alice_owner", "alice@example.com")
    register_and_login(client, "bob_reader", "bob@example.com")
    register_and_login(client, "bobby_writer", "bobby@example.com")

    alice_headers = {"Authorization": f"Bearer {alice['access_token']}"}
    res = client.get("/api/users/search?q=bob", headers=alice_headers)
    assert res.status_code == 200
    results = res.json()
    usernames = {item["username"] for item in results}
    assert usernames == {"bob_reader", "bobby_writer"}
    assert "alice_owner" not in usernames
    for item in results:
        assert "password_hash" not in item


def test_acl_sharing_write_replace_revoke_and_delegated_share(client):
    alice = register_and_login(client, "alice", "alice@example.com")
    bob = register_and_login(client, "bob", "bob@example.com")
    charlie = register_and_login(client, "charlie", "charlie@example.com")

    alice_h = {"Authorization": f"Bearer {alice['access_token']}"}
    bob_h = {"Authorization": f"Bearer {bob['access_token']}"}
    charlie_h = {"Authorization": f"Bearer {charlie['access_token']}"}

    # Alice uploads a file
    v1_bytes = b"Version 1 confidential document"
    up = client.post(
        "/api/files/upload",
        headers=alice_h,
        files={"file": ("doc.txt", v1_bytes, "text/plain")},
    )
    assert up.status_code == 201
    file_id = up.json()["file_id"]

    # Bob cannot inspect or grant permissions without can_share
    assert client.get(f"/api/permissions/file/{file_id}", headers=bob_h).status_code == 403
    assert (
        client.post(
            f"/api/permissions/file/{file_id}",
            headers=bob_h,
            json={"identifier": "charlie", "can_read": True},
        ).status_code
        == 403
    )

    # Owner cannot grant ACL to themselves -> 400
    self_grant = client.post(
        f"/api/permissions/file/{file_id}",
        headers=alice_h,
        json={"identifier": "alice", "can_read": True},
    )
    assert self_grant.status_code == 400

    # At least one permission flag must be True -> 422
    empty_grant = client.post(
        f"/api/permissions/file/{file_id}",
        headers=alice_h,
        json={"identifier": "bob"},
    )
    assert empty_grant.status_code == 422

    # Alice grants Read-only to Bob
    grant_bob = client.post(
        f"/api/permissions/file/{file_id}",
        headers=alice_h,
        json={"identifier": "bob", "can_read": True},
    )
    assert grant_bob.status_code == 201
    assert grant_bob.json()["can_read"] is True
    assert grant_bob.json()["can_write"] is False

    # Bob sees file in /api/files/shared and can download v1, but cannot replace or delete
    shared_list = client.get("/api/files/shared", headers=bob_h).json()
    assert shared_list["total"] == 1
    assert shared_list["items"][0]["owner_username"] == "alice"
    assert shared_list["items"][0]["permissions"]["can_read"] is True

    assert client.get(f"/api/files/{file_id}/download", headers=bob_h).content == v1_bytes
    assert (
        client.put(
            f"/api/files/{file_id}/content",
            headers=bob_h,
            files={"file": ("doc.txt", b"unauthorized edit", "text/plain")},
        ).status_code
        == 403
    )
    assert client.delete(f"/api/files/{file_id}", headers=bob_h).status_code == 403

    # Alice upgrades Bob to Read + Write + Share
    upgrade_bob = client.post(
        f"/api/permissions/file/{file_id}",
        headers=alice_h,
        json={
            "user_id": bob["user"]["user_id"],
            "can_read": True,
            "can_write": True,
            "can_share": True,
        },
    )
    assert upgrade_bob.status_code == 201
    assert upgrade_bob.json()["can_write"] is True
    assert upgrade_bob.json()["can_share"] is True

    # Bob replaces encrypted file content with v2
    v2_bytes = b"Version 2 updated confidential content!"
    replace_res = client.put(
        f"/api/files/{file_id}/content",
        headers=bob_h,
        files={"file": ("doc_v2.txt", v2_bytes, "text/plain")},
    )
    assert replace_res.status_code == 200
    assert replace_res.json()["filename"] == "doc_v2.txt"
    assert replace_res.json()["sha256_hash"] == hashlib.sha256(v2_bytes).hexdigest()

    # Alice downloads v2 and verifies content & hash
    dl_v2 = client.get(f"/api/files/{file_id}/download", headers=alice_h)
    assert dl_v2.status_code == 200
    assert dl_v2.content == v2_bytes
    assert dl_v2.headers["x-file-sha256"] == hashlib.sha256(v2_bytes).hexdigest()

    # Bob uses delegated can_share to grant Read to Charlie
    grant_charlie = client.post(
        f"/api/permissions/file/{file_id}",
        headers=bob_h,
        json={"identifier": "charlie", "can_read": True},
    )
    assert grant_charlie.status_code == 201
    assert client.get(f"/api/files/{file_id}/download", headers=charlie_h).content == v2_bytes

    # Alice revokes Bob's permission -> Bob immediately loses access
    revoke_bob = client.delete(
        f"/api/permissions/file/{file_id}/user/{bob['user']['user_id']}",
        headers=alice_h,
    )
    assert revoke_bob.status_code == 200
    assert client.get("/api/files/shared", headers=bob_h).json()["total"] == 0
    assert client.get(f"/api/files/{file_id}/download", headers=bob_h).status_code == 403


def test_audit_logs_recording_scoping_and_filters(test_env):
    client = test_env["client"]
    storage_dir = test_env["storage_dir"]
    session_factory = test_env["session_factory"]

    alice = register_and_login(client, "alice", "alice@example.com")
    bob = register_and_login(client, "bob", "bob@example.com")
    admin = register_and_login(client, "sec_admin", "admin@example.com")

    with session_factory() as db:
        admin_user = db.get(User, uuid.UUID(admin["user"]["user_id"]))
        admin_user.role = "admin"
        db.commit()

    admin_login = client.post(
        "/api/auth/login",
        json={"identifier": "sec_admin", "password": "StrongPass123!"},
    ).json()

    alice_h = {"Authorization": f"Bearer {alice['access_token']}"}
    bob_h = {"Authorization": f"Bearer {bob['access_token']}"}
    admin_h = {"Authorization": f"Bearer {admin_login['access_token']}"}

    # Upload, share, download, unauthorized attempt, tamper -> integrity_failure, delete
    up = client.post(
        "/api/files/upload",
        headers=alice_h,
        files={"file": ("audit.txt", b"audit payload", "text/plain")},
    )
    file_id = up.json()["file_id"]

    client.post(
        f"/api/permissions/file/{file_id}",
        headers=alice_h,
        json={"identifier": "bob", "can_read": True},
    )
    client.get(f"/api/files/{file_id}/download", headers=bob_h)
    client.delete(f"/api/files/{file_id}", headers=bob_h)  # denied -> unauthorized_access

    # Tamper disk ciphertext to trigger integrity_failure log
    enc_path = storage_dir / f"{file_id}.enc"
    tampered = bytearray(enc_path.read_bytes())
    tampered[-1] ^= 0xFF
    enc_path.write_bytes(bytes(tampered))
    assert client.get(f"/api/files/{file_id}/download", headers=alice_h).status_code == 500

    client.delete(
        f"/api/permissions/file/{file_id}/user/{bob['user']['user_id']}",
        headers=alice_h,
    )
    client.delete(f"/api/files/{file_id}", headers=alice_h)

    # Alice sees full lifecycle logs for her file
    alice_logs = client.get("/api/logs", headers=alice_h).json()["items"]
    actions = {entry["action"] for entry in alice_logs}
    assert {
        "file_uploaded",
        "file_shared",
        "file_downloaded",
        "unauthorized_access",
        "integrity_failure",
        "permission_revoked",
        "file_deleted",
    }.issubset(actions)

    # Filtering by status=denied returns Bob's unauthorized attempt
    denied_logs = client.get("/api/logs?status=denied", headers=alice_h).json()["items"]
    assert len(denied_logs) == 1
    assert denied_logs[0]["action"] == "unauthorized_access"
    assert denied_logs[0]["username"] == "bob"

    # Bob only sees logs where Bob was the actor (not Alice's upload/delete)
    bob_logs = client.get("/api/logs", headers=bob_h).json()["items"]
    assert all(entry["username"] == "bob" for entry in bob_logs)

    # Admin sees all logs across the system
    admin_logs = client.get("/api/logs", headers=admin_h).json()["items"]
    assert len(admin_logs) >= len(alice_logs)
