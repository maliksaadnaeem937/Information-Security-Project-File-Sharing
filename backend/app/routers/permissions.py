import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.file import File
from app.models.permission import FilePermission
from app.models.user import User
from app.schemas.auth import MessageResponse
from app.schemas.permission import (
    GrantPermissionRequest,
    PermissionEntryResponse,
    PermissionListResponse,
)
from app.services.access_control import assert_file_permission
from app.services.audit import record_access_log

router = APIRouter(prefix="/permissions", tags=["Permissions (ACLs)"])


def _get_file_or_404(db: Session, file_id: uuid.UUID) -> File:
    file_record = db.get(File, file_id)
    if file_record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="File not found",
        )
    return file_record


def _resolve_target_user(db: Session, payload: GrantPermissionRequest) -> User:
    target: User | None = None
    if payload.user_id is not None:
        target = db.get(User, payload.user_id)
    elif payload.identifier:
        cleaned = payload.identifier.strip()
        target = db.scalar(
            select(User).where(
                or_(User.username == cleaned, User.email == cleaned.lower())
            )
        )

    if target is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Target user not found",
        )
    return target


def _build_entry_response(perm: FilePermission, target_user: User) -> PermissionEntryResponse:
    return PermissionEntryResponse(
        permission_id=perm.permission_id,
        file_id=perm.file_id,
        user_id=perm.user_id,
        username=target_user.username,
        email=target_user.email,
        can_read=perm.can_read,
        can_write=perm.can_write,
        can_delete=perm.can_delete,
        can_share=perm.can_share,
        granted_at=perm.granted_at,
    )


@router.get("/file/{file_id}", response_model=PermissionListResponse)
def list_file_permissions(
    file_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PermissionListResponse:
    """List ACL permissions for a file (requires owner or share permission)."""
    file_record = _get_file_or_404(db, file_id)
    assert_file_permission(db, file_record, current_user, "can_share", request=request)

    rows = db.execute(
        select(FilePermission, User)
        .join(User, User.user_id == FilePermission.user_id)
        .where(FilePermission.file_id == file_id)
        .order_by(FilePermission.granted_at.desc())
    ).all()

    items = [_build_entry_response(perm, user) for perm, user in rows]
    return PermissionListResponse(
        file_id=file_record.file_id,
        filename=file_record.filename,
        items=items,
        total=len(items),
    )


@router.post(
    "/file/{file_id}",
    response_model=PermissionEntryResponse,
    status_code=status.HTTP_201_CREATED,
)
def grant_or_update_permission(
    file_id: uuid.UUID,
    payload: GrantPermissionRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PermissionEntryResponse:
    """Grant or update ACL permissions for another registered user."""
    file_record = _get_file_or_404(db, file_id)
    assert_file_permission(db, file_record, current_user, "can_share", request=request)

    target_user = _resolve_target_user(db, payload)
    if target_user.user_id == file_record.owner_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot modify permissions for the file owner",
        )

    existing = db.scalar(
        select(FilePermission).where(
            FilePermission.file_id == file_id,
            FilePermission.user_id == target_user.user_id,
        )
    )

    is_new = existing is None
    if existing is None:
        existing = FilePermission(
            file_id=file_id,
            user_id=target_user.user_id,
            can_read=payload.can_read,
            can_write=payload.can_write,
            can_delete=payload.can_delete,
            can_share=payload.can_share,
        )
        db.add(existing)
    else:
        existing.can_read = payload.can_read
        existing.can_write = payload.can_write
        existing.can_delete = payload.can_delete
        existing.can_share = payload.can_share

    db.flush()

    enabled_flags = [
        name
        for name, flag in (
            ("read", payload.can_read),
            ("write", payload.can_write),
            ("delete", payload.can_delete),
            ("share", payload.can_share),
        )
        if flag
    ]
    record_access_log(
        db,
        action="file_shared" if is_new else "permission_granted",
        status="success",
        user_id=current_user.user_id,
        file_id=file_record.file_id,
        file_owner_id=file_record.owner_id,
        request=request,
        details=f"Granted [{', '.join(enabled_flags)}] to {target_user.username}",
        commit=False,
    )
    db.commit()
    db.refresh(existing)
    return _build_entry_response(existing, target_user)


@router.delete("/file/{file_id}/user/{target_user_id}", response_model=MessageResponse)
def revoke_permission(
    file_id: uuid.UUID,
    target_user_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    """Revoke a user's ACL permissions on a file."""
    file_record = _get_file_or_404(db, file_id)
    assert_file_permission(db, file_record, current_user, "can_share", request=request)

    perm = db.scalar(
        select(FilePermission).where(
            FilePermission.file_id == file_id,
            FilePermission.user_id == target_user_id,
        )
    )
    if perm is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Permission entry not found for this user",
        )

    target_user = db.get(User, target_user_id)
    target_name = target_user.username if target_user else str(target_user_id)

    db.delete(perm)
    record_access_log(
        db,
        action="permission_revoked",
        status="success",
        user_id=current_user.user_id,
        file_id=file_record.file_id,
        file_owner_id=file_record.owner_id,
        request=request,
        details=f"Revoked access for {target_name}",
        commit=False,
    )
    db.commit()
    return MessageResponse(message=f"Permissions revoked for {target_name}")
