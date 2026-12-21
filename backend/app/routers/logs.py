import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.access_log import AccessLog
from app.models.file import File
from app.models.user import User
from app.schemas.log import AccessLogListResponse, AccessLogResponse

router = APIRouter(prefix="/logs", tags=["Audit Logs"])


@router.get("", response_model=AccessLogListResponse)
def list_activity_logs(
    action: str | None = Query(default=None, max_length=64),
    log_status: str | None = Query(default=None, alias="status", max_length=32),
    file_id: uuid.UUID | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AccessLogListResponse:
    """
    List audit logs. Regular users see logs for their actions or files they own;
    admin users see all system activity logs.
    """
    stmt = (
        select(AccessLog, User.username, File.filename)
        .outerjoin(User, User.user_id == AccessLog.user_id)
        .outerjoin(File, File.file_id == AccessLog.file_id)
    )

    if current_user.role != "admin":
        owned_file_ids = select(File.file_id).where(File.owner_id == current_user.user_id)
        stmt = stmt.where(
            or_(
                AccessLog.user_id == current_user.user_id,
                AccessLog.file_owner_id == current_user.user_id,
                AccessLog.file_id.in_(owned_file_ids),
            )
        )

    if action:
        stmt = stmt.where(AccessLog.action == action.strip())
    if log_status:
        stmt = stmt.where(AccessLog.status == log_status.strip())
    if file_id:
        stmt = stmt.where(AccessLog.file_id == file_id)

    rows = db.execute(
        stmt.order_by(AccessLog.timestamp.desc()).limit(limit)
    ).all()

    items = [
        AccessLogResponse(
            log_id=log.log_id,
            user_id=log.user_id,
            username=username,
            file_id=log.file_id,
            filename=filename,
            action=log.action,
            ip_address=log.ip_address,
            timestamp=log.timestamp,
            status=log.status,
            details=log.details,
        )
        for log, username, filename in rows
    ]
    return AccessLogListResponse(items=items, total=len(items))
