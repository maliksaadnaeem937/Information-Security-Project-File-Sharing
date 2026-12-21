import base64
import os
import uuid
from dataclasses import dataclass

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import get_settings

NONCE_SIZE = 12


class DecryptionError(Exception):
    """Raised when AES-256-GCM key unwrapping or file decryption fails."""


@dataclass(frozen=True)
class EncryptedPayload:
    """Result of encrypting plaintext bytes with a wrapped per-file DEK."""

    ciphertext: bytes
    encryption_nonce: str
    encryption_key_reference: str


def _aad_for_file(file_id: uuid.UUID) -> bytes:
    """Bind ciphertext and wrapped key to the immutable file_id via AAD."""
    return str(file_id).encode("utf-8")


def encrypt_file_bytes(plaintext: bytes, file_id: uuid.UUID) -> EncryptedPayload:
    """
    Encrypt file bytes with a fresh per-file 256-bit DEK using AES-256-GCM,
    and wrap the DEK using the configured master key (KEK).
    """
    settings = get_settings()
    aad = _aad_for_file(file_id)

    dek = AESGCM.generate_key(bit_length=256)
    file_nonce = os.urandom(NONCE_SIZE)
    ciphertext = AESGCM(dek).encrypt(file_nonce, plaintext, aad)

    wrap_nonce = os.urandom(NONCE_SIZE)
    wrapped_dek = AESGCM(settings.master_key_bytes).encrypt(wrap_nonce, dek, aad)

    return EncryptedPayload(
        ciphertext=ciphertext,
        encryption_nonce=base64.b64encode(file_nonce).decode("ascii"),
        encryption_key_reference=base64.b64encode(wrap_nonce + wrapped_dek).decode(
            "ascii"
        ),
    )


def decrypt_file_bytes(
    ciphertext: bytes,
    file_id: uuid.UUID,
    encryption_nonce: str,
    encryption_key_reference: str,
) -> bytes:
    """
    Unwrap the per-file DEK with the master key and decrypt ciphertext using AES-256-GCM.
    Raises DecryptionError if authentication tags fail or metadata is malformed.
    """
    settings = get_settings()
    aad = _aad_for_file(file_id)

    try:
        file_nonce = base64.b64decode(encryption_nonce, validate=True)
        key_envelope = base64.b64decode(encryption_key_reference, validate=True)
        if len(file_nonce) != NONCE_SIZE or len(key_envelope) <= NONCE_SIZE:
            raise DecryptionError("Malformed encryption metadata")

        wrap_nonce = key_envelope[:NONCE_SIZE]
        wrapped_dek = key_envelope[NONCE_SIZE:]
        dek = AESGCM(settings.master_key_bytes).decrypt(wrap_nonce, wrapped_dek, aad)
        return AESGCM(dek).decrypt(file_nonce, ciphertext, aad)
    except (InvalidTag, ValueError) as exc:
        raise DecryptionError(
            "AES-256-GCM decryption or authentication failed"
        ) from exc
