from fastapi import HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.file import File
from app.models.permission import FilePermission
from app.models.user import User
from app.schemas.permission import PermissionFlags
from app.services.audit import record_access_log


def get_effective_permissions(db: Session, file_record: File, user: User) -> PermissionFlags:
    """Return effective ACL flags for a user on a file."""
    if file_record.owner_id == user.user_id:
        return PermissionFlags(
            can_read=True,
            can_write=True,
            can_delete=True,
            can_share=True,
        )

    perm = db.scalar(
        select(FilePermission).where(
            FilePermission.file_id == file_record.file_id,
            FilePermission.user_id == user.user_id,
        )
    )
    if perm is None:
        return PermissionFlags()

    return PermissionFlags(
        can_read=perm.can_read,
        can_write=perm.can_write,
        can_delete=perm.can_delete,
        can_share=perm.can_share,
    )


def assert_file_permission(
    db: Session,
    file_record: File,
    user: User,
    permission_attr: str,
    request: Request | None = None,
) -> None:
    """Verify the user has the required permission; log and raise 403 otherwise."""
    flags = get_effective_permissions(db, file_record, user)
    if getattr(flags, permission_attr, False):
        return

    record_access_log(
        db,
        action="unauthorized_access",
        status="denied",
        user_id=user.user_id,
        file_id=file_record.file_id,
        file_owner_id=file_record.owner_id,
        request=request,
        details=f"Missing required permission: {permission_attr}",
    )
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="You do not have permission to perform this action on the file",
    )
