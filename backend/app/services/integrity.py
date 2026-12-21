import hashlib
import hmac


def compute_sha256(data: bytes) -> str:
    """Return the lowercase hex-encoded SHA-256 digest of data."""
    return hashlib.sha256(data).hexdigest()


def verify_sha256(data: bytes, expected_hash: str) -> bool:
    """Verify SHA-256 digest in constant time."""
    actual_hash = compute_sha256(data)
    return hmac.compare_digest(actual_hash, expected_hash.lower())
