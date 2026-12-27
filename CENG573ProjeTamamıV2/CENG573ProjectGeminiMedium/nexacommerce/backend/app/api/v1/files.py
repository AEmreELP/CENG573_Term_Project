from typing import Optional
from fastapi import APIRouter, Depends, File, Form, Request, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.deps import get_current_user, get_current_user_optional, get_request_meta
from app.models.iam import User
from app.schemas.admin import UploadedFileOut
from app.schemas.common import MessageResponse
from app.services.file_service import (
    delete_file_record,
    handle_file_upload,
    resolve_file_for_download,
)

router = APIRouter(prefix="/files", tags=["Files"])


@router.post("/upload", response_model=UploadedFileOut, status_code=status.HTTP_201_CREATED)
async def upload_file_endpoint(
    request: Request,
    file: UploadFile = File(...),
    purpose: str = Form(default="support_attachment"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req_id, ip, _ = get_request_meta(request)
    return await handle_file_upload(
        db,
        file=file,
        purpose=purpose,
        user=current_user,
        request_id=req_id,
        ip_address=ip,
    )


@router.get("/{file_id}")
def get_file_endpoint(
    file_id: int,
    current_user: Optional[User] = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
):
    record, full_path = resolve_file_for_download(db, file_id=file_id, requester=current_user)
    return FileResponse(
        path=str(full_path),
        media_type=record.content_type,
        filename=record.original_filename,
        headers={"X-Content-Type-Options": "nosniff"},
    )


@router.delete("/{file_id}", response_model=MessageResponse)
def delete_file_endpoint(
    file_id: int,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req_id, ip, _ = get_request_meta(request)
    delete_file_record(db, file_id=file_id, requester=current_user, request_id=req_id, ip_address=ip)
    return MessageResponse(message="File deleted successfully.")
