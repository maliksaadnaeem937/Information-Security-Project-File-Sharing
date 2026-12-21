import uuid

from fastapi import Request
from sqlalchemy.orm import Session

from app.models.access_log import AccessLog


def get_client_ip(request: Request | None) -> str | None:
    """Extract client IP address from request headers or socket peer."""
    if request is None:
        return None
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()[:45]
    if request.client and request.client.host:
        return request.client.host[:45]
    return None


def record_access_log(
    db: Session,
    *,
    action: str,
    status: str,
    user_id: uuid.UUID | None = None,
    file_id: uuid.UUID | None = None,
    file_owner_id: uuid.UUID | None = None,
    request: Request | None = None,
    details: str | None = None,
    commit: bool = True,
) -> AccessLog:
    """Persist an audit trail entry in access_logs."""
    entry = AccessLog(
        user_id=user_id,
        file_id=file_id,
        file_owner_id=file_owner_id,
        action=action,
        ip_address=get_client_ip(request),
        status=status,
        details=details,
    )
    db.add(entry)
    if commit:
        db.commit()
        db.refresh(entry)
    return entry
