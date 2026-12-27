from typing import Optional
from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.deps import get_current_user, get_request_meta
from app.core.exceptions import AppError
from app.models.commerce import Order
from app.models.iam import User
from app.schemas.commerce import (
    OrderCancelRequest,
    OrderCreateRequest,
    OrderOut,
    ReturnRequestCreate,
    ReturnRequestOut,
)
from app.schemas.common import PaginatedResponse, build_paginated
from app.services.order_service import (
    cancel_order,
    create_order_from_cart,
    get_or_generate_order_invoice_bytes,
    serialize_order,
)
from app.services.payment_service import create_return_request

router = APIRouter(prefix="/orders", tags=["Orders"])


def _get_accessible_order(db: Session, order_id: int, user: User) -> Order:
    order = db.query(Order).filter(Order.id == order_id).first()
    if order is None:
        raise AppError(404, "order_not_found", "Order not found.")
    is_staff = bool({"admin", "super_admin"}.intersection(user.role_names))
    if not is_staff and order.user_id != user.id:
        raise AppError(403, "forbidden_order_access", "You do not have permission to access this order.")
    return order


@router.post("", response_model=OrderOut, status_code=status.HTTP_201_CREATED)
def create_order_endpoint(
    payload: OrderCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req_id, ip, _ = get_request_meta(request)
    return create_order_from_cart(db, user=current_user, payload=payload, request_id=req_id, ip_address=ip)


@router.get("", response_model=PaginatedResponse[OrderOut])
def list_orders_endpoint(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=50),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Order).filter(Order.user_id == current_user.id)
    if status_filter:
        q = q.filter(Order.status == status_filter)
    q = q.order_by(Order.created_at.desc(), Order.id.desc())
    total = q.count()
    rows = q.offset((page - 1) * page_size).limit(page_size).all()
    return build_paginated([serialize_order(db, o) for o in rows], total=total, page=page, page_size=page_size)


@router.get("/{order_id}", response_model=OrderOut)
def get_order_detail_endpoint(
    order_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    order = _get_accessible_order(db, order_id, current_user)
    return serialize_order(db, order)


@router.post("/{order_id}/cancel", response_model=OrderOut)
def cancel_order_endpoint(
    order_id: int,
    request: Request,
    payload: Optional[OrderCancelRequest] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req_id, ip, _ = get_request_meta(request)
    order = _get_accessible_order(db, order_id, current_user)
    reason = payload.reason if payload else "Customer requested cancellation"
    return cancel_order(db, order=order, actor=current_user, reason=reason, request_id=req_id, ip_address=ip)


@router.get("/{order_id}/invoice")
def download_order_invoice_endpoint(
    order_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    order = _get_accessible_order(db, order_id, current_user)
    inv_num, pdf_bytes = get_or_generate_order_invoice_bytes(db, order)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{inv_num}.pdf"'},
    )


@router.post("/{order_id}/returns", response_model=ReturnRequestOut, status_code=status.HTTP_201_CREATED)
def request_order_return_endpoint(
    order_id: int,
    payload: ReturnRequestCreate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req_id, ip, _ = get_request_meta(request)
    return create_return_request(
        db,
        user=current_user,
        order_id=order_id,
        payload=payload,
        request_id=req_id,
        ip_address=ip,
    )
