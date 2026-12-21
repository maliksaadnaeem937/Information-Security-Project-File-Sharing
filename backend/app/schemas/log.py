import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class AccessLogResponse(BaseModel):
    """Audit log entry enriched with actor username and filename if available."""

    model_config = ConfigDict(from_attributes=True)

    log_id: uuid.UUID
    user_id: uuid.UUID | None
    username: str | None = None
    file_id: uuid.UUID | None
    filename: str | None = None
    action: str
    ip_address: str | None
    timestamp: datetime
    status: str
    details: str | None = None


class AccessLogListResponse(BaseModel):
    """List of audit log entries."""

    items: list[AccessLogResponse]
    total: int
