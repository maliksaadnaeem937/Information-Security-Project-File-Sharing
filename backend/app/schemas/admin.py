import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class AdminUserResponse(BaseModel):
    """User summary visible to administrators, including storage usage."""

    model_config = ConfigDict(from_attributes=True)

    user_id: uuid.UUID
    username: str
    email: str
    role: str
    is_active: bool
    created_at: datetime
    file_count: int
    total_storage_bytes: int


class AdminUserListResponse(BaseModel):
    """List of all users for admin management."""

    items: list[AdminUserResponse]
    total: int


class AdminUserStatusRequest(BaseModel):
    """Payload to block (is_active=False) or unblock (is_active=True) a user."""

    is_active: bool


class AdminOverviewResponse(BaseModel):
    """System-wide security and storage summary for the admin dashboard."""

    total_users: int
    active_users: int
    blocked_users: int
    total_files: int
    total_storage_bytes: int
    denied_or_failed_events: int
