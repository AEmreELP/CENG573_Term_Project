from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import RequestContext, get_current_user, get_db, get_request_context
from app.models.iam import User
from app.schemas.common import PaginatedResponse
from app.schemas.support import (
    SupportMessageCreateRequest,
    SupportTicketCreateRequest,
    SupportTicketResponse,
    SupportTicketStatusUpdateRequest,
)
from app.services import support_service

router = APIRouter(prefix="/support", tags=["Customer Support"])


@router.get("/tickets", response_model=PaginatedResponse[SupportTicketResponse])
def list_support_tickets(
    all_tickets: bool = Query(default=False, description="When true, staff see all customer support tickets"),
    status_filter: str | None = Query(default=None, alias="status"),
    category: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[SupportTicketResponse]:
    """List support tickets for the customer (or all tickets when requested by staff)."""
    return support_service.list_tickets(
        db,
        user,
        all_tickets=all_tickets,
        status_filter=status_filter,
        category_filter=category,
        page=page,
        page_size=page_size,
    )


@router.post("/tickets", response_model=SupportTicketResponse, status_code=status.HTTP_201_CREATED)
def create_support_ticket(
    payload: SupportTicketCreateRequest,
    user: User = Depends(get_current_user),
    ctx: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
) -> SupportTicketResponse:
    """Open a new customer support ticket with initial message and optional attachment."""
    return support_service.create_ticket(db, user, payload, ctx.ip_address)


@router.get("/tickets/{ticket_id}", response_model=SupportTicketResponse)
def get_support_ticket(
    ticket_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SupportTicketResponse:
    """Retrieve a support ticket conversation thread."""
    return support_service.get_ticket_detail(db, ticket_id, user)


@router.post("/tickets/{ticket_id}/messages", response_model=SupportTicketResponse, status_code=status.HTTP_201_CREATED)
def post_support_message(
    ticket_id: int,
    payload: SupportMessageCreateRequest,
    user: User = Depends(get_current_user),
    ctx: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
) -> SupportTicketResponse:
    """Post a customer message or staff reply on an existing support ticket."""
    return support_service.add_ticket_message(db, ticket_id, user, payload, ctx.ip_address)


@router.patch("/tickets/{ticket_id}/status", response_model=SupportTicketResponse)
def patch_support_ticket_status(
    ticket_id: int,
    payload: SupportTicketStatusUpdateRequest,
    user: User = Depends(get_current_user),
    ctx: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
) -> SupportTicketResponse:
    """Close, reopen, assign, or update priority on a support ticket."""
    return support_service.update_ticket_status(db, ticket_id, user, payload, ctx.ip_address)
