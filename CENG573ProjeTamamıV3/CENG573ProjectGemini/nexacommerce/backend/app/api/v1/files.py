from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.deps import (
    RequestContext,
    get_current_user,
    get_db,
    get_optional_user,
    get_request_context,
)
from app.models.iam import User
from app.schemas.common import MessageResponse
from app.services import file_service
from app.services.file_service import FileMetadataResponse

router = APIRouter(prefix="/files", tags=["File Management"])


@router.post("/upload", response_model=FileMetadataResponse, status_code=status.HTTP_201_CREATED)
async def upload_file(
    file: UploadFile = File(...),
    purpose: str = Form(default="support_attachment"),
    user: User = Depends(get_current_user),
    ctx: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
) -> FileMetadataResponse:
    """Upload and validate a file for product images, profile avatars, returns, support tickets, or imports."""
    return await file_service.save_uploaded_file(
        db,
        upload=file,
        purpose=purpose,
        actor=user,
        ip_address=ctx.ip_address,
    )


@router.get("/{file_id}")
def retrieve_file(
    file_id: int,
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    """Download or preview an uploaded file with public/private ownership enforcement."""
    record = file_service.get_file_for_download(db, file_id, user)
    disposition = "inline" if record.content_type.startswith("image/") else "attachment"
    return FileResponse(
        path=record.storage_path,
        media_type=record.content_type,
        filename=record.original_filename,
        content_disposition_type=disposition,
    )


@router.delete("/{file_id}", response_model=MessageResponse)
def remove_file(
    file_id: int,
    user: User = Depends(get_current_user),
    ctx: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
) -> MessageResponse:
    """Delete an uploaded file if the caller is the owner or an administrator."""
    file_service.delete_file(db, file_id, user, ctx.ip_address)
    return MessageResponse(message="File deleted.")
