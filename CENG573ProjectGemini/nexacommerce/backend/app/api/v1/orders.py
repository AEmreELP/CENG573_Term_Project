from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import (
    RequestContext,
    assert_owner_or_staff,
    get_current_user,
    get_db,
    get_request_context,
)
from app.core.exceptions import AppException, NotFoundError
from app.models.iam import User
from app.models.orders import Order
from app.schemas.common import PaginatedResponse
from app.schemas.orders import (
    OrderCancelRequest,
    OrderCreateRequest,
    OrderResponse,
    ReturnCreateRequest,
    ReturnRequestResponse,
)
from app.services import order_service, return_service

router = APIRouter(prefix="/orders", tags=["Orders & Returns"])


@router.post("", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
def create_order(
    payload: OrderCreateRequest,
    user: User = Depends(get_current_user),
    ctx: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
) -> OrderResponse:
    """Create an order from the authenticated user's cart and reserve inventory."""
    return order_service.create_order_from_cart(db, user, payload, ctx)


@router.get("", response_model=PaginatedResponse[OrderResponse])
def list_my_orders(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=15, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[OrderResponse]:
    """List order history for the authenticated customer."""
    return order_service.list_orders_for_user(db, user.id, page=page, page_size=page_size)


@router.get("/{order_id}", response_model=OrderResponse)
def get_order(
    order_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderResponse:
    """Retrieve complete order details, status timeline, shipments, and invoice summary."""
    return order_service.get_order_detail(db, order_id, user)


@router.post("/{order_id}/cancel", response_model=OrderResponse)
def cancel_order(
    order_id: int,
    payload: OrderCancelRequest,
    user: User = Depends(get_current_user),
    ctx: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
) -> OrderResponse:
    """Cancel an eligible order and release or restock inventory."""
    return order_service.cancel_order(db, order_id, user, payload.reason, ctx.ip_address)


@router.get("/{order_id}/invoice")
def download_order_invoice(
    order_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    """Generate (if not yet generated) and download the official PDF invoice for an order."""
    order = db.scalar(select(Order).options(selectinload(Order.items)).where(Order.id == order_id))
    if order is None:
        raise NotFoundError("Order not found.")
    assert_owner_or_staff(user, order.user_id)

    if order.status == "pending_payment" or order.status == "canceled":
        raise AppException("Invoices are available once an order payment has been confirmed.", code="INVOICE_NOT_AVAILABLE")

    inv = order_service.ensure_order_invoice(db, order)
    db.commit()
    if not inv.pdf_path or not Path(inv.pdf_path).exists():
        raise NotFoundError("Invoice PDF file could not be located.")

    return FileResponse(
        path=inv.pdf_path,
        media_type="application/pdf",
        filename=f"{inv.invoice_number}.pdf",
    )


@router.post("/{order_id}/returns", response_model=ReturnRequestResponse, status_code=status.HTTP_201_CREATED)
def submit_order_return(
    order_id: int,
    payload: ReturnCreateRequest,
    user: User = Depends(get_current_user),
    ctx: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
) -> ReturnRequestResponse:
    """Submit a product return request for eligible order items."""
    return return_service.create_return_request(db, order_id, user, payload, ctx.ip_address)
