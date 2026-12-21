import hashlib
import uuid

from app.models.file import File
from app.models.permission import FilePermission
from tests.conftest import register_and_login


def test_health_endpoint(client):
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok", "database": "connected"}


def test_upload_validation_and_encryption_at_rest(test_env):
    client = test_env["client"]
    storage_dir = test_env["storage_dir"]

    alice = register_and_login(client, "alice", "alice@example.com")
    headers = {"Authorization": f"Bearer {alice['access_token']}"}

    # Unauthenticated upload -> 401
    assert (
        client.post(
            "/api/files/upload",
            files={"file": ("note.txt", b"hello", "text/plain")},
        ).status_code
        == 401
    )

    # Disallowed extension -> 400
    bad_ext = client.post(
        "/api/files/upload",
        headers=headers,
        files={"file": ("script.sh", b"#!/bin/sh", "text/plain")},
    )
    assert bad_ext.status_code == 400

    # Oversized upload (> 1024 bytes in test fixture) -> 413
    oversized = client.post(
        "/api/files/upload",
        headers=headers,
        files={"file": ("large.txt", b"X" * 2048, "text/plain")},
    )
    assert oversized.status_code == 413

    # Empty 0-byte file with allowed extension succeeds and encrypts cleanly
    empty_res = client.post(
        "/api/files/upload",
        headers=headers,
        files={"file": ("empty.txt", b"", "text/plain")},
    )
    assert empty_res.status_code == 201
    assert empty_res.json()["file_size"] == 0

    # Path traversal filename is sanitized to basename
    secret_bytes = b"Confidential project document for encryption check."
    upload1 = client.post(
        "/api/files/upload",
        headers=headers,
        files={"file": ("../../nested/secret.txt", secret_bytes, "text/plain")},
    )
    assert upload1.status_code == 201
    meta1 = upload1.json()
    assert meta1["filename"] == "secret.txt"
    assert meta1["encrypted"] is True
    assert meta1["sha256_hash"] == hashlib.sha256(secret_bytes).hexdigest()

    # Second upload of identical content produces different ciphertext on disk
    upload2 = client.post(
        "/api/files/upload",
        headers=headers,
        files={"file": ("secret_copy.txt", secret_bytes, "text/plain")},
    )
    assert upload2.status_code == 201
    meta2 = upload2.json()

    enc1 = (storage_dir / f"{meta1['file_id']}.enc").read_bytes()
    enc2 = (storage_dir / f"{meta2['file_id']}.enc").read_bytes()
    assert secret_bytes not in enc1
    assert enc1 != enc2


def test_listing_download_integrity_failures_and_delete(test_env):
    client = test_env["client"]
    storage_dir = test_env["storage_dir"]
    session_factory = test_env["session_factory"]

    alice = register_and_login(client, "alice", "alice@example.com")
    bob = register_and_login(client, "bob", "bob@example.com")
    alice_headers = {"Authorization": f"Bearer {alice['access_token']}"}
    bob_headers = {"Authorization": f"Bearer {bob['access_token']}"}

    payload = b"Audit-ready PDF bytes %PDF-1.4"
    up = client.post(
        "/api/files/upload",
        headers=alice_headers,
        files={"file": ("report.pdf", payload, "application/pdf")},
    )
    assert up.status_code == 201
    file_id = up.json()["file_id"]

    # Listing only shows caller's own files
    assert client.get("/api/files", headers=alice_headers).json()["total"] == 1
    assert client.get("/api/files", headers=bob_headers).json()["total"] == 0

    # Unauthorized user blocked from metadata, download, and delete
    assert client.get(f"/api/files/{file_id}", headers=bob_headers).status_code == 403
    assert (
        client.get(f"/api/files/{file_id}/download", headers=bob_headers).status_code
        == 403
    )
    assert (
        client.delete(f"/api/files/{file_id}", headers=bob_headers).status_code == 403
    )

    # Non-existent file returns 404
    missing_id = uuid.uuid4()
    assert (
        client.get(f"/api/files/{missing_id}", headers=alice_headers).status_code == 404
    )

    # Owner download succeeds and verifies SHA-256
    dl = client.get(f"/api/files/{file_id}/download", headers=alice_headers)
    assert dl.status_code == 200
    assert dl.content == payload
    assert dl.headers["x-file-sha256"] == hashlib.sha256(payload).hexdigest()
    assert 'filename="report.pdf"' in dl.headers["content-disposition"]

    # Grant Bob read-only ACL permission in DB -> Bob can read/download, still cannot delete
    with session_factory() as db:
        db.add(
            FilePermission(
                file_id=uuid.UUID(file_id),
                user_id=uuid.UUID(bob["user"]["user_id"]),
                can_read=True,
                can_write=False,
                can_delete=False,
                can_share=False,
            )
        )
        db.commit()

    assert client.get(f"/api/files/{file_id}", headers=bob_headers).status_code == 200
    bob_dl = client.get(f"/api/files/{file_id}/download", headers=bob_headers)
    assert bob_dl.status_code == 200
    assert bob_dl.content == payload
    assert (
        client.delete(f"/api/files/{file_id}", headers=bob_headers).status_code == 403
    )

    # Corrupt stored SHA-256 hash in DB -> integrity check catches mismatch
    with session_factory() as db:
        rec = db.get(File, uuid.UUID(file_id))
        original_hash = rec.sha256_hash
        rec.sha256_hash = "0" * 64
        db.commit()

    bad_hash_dl = client.get(f"/api/files/{file_id}/download", headers=alice_headers)
    assert bad_hash_dl.status_code == 500
    assert "sha-256 mismatch" in bad_hash_dl.json()["detail"].lower()

    # Restore hash, then tamper with ciphertext on disk -> AES-GCM detects tamper
    with session_factory() as db:
        rec = db.get(File, uuid.UUID(file_id))
        rec.sha256_hash = original_hash
        db.commit()

    enc_path = storage_dir / f"{file_id}.enc"
    tampered = bytearray(enc_path.read_bytes())
    tampered[-1] ^= 0xFF
    enc_path.write_bytes(bytes(tampered))

    tamper_dl = client.get(f"/api/files/{file_id}/download", headers=alice_headers)
    assert tamper_dl.status_code == 500
    assert "decryption failed" in tamper_dl.json()["detail"].lower()

    # Delete removes DB row and .enc file
    del_res = client.delete(f"/api/files/{file_id}", headers=alice_headers)
    assert del_res.status_code == 200
    assert not enc_path.exists()
    assert client.get(f"/api/files/{file_id}", headers=alice_headers).status_code == 404
