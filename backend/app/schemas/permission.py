import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, model_validator


class PermissionFlags(BaseModel):
    """Boolean ACL flags for a file."""

    can_read: bool = False
    can_write: bool = False
    can_delete: bool = False
    can_share: bool = False


class GrantPermissionRequest(PermissionFlags):
    """Request payload to grant or update file permissions for a user."""

    user_id: uuid.UUID | None = None
    identifier: str | None = None

    @model_validator(mode="after")
    def validate_target_and_flags(self):
        if self.user_id is None and (not self.identifier or not self.identifier.strip()):
            raise ValueError("Provide either user_id or identifier (username/email)")
        if not (self.can_read or self.can_write or self.can_delete or self.can_share):
            raise ValueError("At least one permission (read, write, delete, share) must be enabled")
        return self


class PermissionEntryResponse(BaseModel):
    """ACL entry returned for a file, enriched with target user details."""

    model_config = ConfigDict(from_attributes=True)

    permission_id: uuid.UUID
    file_id: uuid.UUID
    user_id: uuid.UUID
    username: str
    email: str
    can_read: bool
    can_write: bool
    can_delete: bool
    can_share: bool
    granted_at: datetime


class PermissionListResponse(BaseModel):
    """List of ACL entries for a file."""

    file_id: uuid.UUID
    filename: str
    items: list[PermissionEntryResponse]
    total: int
