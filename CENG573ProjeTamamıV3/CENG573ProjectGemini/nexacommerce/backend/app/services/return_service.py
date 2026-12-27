from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import assert_owner_or_staff
from app.core.exceptions import AppException, NotFoundError
from app.models.finance import Refund
from app.models.iam import User
from app.models.orders import Order, OrderItem, OrderStatusHistory, ReturnItem, ReturnRequest
from app.schemas.common import PaginatedResponse, PaginationMeta
from app.schemas.orders import (
    AdminRefundCreateRequest,
    AdminReturnUpdateRequest,
    RefundResponse,
    ReturnCreateRequest,
    ReturnItemResponse,
    ReturnRequestResponse,
)
from app.services.audit_service import record_audit_event
from app.services.inventory_service import restock_sold_items
from app.services.notification_service import create_and_dispatch_notification
from app.services.payment_service import create_refund

ELIGIBLE_RETURN_ORDER_STATUSES = {"paid", "processing", "shipped", "delivered", "partially_refunded", "return_requested"}


def format_return_response(ret: ReturnRequest) -> ReturnRequestResponse:
    return ReturnRequestResponse(
        id=ret.id,
        return_reference=ret.return_reference,
        order_id=ret.order_id,
        order_reference=ret.order.order_reference if ret.order else None,
        user_id=ret.user_id,
        status=ret.status,
        reason=ret.reason,
        customer_notes=ret.customer_notes,
        admin_notes=ret.admin_notes,
        inspection_result=ret.inspection_result,
        requested_refund_amount=Decimal(ret.requested_refund_amount),
        approved_refund_amount=Decimal(ret.approved_refund_amount) if ret.approved_refund_amount is not None else None,
        restock_items=ret.restock_items,
        attachment_file_id=ret.attachment_file_id,
        reviewed_at=ret.reviewed_at,
        created_at=ret.created_at,
        updated_at=ret.updated_at,
        items=[ReturnItemResponse.model_validate(i) for i in ret.items],
    )


def create_return_request(
    db: Session,
    order_id: int,
    user: User,
    payload: ReturnCreateRequest,
    ip_address: str | None = None,
) -> ReturnRequestResponse:
    order = db.scalar(select(Order).options(selectinload(Order.items)).where(Order.id == order_id))
    if order is None:
        raise NotFoundError("Order not found.")
    assert_owner_or_staff(user, order.user_id)

    if order.status not in ELIGIBLE_RETURN_ORDER_STATUSES:
        raise AppException(f"Order in '{order.status}' status is not eligible for product returns.", code="RETURN_NOT_ELIGIBLE")

    item_map = {oi.id: oi for oi in order.items}
    total_requested_refund = Decimal("0.00")
    return_items_to_create: list[tuple[OrderItem, int, str | None, Decimal]] = []

    for req_item in payload.items:
        oi = item_map.get(req_item.order_item_id)
        if oi is None:
            raise NotFoundError(f"Order item #{req_item.order_item_id} does not belong to this order.")
        remaining_qty = oi.quantity - oi.returned_quantity
        if req_item.quantity > remaining_qty:
            raise AppException(
                f"Cannot return {req_item.quantity} unit(s) of '{oi.product_name_snapshot}'; only {remaining_qty} eligible.",
                code="INVALID_RETURN_QUANTITY",
            )
        per_unit_refundable = (Decimal(oi.line_total) / Decimal(oi.quantity)).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        line_refund = (per_unit_refundable * req_item.quantity).quantize(Decimal("0.01"))
        total_requested_refund += line_refund
        return_items_to_create.append((oi, req_item.quantity, req_item.reason, line_refund))

    ret_ref = f"RET-{uuid.uuid4().hex[:10].upper()}"
    ret_req = ReturnRequest(
        return_reference=ret_ref,
        order_id=order.id,
        user_id=user.id,
        status="requested",
        reason=payload.reason.strip(),
        customer_notes=payload.customer_notes,
        requested_refund_amount=total_requested_refund,
        attachment_file_id=payload.attachment_file_id,
    )
    db.add(ret_req)
    db.flush()

    for oi, qty, r_reason, line_refund in return_items_to_create:
        db.add(
            ReturnItem(
                return_request_id=ret_req.id,
                order_item_id=oi.id,
                quantity=qty,
                reason=r_reason or payload.reason,
                refund_amount=line_refund,
            )
        )

    prev_status = order.status
    if order.status != "return_requested":
        order.status = "return_requested"
        db.add(
            OrderStatusHistory(
                order_id=order.id,
                from_status=prev_status,
                to_status="return_requested",
                note=f"Return request {ret_ref} submitted.",
                actor_id=user.id,
            )
        )

    record_audit_event(
        db,
        action_type="return.requested",
        resource_type="return_request",
        resource_id=ret_req.id,
        actor=user,
        ip_address=ip_address,
        metadata={"return_reference": ret_ref, "order_id": order.id, "amount": str(total_requested_refund)},
    )
    db.commit()

    reloaded = db.scalar(
        select(ReturnRequest)
        .options(selectinload(ReturnRequest.items), selectinload(ReturnRequest.order))
        .where(ReturnRequest.id == ret_req.id)
    )
    if reloaded is None:
        raise NotFoundError("Return request not found.")
    return format_return_response(reloaded)


def list_user_returns(db: Session, user_id: int) -> list[ReturnRequestResponse]:
    rows = db.scalars(
        select(ReturnRequest)
        .options(selectinload(ReturnRequest.items), selectinload(ReturnRequest.order))
        .where(ReturnRequest.user_id == user_id)
        .order_by(ReturnRequest.created_at.desc())
    ).all()
    return [format_return_response(r) for r in rows]


def list_user_refunds(db: Session, user_id: int) -> list[RefundResponse]:
    stmt = (
        select(Refund)
        .join(Order, Order.id == Refund.order_id)
        .where(Order.user_id == user_id)
        .order_by(Refund.created_at.desc())
    )
    rows = db.scalars(stmt).all()
    return [RefundResponse.model_validate(r) for r in rows]


def list_all_returns(
    db: Session, status_filter: str | None = None, page: int = 1, page_size: int = 20
) -> PaginatedResponse[ReturnRequestResponse]:
    base_stmt = select(ReturnRequest)
    if status_filter:
        base_stmt = base_stmt.where(ReturnRequest.status == status_filter)
    total = int(db.scalar(select(func.count()).select_from(base_stmt.subquery())) or 0)
    rows = db.scalars(
        base_stmt.options(selectinload(ReturnRequest.items), selectinload(ReturnRequest.order))
        .order_by(ReturnRequest.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return PaginatedResponse(
        items=[format_return_response(r) for r in rows],
        meta=PaginationMeta.create(page=page, page_size=page_size, total_items=total),
    )


def admin_update_return_request(
    db: Session,
    return_id: int,
    payload: AdminReturnUpdateRequest,
    actor: User,
    ip_address: str | None = None,
) -> ReturnRequestResponse:
    ret = db.scalar(
        select(ReturnRequest)
        .options(
            selectinload(ReturnRequest.items).selectinload(ReturnItem.order_item),
            selectinload(ReturnRequest.order),
        )
        .where(ReturnRequest.id == return_id)
    )
    if ret is None:
        raise NotFoundError("Return request not found.")

    prev_status = ret.status
    ret.status = payload.status
    if payload.admin_notes is not None:
        ret.admin_notes = payload.admin_notes
    if payload.inspection_result is not None:
        ret.inspection_result = payload.inspection_result
    ret.restock_items = payload.restock_items
    ret.reviewed_by = actor.id
    ret.reviewed_at = datetime.now(timezone.utc)

    approved_amt = (
        payload.approved_refund_amount
        if payload.approved_refund_amount is not None
        else Decimal(ret.requested_refund_amount)
    )
    ret.approved_refund_amount = approved_amt

    if payload.status in ("approved", "received", "inspected") and prev_status == "requested":
        for ri in ret.items:
            oi = ri.order_item
            if oi is not None:
                oi.returned_quantity = min(oi.quantity, oi.returned_quantity + ri.quantity)
                if payload.restock_items:
                    restock_sold_items(
                        db,
                        product_id=oi.product_id,
                        variant_id=oi.variant_id,
                        quantity=ri.quantity,
                        reference_id=ret.return_reference,
                        reason=f"Approved return {ret.return_reference} restocked",
                        actor_id=actor.id,
                    )
        if ret.order is not None and payload.status in ("received", "inspected"):
            ret.order.status = "returned"

    customer = db.get(User, ret.user_id)
    if customer:
        create_and_dispatch_notification(
            db,
            notification_type="return_update",
            user=customer,
            context={"return_reference": ret.return_reference, "status": ret.status},
        )

    record_audit_event(
        db,
        action_type=f"return.{payload.status}",
        resource_type="return_request",
        resource_id=ret.id,
        actor=actor,
        ip_address=ip_address,
        metadata={"return_reference": ret.return_reference, "approved_amount": str(approved_amt)},
    )
    db.commit()

    if payload.issue_refund_now and approved_amt > Decimal("0.00"):
        create_refund(
            db,
            AdminRefundCreateRequest(
                order_id=ret.order_id,
                return_request_id=ret.id,
                amount=approved_amt,
                reason=f"Refund for approved return {ret.return_reference}",
                restock_order_items=False,
            ),
            actor=actor,
            ip_address=ip_address,
        )

    reloaded = db.scalar(
        select(ReturnRequest)
        .options(selectinload(ReturnRequest.items), selectinload(ReturnRequest.order))
        .where(ReturnRequest.id == ret.id)
    )
    if reloaded is None:
        raise NotFoundError("Return request not found.")
    return format_return_response(reloaded)
