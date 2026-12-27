"""Order lifecycle and state machine."""
import secrets
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import Conflict, Invalid, NotFound
from app.core.security import now
from app.integrations.shipping import get_provider
from app.models import (Address, Cart, Coupon, CouponUsage, Invoice, Order, OrderItem, OrderStatusHistory, Payment,
                        Product, Shipment, User)
from app.services import audit, cart as cart_service, inventory, notifications, pricing

TRANSITIONS: dict[str, set[str]] = {
    "pending_payment": {"paid", "canceled"},
    "paid": {"processing", "canceled", "partially_refunded", "refunded"},
    "processing": {"shipped", "canceled", "partially_refunded", "refunded"},
    "shipped": {"delivered"},
    "delivered": {"return_requested", "partially_refunded", "refunded"},
    "return_requested": {"returned", "delivered", "partially_refunded"},
    "returned": {"partially_refunded", "refunded"},
    "partially_refunded": {"processing", "shipped", "delivered", "return_requested", "refunded", "canceled"},
    "canceled": {"refunded"},
    "refunded": set(),
}
ADMIN_TARGETS = {"processing", "shipped", "delivered", "canceled"}


def set_status(db: Session, order: Order, status: str, actor: User | None, note: str = "") -> None:
    if status == order.status:
        return
    if status not in TRANSITIONS.get(order.status, set()):
        raise Conflict(f"An order cannot move from {order.status} to {status}.", code="invalid_transition")
    order.history.append(OrderStatusHistory(from_status=order.status, to_status=status,
                                            actor_id=actor.id if actor else None, note=note[:255]))
    audit.record(db, actor, "order.status", "order", order.id, from_status=order.status, to_status=status)
    order.status = status


def lock(db: Session, order_id: int) -> Order:
    order = db.scalar(select(Order).where(Order.id == order_id).with_for_update()
                      .execution_options(populate_existing=True))
    if order is None:
        raise NotFound("Order was not found.")
    return order


def owned(db: Session, user: User, order_id: int) -> Order:
    """Other customers' orders are reported as missing, not forbidden."""
    order = db.get(Order, order_id)
    if order is None or (order.user_id != user.id and "orders:read" not in user.permission_codes):
        raise NotFound("Order was not found.")
    return order


def _snapshot(db: Session, user: User, address_id: int, kind: str) -> dict:
    address = db.get(Address, address_id)
    if not address or address.user_id != user.id or address.deleted_at or address.kind != kind:
        raise Invalid(f"Choose a valid {kind} address.", code="invalid_address")
    return {k: getattr(address, k) for k in
            ("full_name", "line1", "line2", "city", "state", "postal_code", "country", "phone")}


def create(db: Session, user: User, shipping_address_id: int, billing_address_id: int, shipping_method: str,
           idempotency_key: str, expected_total=None) -> Order:
    """Turns the cart into an order in one transaction: price, reserve stock, record coupon use."""
    # Locking the user row serializes this customer's submissions (duplicate clicks).
    db.execute(select(User.id).where(User.id == user.id).with_for_update())
    existing = db.scalar(select(Order).where(Order.user_id == user.id, Order.idempotency_key == idempotency_key))
    if existing:
        return existing
    if not user.email_verified_at:
        raise Invalid("Verify your email address before placing an order.", code="email_unverified")
    cart = db.scalar(select(Cart).where(Cart.user_id == user.id).with_for_update()
                     .execution_options(populate_existing=True))
    lines, warnings = cart_service.lines(db, cart)
    if not lines:
        raise Invalid("Your cart is empty.", code="empty_cart")
    if warnings:
        raise Conflict("Some items are no longer available.", code="product_unavailable", details=warnings)
    coupon = None
    if cart.coupon_id:
        coupon = db.scalar(select(Coupon).where(Coupon.id == cart.coupon_id).with_for_update())
    quote = pricing.quote(db, lines, coupon, user.id, shipping_method, strict_coupon=True)
    if expected_total is not None and expected_total != quote.total:
        raise Conflict("Prices changed. Please review your order summary.", code="total_changed",
                       details={"total": str(quote.total)})
    order = Order(
        reference=f"NX-{now():%y%m%d}-{secrets.token_hex(4).upper()}", user_id=user.id,
        idempotency_key=idempotency_key, subtotal=quote.subtotal, discount_amount=quote.discount,
        tax_amount=quote.tax, shipping_amount=quote.shipping, total=quote.total, currency=settings.PAYMENT_CURRENCY,
        shipping_method=shipping_method, shipping_address=_snapshot(db, user, shipping_address_id, "shipping"),
        billing_address=_snapshot(db, user, billing_address_id, "billing"),
        coupon_code=quote.coupon.code if quote.coupon else None,
        expires_at=now() + timedelta(minutes=settings.ORDER_PAYMENT_TIMEOUT_MINUTES), items=[], history=[],
        shipments=[])
    order.history.append(OrderStatusHistory(to_status="pending_payment", actor_id=user.id, note="Order created"))
    db.add(order)
    db.flush()
    stock = [(inventory.for_item(db, l.product.id, l.variant.id if l.variant else None), l) for l in lines]
    # Reserve in a stable order so two orders cannot deadlock on each other.
    for row, line in sorted(stock, key=lambda pair: pair[0].id):
        inventory.reserve(db, row.id, line.quantity, order.id)
    for row, line in stock:
        name = f"{line.product.name} - {line.variant.name}" if line.variant else line.product.name
        order.items.append(OrderItem(
            product_id=line.product.id, variant_id=line.variant.id if line.variant else None, inventory_id=row.id,
            product_name=name, sku=line.variant.sku if line.variant else line.product.sku,
            unit_price=line.unit_price, quantity=line.quantity, discount_amount=line.discount,
            tax_rate=line.tax_rate, tax_amount=line.tax, line_total=line.total, returned_quantity=0))
    if quote.coupon:
        db.add(CouponUsage(coupon_id=quote.coupon.id, user_id=user.id, order_id=order.id,
                           discount_amount=quote.discount))
    cart.items.clear()
    cart.coupon_id = None
    audit.record(db, user, "order.create", "order", order.id, total=str(order.total))
    db.flush()
    return order


def release_order(db: Session, order: Order) -> None:
    """Returns reserved stock and coupon usage of an unpaid order. Safe to call twice."""
    if order.stock_state != "reserved":
        return
    for item in sorted(order.items, key=lambda i: i.inventory_id or 0):
        if item.inventory_id:
            inventory.release(db, item.inventory_id, item.quantity, order.id)
    order.stock_state = "released"
    usage = db.scalar(select(CouponUsage).where(CouponUsage.order_id == order.id))
    if usage:
        usage.released = True


def cancel_unpaid(db: Session, order: Order, actor: User | None, note: str) -> None:
    release_order(db, order)
    set_status(db, order, "canceled", actor, note)
    for payment in db.scalars(select(Payment).where(Payment.order_id == order.id,
                                                    Payment.status.in_(["pending", "processing"]))):
        payment.status = "canceled"


def mark_paid(db: Session, order: Order, payment: Payment) -> None:
    for item in sorted(order.items, key=lambda i: i.inventory_id or 0):
        if item.inventory_id:
            inventory.commit_sale(db, item.inventory_id, item.quantity, order.id)
        product = db.get(Product, item.product_id)
        product.sales_count = Product.sales_count + item.quantity
    order.stock_state = "sold"
    order.paid_at, order.expires_at = now(), None
    order.payment_reference = payment.intent_ref or payment.session_ref
    set_status(db, order, "paid", None, "Payment confirmed")
    if not db.scalar(select(Invoice).where(Invoice.order_id == order.id)):
        db.add(Invoice(order_id=order.id, number=f"INV-{now():%Y}-{order.id:06d}", total=order.total))
    user = db.get(User, order.user_id)
    values = {"reference": order.reference, "total": order.total, "currency": order.currency}
    notifications.queue(db, user, "order_confirmation", **values)
    notifications.queue(db, user, "payment_confirmation", **values)


def restock(db: Session, order: Order, actor: User | None) -> None:
    """Restores sold stock of an order canceled before shipment."""
    if order.stock_state != "sold":
        return
    for item in order.items:
        if item.inventory_id:
            inventory.restore(db, item.inventory_id, item.quantity, order.id, actor.id if actor else None,
                              "Order canceled")
    order.stock_state = "restored"


def fulfil(db: Session, order: Order, status: str, actor: User, note: str = "") -> None:
    """Administrative fulfilment steps (cancellation is handled by refunds.cancel_order)."""
    if status not in ADMIN_TARGETS - {"canceled"}:
        raise Invalid("Unsupported status change.")
    # A refund status must not rewind fulfilment, so shipments are checked as well as the order status.
    shipped, delivered = bool(order.shipments), order.delivered_at is not None
    if delivered or (status in ("processing", "shipped") and shipped) or (status == "delivered" and not shipped):
        raise Conflict(f"This order cannot be marked {status}.", code="invalid_transition")
    set_status(db, order, status, actor, note)
    tracking = ""
    if status == "shipped":
        label = get_provider().create_label(order.reference)
        order.shipments.append(Shipment(carrier=label.carrier, tracking_number=label.tracking_number,
                                        status="in_transit", shipped_at=now()))
        tracking = label.tracking_number
    if status == "delivered":
        order.delivered_at = now()
        for shipment in order.shipments:
            shipment.status, shipment.delivered_at = "delivered", now()
            tracking = shipment.tracking_number
    if status in ("shipped", "delivered"):
        notifications.queue(db, db.get(User, order.user_id), "shipping_update", reference=order.reference,
                            status=status, tracking=tracking)


def serialize(order: Order, detail: bool = True) -> dict:
    data = {"id": order.id, "reference": order.reference, "customer_id": order.user_id, "status": order.status,
            "total": str(order.total), "currency": order.currency, "created_at": order.created_at.isoformat(),
            "updated_at": order.updated_at.isoformat(), "item_count": sum(i.quantity for i in order.items)}
    if not detail:
        return data
    data.update(
        subtotal=str(order.subtotal), discount_amount=str(order.discount_amount), tax_amount=str(order.tax_amount),
        shipping_amount=str(order.shipping_amount), shipping_method=order.shipping_method,
        shipping_address=order.shipping_address, billing_address=order.billing_address,
        coupon_code=order.coupon_code, payment_reference=order.payment_reference,
        expires_at=order.expires_at.isoformat() if order.expires_at else None,
        items=[{"id": i.id, "product_id": i.product_id, "name": i.product_name, "sku": i.sku,
                "unit_price": str(i.unit_price), "quantity": i.quantity, "discount": str(i.discount_amount),
                "tax": str(i.tax_amount), "line_total": str(i.line_total),
                "returned_quantity": i.returned_quantity} for i in order.items],
        history=[{"from": h.from_status, "to": h.to_status, "note": h.note, "at": h.created_at.isoformat()
                  if h.created_at else None} for h in order.history],
        shipments=[get_provider().track(s.tracking_number, s.status) for s in order.shipments])
    return data
