import logging
from sqlalchemy.orm import Session
from app.core.security import utc_now
from app.integrations.email_service import _attempt_smtp_send
from app.models.admin import Notification
from app.models.catalog import Inventory, InventoryMovement
from app.models.commerce import Cart, Order, OrderStatusHistory
from app.models.iam import RefreshToken, UserSession

logger = logging.getLogger("nexacommerce.tasks")


def cleanup_expired_sessions(db: Session) -> int:
    now = utc_now()
    expired_sessions = (
        db.query(UserSession)
        .filter(UserSession.is_active.is_(True), UserSession.expires_at < now)
        .all()
    )
    count = 0
    for sess in expired_sessions:
        sess.is_active = False
        sess.revoked_at = now
        count += 1
    db.query(RefreshToken).filter(
        RefreshToken.revoked_at.is_(None), RefreshToken.expires_at < now
    ).update({"revoked_at": now}, synchronize_session=False)
    db.commit()
    return count


def cleanup_expired_carts(db: Session) -> int:
    now = utc_now()
    expired_carts = (
        db.query(Cart)
        .filter(Cart.status == "active", Cart.expires_at.is_not(None), Cart.expires_at < now)
        .all()
    )
    count = 0
    for cart in expired_carts:
        cart.status = "expired"
        count += 1
    db.commit()
    return count


def release_expired_order_reservations(db: Session) -> int:
    now = utc_now()
    expired_orders = (
        db.query(Order)
        .filter(
            Order.status == "pending_payment",
            Order.stock_reserved.is_(True),
            Order.expires_at.is_not(None),
            Order.expires_at < now,
        )
        .all()
    )
    released = 0
    for order in expired_orders:
        for item in order.items:
            inv = (
                db.query(Inventory)
                .filter(
                    Inventory.product_id == item.product_id,
                    Inventory.variant_id == item.variant_id,
                )
                .first()
            )
            if inv is None:
                inv = (
                    db.query(Inventory)
                    .filter(Inventory.product_id == item.product_id, Inventory.variant_id.is_(None))
                    .first()
                )
            if inv is not None:
                release_qty = min(inv.reserved_stock, item.quantity)
                inv.reserved_stock -= release_qty
                inv.available_stock += release_qty
                db.add(
                    InventoryMovement(
                        inventory_id=inv.id,
                        product_id=item.product_id,
                        variant_id=item.variant_id,
                        movement_type="reservation_expired",
                        quantity_change=release_qty,
                        reason=f"Order {order.order_reference} payment window expired",
                        reference_type="order",
                        reference_id=order.order_reference,
                    )
                )
        prev = order.status
        order.status = "canceled"
        order.stock_reserved = False
        db.add(
            OrderStatusHistory(
                order_id=order.id,
                from_status=prev,
                to_status="canceled",
                note="Order expired before payment completion; stock reservation released.",
            )
        )
        released += 1
    db.commit()
    return released


def retry_pending_notifications(db: Session) -> int:
    pending = (
        db.query(Notification)
        .filter(Notification.delivery_status != "sent", Notification.retry_count < 3)
        .limit(25)
        .all()
    )
    delivered = 0
    for notif in pending:
        ok, err = _attempt_smtp_send(notif.recipient_email, notif.subject, notif.body)
        if ok:
            notif.delivery_status = "sent"
            notif.error_message = None
            delivered += 1
        else:
            notif.retry_count += 1
            notif.error_message = err
    db.commit()
    return delivered
