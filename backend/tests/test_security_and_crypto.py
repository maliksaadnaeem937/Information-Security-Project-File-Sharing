import base64
import hashlib
import os
import uuid
from datetime import timedelta

import pytest
from jwt import InvalidTokenError

from app.core.config import get_settings
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.services.encryption import DecryptionError, decrypt_file_bytes, encrypt_file_bytes
from app.services.integrity import compute_sha256, verify_sha256


def test_argon2_password_hashing_and_verification():
    password = "CorrectHorseBatteryStaple!"
    h1 = hash_password(password)
    h2 = hash_password(password)

    assert h1 != password
    assert h1 != h2  # unique random salt per hash
    assert h1.startswith("$argon2")
    assert verify_password(password, h1) is True
    assert verify_password("WrongPassword!", h1) is False
    assert verify_password(password, "not-a-valid-hash") is False


def test_jwt_create_decode_and_reject_invalid_tokens():
    user_id = uuid.uuid4()
    token = create_access_token(subject=user_id, role="admin")
    payload = decode_access_token(token)

    assert payload["sub"] == str(user_id)
    assert payload["role"] == "admin"
    assert "jti" in payload

    # Tampered token must fail signature verification
    tampered = token[:-4] + ("AAAA" if not token.endswith("AAAA") else "BBBB")
    with pytest.raises(InvalidTokenError):
        decode_access_token(tampered)

    # Expired token must be rejected
    expired = create_access_token(
        subject=user_id,
        role="user",
        expires_delta=timedelta(minutes=-5),
    )
    with pytest.raises(InvalidTokenError):
        decode_access_token(expired)


def test_aes256_gcm_encryption_and_tamper_detection(test_env, monkeypatch: pytest.MonkeyPatch):
    file_id = uuid.uuid4()
    plaintext = b"Top secret financial ledger data"

    enc1 = encrypt_file_bytes(plaintext, file_id)
    enc2 = encrypt_file_bytes(plaintext, file_id)

    # Unique nonce and wrapped DEK on every encryption
    assert enc1.ciphertext != plaintext
    assert enc1.encryption_nonce != enc2.encryption_nonce
    assert enc1.encryption_key_reference != enc2.encryption_key_reference
    assert enc1.ciphertext != enc2.ciphertext

    # Round-trip decrypt succeeds
    decrypted = decrypt_file_bytes(
        ciphertext=enc1.ciphertext,
        file_id=file_id,
        encryption_nonce=enc1.encryption_nonce,
        encryption_key_reference=enc1.encryption_key_reference,
    )
    assert decrypted == plaintext

    # Wrong file_id (AAD mismatch) must fail
    with pytest.raises(DecryptionError):
        decrypt_file_bytes(
            ciphertext=enc1.ciphertext,
            file_id=uuid.uuid4(),
            encryption_nonce=enc1.encryption_nonce,
            encryption_key_reference=enc1.encryption_key_reference,
        )

    # Tampered ciphertext must fail
    bad_ct = bytearray(enc1.ciphertext)
    bad_ct[0] ^= 0x01
    with pytest.raises(DecryptionError):
        decrypt_file_bytes(
            ciphertext=bytes(bad_ct),
            file_id=file_id,
            encryption_nonce=enc1.encryption_nonce,
            encryption_key_reference=enc1.encryption_key_reference,
        )

    # Tampered wrapped DEK reference must fail
    raw_ref = bytearray(base64.b64decode(enc1.encryption_key_reference))
    raw_ref[-1] ^= 0xFF
    bad_ref = base64.b64encode(bytes(raw_ref)).decode("ascii")
    with pytest.raises(DecryptionError):
        decrypt_file_bytes(
            ciphertext=enc1.ciphertext,
            file_id=file_id,
            encryption_nonce=enc1.encryption_nonce,
            encryption_key_reference=bad_ref,
        )

    # Wrong master key must fail to unwrap DEK
    other_master_key = base64.b64encode(os.urandom(32)).decode("ascii")
    monkeypatch.setenv("FILE_MASTER_KEY", other_master_key)
    get_settings.cache_clear()
    with pytest.raises(DecryptionError):
        decrypt_file_bytes(
            ciphertext=enc1.ciphertext,
            file_id=file_id,
            encryption_nonce=enc1.encryption_nonce,
            encryption_key_reference=enc1.encryption_key_reference,
        )


def test_sha256_integrity_helpers():
    data = b"Integrity check payload"
    expected = hashlib.sha256(data).hexdigest()

    assert compute_sha256(data) == expected
    assert verify_sha256(data, expected) is True
    assert verify_sha256(data, expected.upper()) is True
    assert verify_sha256(b"Modified payload", expected) is False
