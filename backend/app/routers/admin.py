import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import require_role
from app.models.access_log import AccessLog
from app.models.file import File
from app.models.user import User
from app.schemas.admin import (
    AdminOverviewResponse,
    AdminUserListResponse,
    AdminUserResponse,
    AdminUserStatusRequest,
)
from app.schemas.auth import MessageResponse
from app.services.audit import record_access_log

router = APIRouter(prefix="/admin", tags=["Admin (RBAC)"])


def _build_admin_user_response(
    user: User,
    file_count: int,
    total_storage_bytes: int,
) -> AdminUserResponse:
    return AdminUserResponse(
        user_id=user.user_id,
        username=user.username,
        email=user.email,
        role=user.role,
        is_active=user.is_active,
        created_at=user.created_at,
        file_count=file_count,
        total_storage_bytes=total_storage_bytes,
    )


@router.get("/overview", response_model=AdminOverviewResponse)
def get_admin_overview(
    _admin_user: User = Depends(require_role("admin")),
    db: Session = Depends(get_db),
) -> AdminOverviewResponse:
    """Return system-wide user, storage, and security event counts."""
    total_users = db.scalar(select(func.count(User.user_id))) or 0
    active_users = (
        db.scalar(select(func.count(User.user_id)).where(User.is_active.is_(True))) or 0
    )
    blocked_users = total_users - active_users

    total_files = db.scalar(select(func.count(File.file_id))) or 0
    total_storage_bytes = db.scalar(select(func.coalesce(func.sum(File.file_size), 0))) or 0

    denied_or_failed_events = (
        db.scalar(
            select(func.count(AccessLog.log_id)).where(
                AccessLog.status.in_(["denied", "failed"])
            )
        )
        or 0
    )

    return AdminOverviewResponse(
        total_users=total_users,
        active_users=active_users,
        blocked_users=blocked_users,
        total_files=total_files,
        total_storage_bytes=total_storage_bytes,
        denied_or_failed_events=denied_or_failed_events,
    )


@router.get("/users", response_model=AdminUserListResponse)
def list_all_users(
    q: str | None = Query(default=None, max_length=100),
    account_status: str | None = Query(default=None, alias="status"),
    _admin_user: User = Depends(require_role("admin")),
    db: Session = Depends(get_db),
) -> AdminUserListResponse:
    """List all registered users with file counts and storage usage."""
    file_stats_subq = (
        select(
            File.owner_id.label("owner_id"),
            func.count(File.file_id).label("file_count"),
            func.coalesce(func.sum(File.file_size), 0).label("total_storage_bytes"),
        )
        .group_by(File.owner_id)
        .subquery()
    )

    stmt = select(
        User,
        func.coalesce(file_stats_subq.c.file_count, 0),
        func.coalesce(file_stats_subq.c.total_storage_bytes, 0),
    ).outerjoin(file_stats_subq, file_stats_subq.c.owner_id == User.user_id)

    if q and q.strip():
        term = f"%{q.strip()}%"
        stmt = stmt.where(or_(User.username.ilike(term), User.email.ilike(term)))

    if account_status == "active":
        stmt = stmt.where(User.is_active.is_(True))
    elif account_status == "blocked":
        stmt = stmt.where(User.is_active.is_(False))

    rows = db.execute(stmt.order_by(User.created_at.desc())).all()
    items = [
        _build_admin_user_response(user, int(file_count), int(storage_bytes))
        for user, file_count, storage_bytes in rows
    ]
    return AdminUserListResponse(items=items, total=len(items))


def _get_manageable_user(
    db: Session,
    user_id: uuid.UUID,
    admin_user: User,
    verb: str,
) -> User:
    target = db.get(User, user_id)
    if target is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )
    if target.user_id == admin_user.user_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Administrators cannot {verb} their own account",
        )
    if target.role == "admin":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot {verb} another administrator account",
        )
    return target


@router.patch("/users/{user_id}/status", response_model=AdminUserResponse)
def update_user_status(
    user_id: uuid.UUID,
    payload: AdminUserStatusRequest,
    request: Request,
    admin_user: User = Depends(require_role("admin")),
    db: Session = Depends(get_db),
) -> AdminUserResponse:
    """Block or unblock a user account."""
    target = _get_manageable_user(db, user_id, admin_user, "block or modify")

    target.is_active = payload.is_active
    action = "user_unblocked" if payload.is_active else "user_blocked"

    record_access_log(
        db,
        action=action,
        status="success",
        user_id=admin_user.user_id,
        request=request,
        details=f"Admin {admin_user.username} {'unblocked' if payload.is_active else 'blocked'} {target.username}",
        commit=False,
    )
    db.commit()
    db.refresh(target)

    file_count = db.scalar(select(func.count(File.file_id)).where(File.owner_id == target.user_id)) or 0
    total_storage_bytes = (
        db.scalar(
            select(func.coalesce(func.sum(File.file_size), 0)).where(File.owner_id == target.user_id)
        )
        or 0
    )
    return _build_admin_user_response(target, int(file_count), int(total_storage_bytes))


@router.delete("/users/{user_id}", response_model=MessageResponse)
def delete_user_permanently(
    user_id: uuid.UUID,
    request: Request,
    admin_user: User = Depends(require_role("admin")),
    db: Session = Depends(get_db),
) -> MessageResponse:
    """Permanently delete a user, their ACLs, database file records, and encrypted files on disk."""
    target = _get_manageable_user(db, user_id, admin_user, "delete")

    storage_root = get_settings().resolved_storage_dir
    owned_storage_paths = list(
        db.scalars(select(File.storage_path).where(File.owner_id == target.user_id)).all()
    )

    deleted_username = target.username
    deleted_id = target.user_id

    db.delete(target)
    db.flush()
    record_access_log(
        db,
        action="user_deleted",
        status="success",
        user_id=admin_user.user_id,
        request=request,
        details=f"Admin {admin_user.username} permanently deleted user {deleted_username} ({deleted_id})",
        commit=False,
    )
    db.commit()

    for rel_path in owned_storage_paths:
        file_path = (storage_root / rel_path).resolve()
        if file_path.is_relative_to(storage_root):
            file_path.unlink(missing_ok=True)

    return MessageResponse(message=f"User '{deleted_username}' permanently deleted")
