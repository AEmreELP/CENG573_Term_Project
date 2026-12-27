"""Return workflow: requested -> approved -> received -> refunded, or requested -> rejected.

Eligibility: delivered order, within the return window, quantity not already returned or pending.
Refund amount: the paid line total (after discount, with tax) pro rata. Cumulative rounding avoids penny drift.
Shipping is not refunded by returns.
"""
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import Conflict, Invalid, NotFound
from app.core.security import now
from app.models import OrderItem, ReturnItem, ReturnRequest, User
from app.services import audit, inventory, notifications, orders, payments, pricing

ACTIVE = ("requested", "approved", "received", "refunded")


def requested_quantity(db: Session, order_item_id: int) -> int:
    return db.scalar(select(func.coalesce(func.sum(ReturnItem.quantity), 0)).join(
        ReturnRequest, ReturnRequest.id == ReturnItem.return_id)
        .where(ReturnItem.order_item_id == order_item_id, ReturnRequest.status.in_(ACTIVE)))


def create(db: Session, user: User, order_id: int, reason: str, items: list[tuple[int, int]]) -> ReturnRequest:
    order = orders.lock(db, order_id)
    if order.user_id != user.id:
        raise NotFound("Order was not found.")
    if order.delivered_at is None or order.status not in ("delivered", "partially_refunded", "return_requested"):
        raise Invalid("Only delivered orders can be returned.", code="return_not_eligible")
    if order.delivered_at < now() - timedelta(days=settings.RETURN_WINDOW_DAYS):
        raise Invalid("The return window has closed.", code="return_not_eligible")
    if len({i for i, _ in items}) != len(items):
        raise Invalid("Each order item may only be listed once.")
    by_id = {i.id: i for i in order.items}
    for item_id, quantity in items:
        item = by_id.get(item_id)
        if item is None:
            raise Invalid("An item does not belong to this order.")
        if quantity > item.quantity - requested_quantity(db, item_id):
            raise Invalid(f"Too many units of {item.sku} requested.", code="return_not_eligible")
    before = order.status if order.status != "return_requested" else "delivered"
    request = ReturnRequest(order_id=order.id, user_id=user.id, reason=reason, status="requested",
                            order_status_before=before,
                            items=[ReturnItem(order_item_id=i, quantity=q) for i, q in items])
    db.add(request)
    db.flush()
    orders.set_status(db, order, "return_requested", user, "Return requested")
    audit.record(db, user, "return.create", "return", request.id)
    return request


def refund_amount(db: Session, request: ReturnRequest) -> Decimal:
    total = Decimal("0.00")
    for entry in request.items:
        item = db.get(OrderItem, entry.order_item_id)
        earlier = db.scalar(select(func.coalesce(func.sum(ReturnItem.quantity), 0)).join(
            ReturnRequest, ReturnRequest.id == ReturnItem.return_id)
            .where(ReturnItem.order_item_id == item.id, ReturnRequest.status.in_(ACTIVE),
                   ReturnRequest.id < request.id))
        upto = pricing.money(item.line_total * (earlier + entry.quantity) / item.quantity)
        total += upto - pricing.money(item.line_total * earlier / item.quantity)
    return total


def _locked(db: Session, return_id: int):
    request = db.get(ReturnRequest, return_id)
    if request is None:
        raise NotFound("Return request was not found.")
    order = orders.lock(db, request.order_id)
    db.refresh(request, with_for_update=True)
    return request, order


def act(db: Session, actor: User, return_id: int, action: str, notes: str = "", restock: bool = True) -> ReturnRequest:
    request, order = _locked(db, return_id)
    expected = {"approve": "requested", "reject": "requested", "receive": "approved", "refund": "received"}
    if action not in expected or request.status != expected[action]:
        raise Conflict(f"Cannot {action} a return that is {request.status}.", code="invalid_transition")
    customer = db.get(User, order.user_id)
    request.decided_by = actor.id
    if action == "approve":
        request.status = "approved"
        notifications.queue(db, customer, "return_approved", reference=order.reference)
    elif action == "reject":
        request.status = "rejected"
        request.inspection_notes = notes or None
        if order.status == "return_requested":
            orders.set_status(db, order, request.order_status_before, actor, "Return rejected")
        notifications.queue(db, customer, "return_rejected", reference=order.reference)
    elif action == "receive":
        request.status = "received"
        request.inspection_notes = notes
        for entry in request.items:
            item = db.get(OrderItem, entry.order_item_id)
            item.returned_quantity += entry.quantity
            if restock and item.inventory_id:
                inventory.restore(db, item.inventory_id, entry.quantity, order.id, actor.id, "Return received")
        if order.status == "return_requested" and all(i.returned_quantity >= i.quantity for i in order.items):
            orders.set_status(db, order, "returned", actor, "All items returned")
    else:
        payments.create_refund(db, actor, order.id, refund_amount(db, request), f"Return #{request.id}", request.id)
        request.status = "refunded"
    audit.record(db, actor, f"return.{action}", "return", request.id)
    return request


def serialize(db: Session, r: ReturnRequest) -> dict:
    items = []
    for entry in r.items:
        item = db.get(OrderItem, entry.order_item_id)
        items.append({"order_item_id": item.id, "name": item.product_name, "quantity": entry.quantity})
    return {"id": r.id, "order_id": r.order_id, "customer_id": r.user_id, "status": r.status, "reason": r.reason,
            "inspection_notes": r.inspection_notes, "items": items, "refund_amount": str(refund_amount(db, r)),
            "created_at": r.created_at.isoformat()}
