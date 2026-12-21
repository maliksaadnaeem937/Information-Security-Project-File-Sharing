import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.schemas.permission import PermissionFlags


class FileResponse(BaseModel):
    """Safe file metadata returned by API endpoints."""

    model_config = ConfigDict(from_attributes=True)

    file_id: uuid.UUID
    owner_id: uuid.UUID
    filename: str
    content_type: str
    encrypted: bool
    sha256_hash: str
    file_size: int
    uploaded_at: datetime


class FileListResponse(BaseModel):
    """List of files with total count."""

    items: list[FileResponse]
    total: int


class SharedFileResponse(FileResponse):
    """File shared with the current user, including owner and effective ACL flags."""

    owner_username: str
    permissions: PermissionFlags


class SharedFileListResponse(BaseModel):
    """List of shared files with total count."""

    items: list[SharedFileResponse]
    total: int
