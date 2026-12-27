"""File upload/download and support tickets."""
from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import Page, current_user, optional_user, paging
from app.core.db import get_db
from app.core.errors import Conflict, Forbidden, Invalid, NotFound
from app.models import ReturnRequest, SupportMessage, SupportTicket, UploadedFile, User
from app.repositories.common import paginate
from app.schemas import common as s
from app.schemas.responses import FileOut
from app.services import app_settings, audit, files, notifications

router = APIRouter()


@router.post("/files/upload", status_code=201, tags=["Files"], response_model=FileOut)
def upload(file: UploadFile = File(...), purpose: str = Form(...), return_id: int | None = Form(None),
           user: User = Depends(current_user), db: Session = Depends(get_db)):
    if purpose == "product_image" and "products:manage" not in user.permission_codes:
        raise Forbidden("Only staff can upload product images.")
    if purpose == "import" and "data:import" not in user.permission_codes:
        raise Forbidden("Only staff can upload import files.")
    if return_id is not None:
        request = db.get(ReturnRequest, return_id) if 0 < return_id < 2**31 else None
        if purpose != "return" or not request or request.user_id != user.id:
            raise NotFound("Return request was not found.")
    row = files.store(db, user, file.filename, file.file, purpose, return_id)
    db.commit()
    return files.serialize(row)


@router.get("/files/{file_id}", tags=["Files"], response_class=FileResponse)
def download(file_id: int, user: User | None = Depends(optional_user), db: Session = Depends(get_db)):
    row, path = files.fetch(db, user, file_id)
    inline = row.content_type.startswith("image/")
    return FileResponse(path, media_type=row.content_type, filename=row.original_name,
                        content_disposition_type="inline" if inline else "attachment",
                        headers={"X-Content-Type-Options": "nosniff",
                                 "Cache-Control": "public, max-age=86400" if row.is_public else "private, no-store"})


@router.delete("/files/{file_id}", status_code=204, tags=["Files"])
def delete(file_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    files.delete(db, user, file_id)
    db.commit()


def message_out(db: Session, m: SupportMessage) -> dict:
    author = db.get(User, m.author_id)
    file = db.get(UploadedFile, m.file_id) if m.file_id else None
    return {"id": m.id, "body": m.body, "is_staff": m.is_staff, "author": author.first_name,
            "file": files.serialize(file) if file and not file.deleted_at else None,
            "created_at": m.created_at.isoformat()}


def ticket_out(db: Session, t: SupportTicket, detail: bool = False) -> dict:
    data = {"id": t.id, "subject": t.subject, "category": t.category, "priority": t.priority, "status": t.status,
            "customer_id": t.user_id, "assignee_id": t.assignee_id, "created_at": t.created_at.isoformat(),
            "updated_at": t.updated_at.isoformat()}
    if detail:
        data["messages"] = [message_out(db, m) for m in t.messages]
    return data


def accessible(db: Session, user: User, ticket_id: int) -> SupportTicket:
    ticket = db.get(SupportTicket, ticket_id) if 0 < ticket_id < 2**31 else None
    if not ticket or (ticket.user_id != user.id and "support:manage" not in user.permission_codes):
        raise NotFound("Ticket was not found.")
    return ticket


def attachment(db: Session, user: User, file_id: int | None) -> int | None:
    if file_id is None:
        return None
    row = db.get(UploadedFile, file_id)
    if not row or row.owner_id != user.id or row.purpose != "support" or row.deleted_at:
        raise Invalid("Invalid attachment.")
    return row.id


@router.get("/support/tickets", tags=["Support"])
def tickets(page: Page = Depends(paging), user: User = Depends(current_user), db: Session = Depends(get_db)):
    stmt = select(SupportTicket).where(SupportTicket.user_id == user.id).order_by(SupportTicket.id.desc())
    return paginate(db, stmt, page.page, page.size, lambda t: ticket_out(db, t))


@router.post("/support/tickets", status_code=201, tags=["Support"])
def create_ticket(body: s.TicketIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not app_settings.feature_enabled(db, "support"):
        raise NotFound("Support tickets are disabled.")
    ticket = SupportTicket(user_id=user.id, subject=body.subject, category=body.category, priority=body.priority,
                           messages=[SupportMessage(author_id=user.id, body=body.message,
                                                    file_id=attachment(db, user, body.file_id))])
    db.add(ticket)
    db.flush()
    audit.record(db, user, "ticket.create", "ticket", ticket.id)
    db.commit()
    db.refresh(ticket)
    return ticket_out(db, ticket, True)


@router.get("/support/tickets/{ticket_id}", tags=["Support"])
def ticket(ticket_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return ticket_out(db, accessible(db, user, ticket_id), True)


@router.post("/support/tickets/{ticket_id}/messages", status_code=201, tags=["Support"])
def reply(ticket_id: int, body: s.MessageIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    row = accessible(db, user, ticket_id)
    if row.status == "closed":
        raise Conflict("Reopen the ticket before replying.", code="invalid_transition")
    staff = row.user_id != user.id
    row.messages.append(SupportMessage(author_id=user.id, body=body.body, is_staff=staff,
                                       file_id=attachment(db, user, body.file_id)))
    row.status = "pending" if staff else "open"  # pending = waiting for the customer
    if staff:
        notifications.queue(db, db.get(User, row.user_id), "ticket_reply", ticket=row.id, subject=row.subject)
    db.commit()
    db.refresh(row)
    return ticket_out(db, row, True)


@router.post("/support/tickets/{ticket_id}/{action}", tags=["Support"])
def close_reopen(ticket_id: int, action: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if action not in ("close", "reopen"):
        raise NotFound("Unknown action.")
    row = accessible(db, user, ticket_id)
    row.status = "closed" if action == "close" else "open"
    audit.record(db, user, f"ticket.{action}", "ticket", row.id)
    db.commit()
    db.refresh(row)
    return ticket_out(db, row, True)
