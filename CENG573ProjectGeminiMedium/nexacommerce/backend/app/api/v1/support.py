import secrets
from typing import Optional
from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.deps import get_current_user, get_request_meta
from app.core.exceptions import AppError
from app.core.security import utc_now
from app.integrations.email_service import send_templated_notification
from app.models.admin import SupportMessage, SupportTicket
from app.models.iam import User
from app.schemas.admin import (
    SupportMessageCreateRequest,
    SupportMessageOut,
    SupportTicketCreateRequest,
    SupportTicketOut,
    SupportTicketUpdateRequest,
)
from app.schemas.common import PaginatedResponse, build_paginated
from app.services.audit_service import record_audit_event

router = APIRouter(prefix="/support/tickets", tags=["Customer Support"])


def serialize_ticket(db: Session, ticket: SupportTicket) -> SupportTicketOut:
    owner = db.query(User).filter(User.id == ticket.user_id).first()
    msg_outs: list[SupportMessageOut] = []
    for m in sorted(ticket.messages, key=lambda x: x.id):
        sender = db.query(User).filter(User.id == m.sender_id).first()
        msg_outs.append(
            SupportMessageOut(
                id=m.id,
                ticket_id=m.ticket_id,
                sender_id=m.sender_id,
                sender_name=f"{sender.first_name} {sender.last_name}" if sender else "User",
                is_staff_reply=m.is_staff_reply,
                body=m.body,
                attachment_file_id=m.attachment_file_id,
                created_at=m.created_at,
            )
        )
    return SupportTicketOut(
        id=ticket.id,
        ticket_number=ticket.ticket_number,
        user_id=ticket.user_id,
        customer_email=owner.email if owner else None,
        assigned_admin_id=ticket.assigned_admin_id,
        order_id=ticket.order_id,
        category=ticket.category,
        priority=ticket.priority,
        status=ticket.status,
        subject=ticket.subject,
        messages=msg_outs,
        created_at=ticket.created_at,
        updated_at=ticket.updated_at,
    )


def _get_accessible_ticket(db: Session, ticket_id: int, user: User) -> SupportTicket:
    ticket = db.query(SupportTicket).filter(SupportTicket.id == ticket_id).first()
    if ticket is None:
        raise AppError(404, "ticket_not_found", "Support ticket not found.")
    is_staff = bool({"admin", "super_admin"}.intersection(user.role_names))
    if not is_staff and ticket.user_id != user.id:
        raise AppError(403, "forbidden_ticket_access", "You can only access your own support tickets.")
    return ticket


@router.get("", response_model=PaginatedResponse[SupportTicketOut])
def list_tickets_endpoint(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    category: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=15, ge=1, le=50),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    is_staff = bool({"admin", "super_admin"}.intersection(current_user.role_names))
    q = db.query(SupportTicket)
    if not is_staff:
        q = q.filter(SupportTicket.user_id == current_user.id)
    if status_filter:
        q = q.filter(SupportTicket.status == status_filter)
    if category:
        q = q.filter(SupportTicket.category == category)

    q = q.order_by(SupportTicket.updated_at.desc(), SupportTicket.id.desc())
    total = q.count()
    rows = q.offset((page - 1) * page_size).limit(page_size).all()
    return build_paginated([serialize_ticket(db, t) for t in rows], total=total, page=page, page_size=page_size)


@router.post("", response_model=SupportTicketOut, status_code=status.HTTP_201_CREATED)
def create_ticket_endpoint(
    payload: SupportTicketCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req_id, ip, _ = get_request_meta(request)
    now = utc_now()
    t_num = f"TKT-{now.strftime('%Y%m%d')}-{secrets.token_hex(2).upper()}"
    ticket = SupportTicket(
        ticket_number=t_num,
        user_id=current_user.id,
        order_id=payload.order_id,
        category=payload.category,
        priority=payload.priority,
        status="open",
        subject=payload.subject.strip(),
    )
    db.add(ticket)
    db.flush()

    db.add(
        SupportMessage(
            ticket_id=ticket.id,
            sender_id=current_user.id,
            is_staff_reply=False,
            body=payload.message.strip(),
            attachment_file_id=payload.attachment_file_id,
        )
    )
    record_audit_event(
        db,
        action_type="support.ticket_created",
        resource_type="support_ticket",
        resource_id=ticket.id,
        actor=current_user,
        request_id=req_id,
        ip_address=ip,
        metadata={"ticket_number": t_num, "category": ticket.category},
    )
    db.commit()
    db.refresh(ticket)
    return serialize_ticket(db, ticket)


@router.get("/{ticket_id}", response_model=SupportTicketOut)
def get_ticket_detail_endpoint(
    ticket_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ticket = _get_accessible_ticket(db, ticket_id, current_user)
    return serialize_ticket(db, ticket)


@router.post("/{ticket_id}/messages", response_model=SupportTicketOut, status_code=status.HTTP_201_CREATED)
def add_ticket_message_endpoint(
    ticket_id: int,
    payload: SupportMessageCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req_id, ip, _ = get_request_meta(request)
    ticket = _get_accessible_ticket(db, ticket_id, current_user)
    is_staff = bool({"admin", "super_admin"}.intersection(current_user.role_names))

    db.add(
        SupportMessage(
            ticket_id=ticket.id,
            sender_id=current_user.id,
            is_staff_reply=is_staff,
            body=payload.body.strip(),
            attachment_file_id=payload.attachment_file_id,
        )
    )
    if is_staff:
        if ticket.status == "open":
            ticket.status = "in_progress"
        if ticket.assigned_admin_id is None:
            ticket.assigned_admin_id = current_user.id
        owner = db.query(User).filter(User.id == ticket.user_id).first()
        if owner:
            send_templated_notification(
                db,
                user_id=owner.id,
                recipient_email=owner.email,
                notification_type="support_reply",
                context={
                    "first_name": owner.first_name,
                    "ticket_number": ticket.ticket_number,
                    "message_preview": payload.body[:120],
                },
            )
    else:
        if ticket.status in {"resolved", "closed"}:
            ticket.status = "open"

    record_audit_event(
        db,
        action_type="support.message_posted",
        resource_type="support_ticket",
        resource_id=ticket.id,
        actor=current_user,
        request_id=req_id,
        ip_address=ip,
        metadata={"is_staff_reply": is_staff},
    )
    db.commit()
    db.refresh(ticket)
    return serialize_ticket(db, ticket)


@router.patch("/{ticket_id}", response_model=SupportTicketOut)
def update_ticket_status_endpoint(
    ticket_id: int,
    payload: SupportTicketUpdateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req_id, ip, _ = get_request_meta(request)
    ticket = _get_accessible_ticket(db, ticket_id, current_user)
    is_staff = bool({"admin", "super_admin"}.intersection(current_user.role_names))

    if payload.status is not None:
        if not is_staff and payload.status not in {"open", "closed"}:
            raise AppError(403, "forbidden_ticket_status", "Customers can only close or reopen tickets.")
        ticket.status = payload.status

    if is_staff:
        if payload.priority is not None:
            ticket.priority = payload.priority
        if payload.assigned_admin_id is not None:
            ticket.assigned_admin_id = payload.assigned_admin_id

    record_audit_event(
        db,
        action_type="support.ticket_updated",
        resource_type="support_ticket",
        resource_id=ticket.id,
        actor=current_user,
        request_id=req_id,
        ip_address=ip,
        metadata={"status": ticket.status},
    )
    db.commit()
    db.refresh(ticket)
    return serialize_ticket(db, ticket)
