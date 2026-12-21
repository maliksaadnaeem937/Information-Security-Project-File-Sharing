import re
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import (
    APIRouter,
    Depends,
    File as FastAPIFile,
    HTTPException,
    Request,
    Response,
    UploadFile,
    status,
)
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import get_current_user
from app.models.file import File
from app.models.permission import FilePermission
from app.models.user import User
from app.schemas.auth import MessageResponse
from app.schemas.file import (
    FileListResponse,
    FileResponse,
    SharedFileListResponse,
    SharedFileResponse,
)
from app.schemas.permission import PermissionFlags
from app.services.access_control import assert_file_permission
from app.services.audit import record_access_log
from app.services.encryption import DecryptionError, decrypt_file_bytes, encrypt_file_bytes
from app.services.integrity import compute_sha256, verify_sha256

router = APIRouter(prefix="/files", tags=["Files"])

_SAFE_HEADER_CHARS = re.compile(r"[^A-Za-z0-9._ -]")


def _sanitize_filename(raw_filename: str | None) -> str:
    if not raw_filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Filename is required",
        )
    basename = Path(raw_filename).name.strip()
    if not basename or basename in {".", ".."}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid filename",
        )
    settings = get_settings()
    suffix = Path(basename).suffix.lower()
    if suffix not in settings.ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File extension '{suffix or '(none)'}' is not allowed",
        )
    return basename


def _resolve_storage_path(storage_filename: str) -> Path:
    storage_root = get_settings().resolved_storage_dir
    target = (storage_root / storage_filename).resolve()
    if not target.is_relative_to(storage_root):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid storage path",
        )
    return target


async def _read_bounded_upload(upload: UploadFile, max_bytes: int) -> bytes:
    chunks: list[bytes] = []
    total = 0
    chunk_size = 1024 * 1024
    while True:
        chunk = await upload.read(chunk_size)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail=f"File exceeds maximum allowed size of {max_bytes} bytes",
            )
        chunks.append(chunk)
    return b"".join(chunks)


def _get_file_or_404(db: Session, file_id: uuid.UUID) -> File:
    file_record = db.get(File, file_id)
    if file_record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="File not found",
        )
    return file_record


@router.post("/upload", response_model=FileResponse, status_code=status.HTTP_201_CREATED)
async def upload_file(
    request: Request,
    file: UploadFile = FastAPIFile(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> File:
    """Validate, hash (SHA-256), encrypt (AES-256-GCM), and store a file."""
    settings = get_settings()
    filename = _sanitize_filename(file.filename)
    plaintext = await _read_bounded_upload(file, settings.MAX_FILE_SIZE_BYTES)

    file_id = uuid.uuid4()
    storage_filename = f"{file_id}.enc"
    storage_path = _resolve_storage_path(storage_filename)

    sha256_hash = compute_sha256(plaintext)
    encrypted = encrypt_file_bytes(plaintext, file_id)

    storage_path.write_bytes(encrypted.ciphertext)

    record = File(
        file_id=file_id,
        owner_id=current_user.user_id,
        filename=filename,
        content_type=file.content_type or "application/octet-stream",
        storage_path=storage_filename,
        encrypted=True,
        encryption_nonce=encrypted.encryption_nonce,
        encryption_key_reference=encrypted.encryption_key_reference,
        sha256_hash=sha256_hash,
        file_size=len(plaintext),
    )

    try:
        db.add(record)
        db.flush()
        record_access_log(
            db,
            action="file_uploaded",
            status="success",
            user_id=current_user.user_id,
            file_id=record.file_id,
            file_owner_id=record.owner_id,
            request=request,
            details=f"Uploaded {filename} ({len(plaintext)} bytes)",
            commit=False,
        )
        db.commit()
        db.refresh(record)
    except Exception:
        db.rollback()
        storage_path.unlink(missing_ok=True)
        raise

    return record


@router.get("", response_model=FileListResponse)
def list_my_files(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileListResponse:
    """List files owned by the authenticated user."""
    records = db.scalars(
        select(File)
        .where(File.owner_id == current_user.user_id)
        .order_by(File.uploaded_at.desc())
    ).all()
    items = [FileResponse.model_validate(record) for record in records]
    return FileListResponse(items=items, total=len(items))


@router.get("/shared", response_model=SharedFileListResponse)
def list_shared_files(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SharedFileListResponse:
    """List files shared with the authenticated user via ACL permissions."""
    rows = db.execute(
        select(File, FilePermission, User.username)
        .join(FilePermission, FilePermission.file_id == File.file_id)
        .join(User, User.user_id == File.owner_id)
        .where(
            FilePermission.user_id == current_user.user_id,
            or_(
                FilePermission.can_read.is_(True),
                FilePermission.can_write.is_(True),
                FilePermission.can_delete.is_(True),
                FilePermission.can_share.is_(True),
            ),
        )
        .order_by(FilePermission.granted_at.desc())
    ).all()

    items = [
        SharedFileResponse(
            file_id=file_rec.file_id,
            owner_id=file_rec.owner_id,
            filename=file_rec.filename,
            content_type=file_rec.content_type,
            encrypted=file_rec.encrypted,
            sha256_hash=file_rec.sha256_hash,
            file_size=file_rec.file_size,
            uploaded_at=file_rec.uploaded_at,
            owner_username=owner_username,
            permissions=PermissionFlags(
                can_read=perm.can_read,
                can_write=perm.can_write,
                can_delete=perm.can_delete,
                can_share=perm.can_share,
            ),
        )
        for file_rec, perm, owner_username in rows
    ]
    return SharedFileListResponse(items=items, total=len(items))


@router.get("/{file_id}", response_model=FileResponse)
def get_file_metadata(
    file_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> File:
    """Return metadata for a file if the user is owner or has read access."""
    record = _get_file_or_404(db, file_id)
    assert_file_permission(db, record, current_user, "can_read", request=request)
    return record


@router.put("/{file_id}/content", response_model=FileResponse)
async def replace_file_content(
    file_id: uuid.UUID,
    request: Request,
    file: UploadFile = FastAPIFile(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> File:
    """Replace an existing file's encrypted content if the user is owner or has write permission."""
    settings = get_settings()
    record = _get_file_or_404(db, file_id)
    assert_file_permission(db, record, current_user, "can_write", request=request)

    new_filename = _sanitize_filename(file.filename)
    plaintext = await _read_bounded_upload(file, settings.MAX_FILE_SIZE_BYTES)
    new_sha256 = compute_sha256(plaintext)
    encrypted = encrypt_file_bytes(plaintext, record.file_id)

    storage_path = _resolve_storage_path(record.storage_path)
    previous_bytes = storage_path.read_bytes() if storage_path.is_file() else None
    storage_path.write_bytes(encrypted.ciphertext)

    record.filename = new_filename
    record.content_type = file.content_type or record.content_type
    record.encryption_nonce = encrypted.encryption_nonce
    record.encryption_key_reference = encrypted.encryption_key_reference
    record.sha256_hash = new_sha256
    record.file_size = len(plaintext)
    record.uploaded_at = datetime.now(timezone.utc)

    try:
        record_access_log(
            db,
            action="file_updated",
            status="success",
            user_id=current_user.user_id,
            file_id=record.file_id,
            file_owner_id=record.owner_id,
            request=request,
            details=f"Updated {new_filename} ({len(plaintext)} bytes)",
            commit=False,
        )
        db.commit()
        db.refresh(record)
    except Exception:
        db.rollback()
        if previous_bytes is not None:
            storage_path.write_bytes(previous_bytes)
        raise

    return record


@router.get("/{file_id}/download")
def download_file(
    file_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    """Authorize, decrypt (AES-256-GCM), verify SHA-256 integrity, and return file bytes."""
    record = _get_file_or_404(db, file_id)
    assert_file_permission(db, record, current_user, "can_read", request=request)

    storage_path = _resolve_storage_path(record.storage_path)
    if not storage_path.is_file():
        record_access_log(
            db,
            action="integrity_failure",
            status="failed",
            user_id=current_user.user_id,
            file_id=record.file_id,
            file_owner_id=record.owner_id,
            request=request,
            details="Encrypted file content missing from storage",
        )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Encrypted file content is missing from storage",
        )

    ciphertext = storage_path.read_bytes()
    try:
        plaintext = decrypt_file_bytes(
            ciphertext=ciphertext,
            file_id=record.file_id,
            encryption_nonce=record.encryption_nonce,
            encryption_key_reference=record.encryption_key_reference,
        )
    except DecryptionError:
        record_access_log(
            db,
            action="integrity_failure",
            status="failed",
            user_id=current_user.user_id,
            file_id=record.file_id,
            file_owner_id=record.owner_id,
            request=request,
            details="AES-256-GCM authentication tag verification failed",
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="File decryption failed: ciphertext or key integrity check failed",
        )

    if not verify_sha256(plaintext, record.sha256_hash):
        record_access_log(
            db,
            action="integrity_failure",
            status="failed",
            user_id=current_user.user_id,
            file_id=record.file_id,
            file_owner_id=record.owner_id,
            request=request,
            details="Decrypted plaintext SHA-256 mismatch",
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="File integrity verification failed: SHA-256 mismatch",
        )

    record_access_log(
        db,
        action="file_downloaded",
        status="success",
        user_id=current_user.user_id,
        file_id=record.file_id,
        file_owner_id=record.owner_id,
        request=request,
        details=f"Downloaded {record.filename} (SHA-256 verified)",
    )

    header_filename = _SAFE_HEADER_CHARS.sub("_", record.filename)
    return Response(
        content=plaintext,
        media_type=record.content_type,
        headers={
            "Content-Disposition": f'attachment; filename="{header_filename}"',
            "X-File-SHA256": record.sha256_hash,
        },
    )


@router.delete("/{file_id}", response_model=MessageResponse)
def delete_file(
    file_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    """Delete a file if the user is owner or has delete permission."""
    record = _get_file_or_404(db, file_id)
    assert_file_permission(db, record, current_user, "can_delete", request=request)

    deleted_name = record.filename
    deleted_id = record.file_id
    deleted_owner_id = record.owner_id
    storage_path = _resolve_storage_path(record.storage_path)

    db.delete(record)
    db.flush()
    record_access_log(
        db,
        action="file_deleted",
        status="success",
        user_id=current_user.user_id,
        file_id=None,
        file_owner_id=deleted_owner_id,
        request=request,
        details=f"Deleted {deleted_name} ({deleted_id})",
        commit=False,
    )
    db.commit()
    storage_path.unlink(missing_ok=True)

    return MessageResponse(message="File deleted successfully")
