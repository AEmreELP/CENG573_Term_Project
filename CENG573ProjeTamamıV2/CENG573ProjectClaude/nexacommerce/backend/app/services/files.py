"""Local file storage with database metadata. Uploads are never executed or served with a guessed type."""
import io
import secrets
from pathlib import Path

from PIL import Image, UnidentifiedImageError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import Invalid, NotFound
from app.core.security import now
from app.models import ReturnRequest, SupportMessage, SupportTicket, UploadedFile, User
from app.services import audit

PURPOSES = {"avatar": {"image"}, "product_image": {"image"}, "support": {"image", "pdf", "text"},
            "return": {"image", "pdf"}, "import": {"csv"}}
IMAGE_TYPES = {"JPEG": ("jpg", "image/jpeg"), "PNG": ("png", "image/png"), "WEBP": ("webp", "image/webp")}
Image.MAX_IMAGE_PIXELS = 25_000_000


def read_limited(stream) -> bytes:
    data = stream.read(settings.MAX_UPLOAD_SIZE + 1)
    if len(data) > settings.MAX_UPLOAD_SIZE:
        raise Invalid("The file is too large.", code="file_too_large")
    if not data:
        raise Invalid("The file is empty.")
    return data


def inspect(data: bytes, filename: str, allowed: set[str]) -> tuple[bytes, str, str]:
    """Validates by content. Returns (bytes to store, extension, content type)."""
    suffix = Path(filename).suffix.lower()
    if "pdf" in allowed and suffix == ".pdf" and data.startswith(b"%PDF-"):
        return data, "pdf", "application/pdf"
    for kind, ext, mime in (("csv", ".csv", "text/csv"), ("text", ".txt", "text/plain")):
        if kind in allowed and suffix == ext:
            try:
                text = data.decode("utf-8-sig")
            except UnicodeDecodeError:
                raise Invalid("Text files must be UTF-8 encoded.", code="invalid_file_type")
            if "\x00" in text:
                raise Invalid("Binary content is not allowed.", code="invalid_file_type")
            return data, ext[1:], mime
    if "image" in allowed and suffix in (".jpg", ".jpeg", ".png", ".webp"):
        try:
            with Image.open(io.BytesIO(data)) as image:
                fmt = image.format
                if fmt not in IMAGE_TYPES:
                    raise Invalid("Unsupported image format.", code="invalid_file_type")
                # Re-encoding drops metadata and any appended payload.
                out = io.BytesIO()
                image.save(out, format=fmt)
        except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
            raise Invalid("The image could not be read.", code="invalid_file_type")
        ext, mime = IMAGE_TYPES[fmt]
        return out.getvalue(), ext, mime
    raise Invalid("This file type is not allowed.", code="invalid_file_type")


def store(db: Session, user: User, filename: str, stream, purpose: str, return_id: int | None = None) -> UploadedFile:
    if purpose not in PURPOSES:
        raise Invalid("Unknown upload purpose.")
    data, ext, mime = inspect(read_limited(stream), filename or "", PURPOSES[purpose])
    public = purpose == "product_image"
    relative = f"{'public' if public else 'private'}/{purpose}/{secrets.token_hex(20)}.{ext}"
    path = Path(settings.UPLOAD_DIRECTORY) / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    name = Path(filename).name.replace('"', "").replace("\r", "").replace("\n", "")[:200]
    row = UploadedFile(owner_id=user.id, purpose=purpose, original_name=name, storage_path=relative,
                       content_type=mime, size=len(data), is_public=public, return_id=return_id)
    db.add(row)
    db.flush()
    audit.record(db, user, "file.upload", "file", row.id, purpose=purpose, size=len(data))
    return row


def can_read(db: Session, user: User | None, row: UploadedFile) -> bool:
    if row.is_public:
        return True
    if user is None:
        return False
    if row.owner_id == user.id:
        return True
    permissions = user.permission_codes
    if row.purpose == "support":
        if "support:manage" in permissions:
            return True
        # Staff replies may carry attachments the ticket owner must be able to open.
        from sqlalchemy import select
        return db.scalar(select(SupportTicket.id).join(SupportMessage).where(
            SupportMessage.file_id == row.id, SupportTicket.user_id == user.id)) is not None
    if row.purpose == "return":
        if "returns:manage" in permissions:
            return True
        return bool(row.return_id and db.get(ReturnRequest, row.return_id).user_id == user.id)
    if row.purpose == "avatar":
        return "users:read" in permissions
    return "products:manage" in permissions


def fetch(db: Session, user: User | None, file_id: int) -> tuple[UploadedFile, Path]:
    row = db.get(UploadedFile, file_id)
    if row is None or row.deleted_at or not can_read(db, user, row):
        raise NotFound("File was not found.")
    root = Path(settings.UPLOAD_DIRECTORY).resolve()
    path = (root / row.storage_path).resolve()
    if root not in path.parents or not path.is_file():
        raise NotFound("File was not found.")
    return row, path


def delete(db: Session, user: User, file_id: int) -> None:
    row = db.get(UploadedFile, file_id)
    manages = row is not None and row.purpose == "product_image" and "products:manage" in user.permission_codes
    if row is None or row.deleted_at or not (row.owner_id == user.id or manages):
        raise NotFound("File was not found.")
    row.deleted_at = now()
    (Path(settings.UPLOAD_DIRECTORY) / row.storage_path).unlink(missing_ok=True)
    audit.record(db, user, "file.delete", "file", row.id)


def serialize(row: UploadedFile) -> dict:
    return {"id": row.id, "name": row.original_name, "purpose": row.purpose, "content_type": row.content_type,
            "size": row.size, "is_public": row.is_public, "url": f"/api/v1/files/{row.id}"}
