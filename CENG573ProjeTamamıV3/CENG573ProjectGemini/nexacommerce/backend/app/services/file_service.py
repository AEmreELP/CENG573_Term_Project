from __future__ import annotations

import hashlib
import io
import re
import uuid
from pathlib import Path

from fastapi import UploadFile
from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import assert_owner_or_staff
from app.core.config import settings
from app.core.exceptions import AppException, AuthorizationError, NotFoundError
from app.core.rbac import ROLE_ADMIN, ROLE_SUPERADMIN
from app.models.admin import UploadedFile
from app.models.iam import User
from app.services.audit_service import record_audit_event

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
DOC_EXTENSIONS = {".pdf", ".txt", ".csv", ".png", ".jpg", ".jpeg", ".webp"}
CSV_EXTENSIONS = {".csv"}

FORBIDDEN_EXTENSIONS = {
    ".exe", ".sh", ".bat", ".cmd", ".ps1", ".py", ".php", ".js", ".mjs", ".html", ".htm", ".svg", ".dll", ".so"
}

PURPOSE_RULES: dict[str, dict[str, object]] = {
    "product_image": {
        "visibility": "public",
        "subdir": "public/products",
        "extensions": IMAGE_EXTENSIONS,
        "require_staff": True,
        "verify_image": True,
    },
    "profile_image": {
        "visibility": "private",
        "subdir": "private/profiles",
        "extensions": IMAGE_EXTENSIONS,
        "require_staff": False,
        "verify_image": True,
    },
    "support_attachment": {
        "visibility": "private",
        "subdir": "private/support",
        "extensions": DOC_EXTENSIONS,
        "require_staff": False,
        "verify_image": False,
    },
    "return_attachment": {
        "visibility": "private",
        "subdir": "private/returns",
        "extensions": DOC_EXTENSIONS,
        "require_staff": False,
        "verify_image": False,
    },
    "csv_import": {
        "visibility": "private",
        "subdir": "private/imports",
        "extensions": CSV_EXTENSIONS,
        "require_staff": True,
        "verify_image": False,
    },
}


class FileMetadataResponse(BaseModel):
    id: int
    owner_id: int | None = None
    original_filename: str
    content_type: str
    file_size: int
    checksum_sha256: str
    visibility: str
    purpose: str
    public_url: str | None = None
    download_url: str


def _sanitize_filename(filename: str) -> str:
    base = Path(filename).name
    return re.sub(r"[^a-zA-Z0-9._-]", "_", base)[:180] or "upload.bin"


async def save_uploaded_file(
    db: Session,
    *,
    upload: UploadFile,
    purpose: str,
    actor: User,
    ip_address: str | None = None,
) -> FileMetadataResponse:
    if purpose not in PURPOSE_RULES:
        raise AppException(f"Unsupported upload purpose '{purpose}'.", code="INVALID_FILE_PURPOSE")

    rule = PURPOSE_RULES[purpose]
    if rule["require_staff"]:
        roles = set(actor.role_names)
        if not ({ROLE_ADMIN, ROLE_SUPERADMIN} & roles):
            raise AuthorizationError("Only administrators may upload files for this purpose.")

    orig_name = _sanitize_filename(upload.filename or "file")
    ext = Path(orig_name).suffix.lower()
    if not ext or ext in FORBIDDEN_EXTENSIONS or ext not in rule["extensions"]:  # type: ignore[operator]
        raise AppException(
            f"File extension '{ext or 'none'}' is not permitted for '{purpose}'.",
            status_code=400,
            code="INVALID_FILE_TYPE",
        )

    raw_bytes = await upload.read(settings.MAX_UPLOAD_SIZE + 1)
    if len(raw_bytes) == 0:
        raise AppException("Uploaded file cannot be empty.", status_code=400, code="EMPTY_FILE")
    if len(raw_bytes) > settings.MAX_UPLOAD_SIZE:
        raise AppException(
            f"File exceeds maximum allowed size of {settings.MAX_UPLOAD_SIZE} bytes.",
            status_code=413,
            code="FILE_TOO_LARGE",
        )

    if rule["verify_image"]:
        try:
            with Image.open(io.BytesIO(raw_bytes)) as img:
                img.verify()
        except (UnidentifiedImageError, OSError) as exc:
            raise AppException("Uploaded file is not a valid image.", status_code=400, code="CORRUPT_IMAGE") from exc

    stored_name = f"{uuid.uuid4().hex}{ext}"
    target_dir = Path(settings.UPLOAD_DIRECTORY) / str(rule["subdir"])
    target_dir.mkdir(parents=True, exist_ok=True)
    full_path = target_dir / stored_name
    full_path.write_bytes(raw_bytes)

    digest = hashlib.sha256(raw_bytes).hexdigest()
    visibility = str(rule["visibility"])
    public_url = f"/storage/public/products/{stored_name}" if visibility == "public" else None

    record = UploadedFile(
        owner_id=actor.id,
        original_filename=orig_name,
        stored_filename=stored_name,
        storage_path=str(full_path),
        public_url=public_url,
        content_type=upload.content_type or "application/octet-stream",
        file_size=len(raw_bytes),
        checksum_sha256=digest,
        visibility=visibility,
        purpose=purpose,
        is_deleted=False,
    )
    db.add(record)
    db.flush()

    record_audit_event(
        db,
        action_type="file.uploaded",
        resource_type="file",
        resource_id=record.id,
        actor=actor,
        ip_address=ip_address,
        metadata={"purpose": purpose, "size": len(raw_bytes), "visibility": visibility},
    )
    db.commit()
    db.refresh(record)

    return FileMetadataResponse(
        id=record.id,
        owner_id=record.owner_id,
        original_filename=record.original_filename,
        content_type=record.content_type,
        file_size=record.file_size,
        checksum_sha256=record.checksum_sha256,
        visibility=record.visibility,
        purpose=record.purpose,
        public_url=record.public_url,
        download_url=f"{settings.API_V1_PREFIX}/files/{record.id}",
    )


def get_file_for_download(db: Session, file_id: int, requester: User | None) -> UploadedFile:
    record = db.get(UploadedFile, file_id)
    if record is None or record.is_deleted:
        raise NotFoundError("File not found.")

    if record.visibility != "public":
        if requester is None:
            raise AuthorizationError("Authentication is required to access private files.")
        if record.owner_id is not None:
            assert_owner_or_staff(requester, record.owner_id)
        else:
            roles = set(requester.role_names)
            if not ({ROLE_ADMIN, ROLE_SUPERADMIN} & roles):
                raise AuthorizationError("Staff authorization required for system file.")

    path = Path(record.storage_path)
    if not path.exists():
        raise NotFoundError("Stored file content is unavailable on disk.")
    return record


def delete_file(db: Session, file_id: int, actor: User, ip_address: str | None = None) -> None:
    record = db.get(UploadedFile, file_id)
    if record is None or record.is_deleted:
        raise NotFoundError("File not found.")

    if record.owner_id is not None:
        assert_owner_or_staff(actor, record.owner_id)
    else:
        roles = set(actor.role_names)
        if not ({ROLE_ADMIN, ROLE_SUPERADMIN} & roles):
            raise AuthorizationError("Insufficient permissions to delete file.")

    path = Path(record.storage_path)
    if path.exists():
        path.unlink(missing_ok=True)
    record.is_deleted = True

    record_audit_event(
        db,
        action_type="file.deleted",
        resource_type="file",
        resource_id=record.id,
        actor=actor,
        ip_address=ip_address,
    )
    db.commit()
