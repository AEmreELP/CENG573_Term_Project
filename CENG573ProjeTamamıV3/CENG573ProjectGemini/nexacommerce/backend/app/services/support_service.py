from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import assert_owner_or_staff
from app.core.exceptions import NotFoundError
from app.core.rbac import ROLE_ADMIN, ROLE_SUPERADMIN
from app.models.admin import SupportMessage, SupportTicket
from app.models.iam import User
from app.schemas.common import PaginatedResponse, PaginationMeta
from app.schemas.support import (
    SupportMessageCreateRequest,
    SupportMessageResponse,
    SupportTicketCreateRequest,
    SupportTicketResponse,
    SupportTicketStatusUpdateRequest,
)
from app.services.audit_service import record_audit_event
from app.services.notification_service import create_and_dispatch_notification


def _ticket_options():
    return (
        selectinload(SupportTicket.user),
        selectinload(SupportTicket.assignee),
        selectinload(SupportTicket.messages).selectinload(SupportMessage.sender),
    )


def format_ticket_response(ticket: SupportTicket) -> SupportTicketResponse:
    return SupportTicketResponse(
        id=ticket.id,
        ticket_number=ticket.ticket_number,
        user_id=ticket.user_id,
        customer_email=ticket.user.email if ticket.user else None,
        customer_name=ticket.user.full_name if ticket.user else None,
        order_id=ticket.order_id,
        assigned_to=ticket.assigned_to,
        assignee_name=ticket.assignee.full_name if ticket.assignee else None,
        category=ticket.category,
        priority=ticket.priority,
        status=ticket.status,
        subject=ticket.subject,
        closed_at=ticket.closed_at,
        created_at=ticket.created_at,
        updated_at=ticket.updated_at,
        messages=[
            SupportMessageResponse(
                id=m.id,
                ticket_id=m.ticket_id,
                sender_id=m.sender_id,
                sender_name=m.sender.full_name if m.sender else "User",
                is_staff_reply=m.is_staff_reply,
                message=m.message,
                attachment_file_id=m.attachment_file_id,
                created_at=m.created_at,
            )
            for m in ticket.messages
        ],
    )


def create_ticket(
    db: Session,
    user: User,
    payload: SupportTicketCreateRequest,
    ip_address: str | None = None,
) -> SupportTicketResponse:
    t_num = f"TKT-{uuid.uuid4().hex[:8].upper()}"
    ticket = SupportTicket(
        ticket_number=t_num,
        user_id=user.id,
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
            sender_id=user.id,
            is_staff_reply=False,
            message=payload.message.strip(),
            attachment_file_id=payload.attachment_file_id,
        )
    )

    record_audit_event(
        db,
        action_type="support.ticket_created",
        resource_type="support_ticket",
        resource_id=ticket.id,
        actor=user,
        ip_address=ip_address,
        metadata={"ticket_number": t_num, "category": payload.category},
    )
    db.commit()

    reloaded = db.scalar(select(SupportTicket).options(*_ticket_options()).where(SupportTicket.id == ticket.id))
    if reloaded is None:
        raise NotFoundError("Support ticket not found.")
    return format_ticket_response(reloaded)


def list_tickets(
    db: Session,
    requester: User,
    *,
    all_tickets: bool = False,
    status_filter: str | None = None,
    category_filter: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> PaginatedResponse[SupportTicketResponse]:
    roles = set(requester.role_names)
    is_staff = bool({ROLE_ADMIN, ROLE_SUPERADMIN} & roles)

    stmt = select(SupportTicket)
    if not (all_tickets and is_staff):
        stmt = stmt.where(SupportTicket.user_id == requester.id)
    if status_filter:
        stmt = stmt.where(SupportTicket.status == status_filter)
    if category_filter:
        stmt = stmt.where(SupportTicket.category == category_filter)

    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    rows = db.scalars(
        stmt.options(*_ticket_options())
        .order_by(SupportTicket.updated_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return PaginatedResponse(
        items=[format_ticket_response(t) for t in rows],
        meta=PaginationMeta.create(page=page, page_size=page_size, total_items=total),
    )


def get_ticket_detail(db: Session, ticket_id: int, requester: User) -> SupportTicketResponse:
    ticket = db.scalar(select(SupportTicket).options(*_ticket_options()).where(SupportTicket.id == ticket_id))
    if ticket is None:
        raise NotFoundError("Support ticket not found.")
    assert_owner_or_staff(requester, ticket.user_id)
    return format_ticket_response(ticket)


def add_ticket_message(
    db: Session,
    ticket_id: int,
    sender: User,
    payload: SupportMessageCreateRequest,
    ip_address: str | None = None,
) -> SupportTicketResponse:
    ticket = db.scalar(select(SupportTicket).options(*_ticket_options()).where(SupportTicket.id == ticket_id))
    if ticket is None:
        raise NotFoundError("Support ticket not found.")
    assert_owner_or_staff(sender, ticket.user_id)

    roles = set(sender.role_names)
    is_staff = bool({ROLE_ADMIN, ROLE_SUPERADMIN} & roles) and sender.id != ticket.user_id

    db.add(
        SupportMessage(
            ticket_id=ticket.id,
            sender_id=sender.id,
            is_staff_reply=is_staff,
            message=payload.message.strip(),
            attachment_file_id=payload.attachment_file_id,
        )
    )

    if is_staff:
        ticket.status = "waiting_customer" if ticket.status == "open" else "in_progress"
        if ticket.assigned_to is None:
            ticket.assigned_to = sender.id
        if ticket.user is not None:
            create_and_dispatch_notification(
                db,
                notification_type="support_reply",
                user=ticket.user,
                context={"ticket_number": ticket.ticket_number, "ticket_subject": ticket.subject},
            )
    else:
        if ticket.status in ("closed", "resolved", "waiting_customer"):
            ticket.status = "open"
            ticket.closed_at = None

    record_audit_event(
        db,
        action_type="support.message_posted",
        resource_type="support_ticket",
        resource_id=ticket.id,
        actor=sender,
        ip_address=ip_address,
        metadata={"is_staff_reply": is_staff},
    )
    db.commit()

    reloaded = db.scalar(select(SupportTicket).options(*_ticket_options()).where(SupportTicket.id == ticket.id))
    if reloaded is None:
        raise NotFoundError("Support ticket not found.")
    return format_ticket_response(reloaded)


def update_ticket_status(
    db: Session,
    ticket_id: int,
    actor: User,
    payload: SupportTicketStatusUpdateRequest,
    ip_address: str | None = None,
) -> SupportTicketResponse:
    ticket = db.scalar(select(SupportTicket).options(*_ticket_options()).where(SupportTicket.id == ticket_id))
    if ticket is None:
        raise NotFoundError("Support ticket not found.")
    assert_owner_or_staff(actor, ticket.user_id)

    ticket.status = payload.status
    if payload.status == "closed":
        ticket.closed_at = datetime.now(timezone.utc)
    elif payload.status == "open":
        ticket.closed_at = None

    roles = set(actor.role_names)
    if {ROLE_ADMIN, ROLE_SUPERADMIN} & roles:
        if payload.priority is not None:
            ticket.priority = payload.priority
        if payload.assigned_to is not None:
            ticket.assigned_to = payload.assigned_to

    record_audit_event(
        db,
        action_type="support.ticket_updated",
        resource_type="support_ticket",
        resource_id=ticket.id,
        actor=actor,
        ip_address=ip_address,
        metadata={"status": ticket.status},
    )
    db.commit()

    reloaded = db.scalar(select(SupportTicket).options(*_ticket_options()).where(SupportTicket.id == ticket.id))
    if reloaded is None:
        raise NotFoundError("Support ticket not found.")
    return format_ticket_response(reloaded)
