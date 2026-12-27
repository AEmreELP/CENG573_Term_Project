from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.logging import get_logger
from app.models.admin import Notification
from app.models.iam import RefreshToken, UserSession
from app.models.orders import Order, OrderStatusHistory
from app.models.shopping import Cart
from app.services.inventory_service import release_reserved_stock
from app.services.notification_service import dispatch_notification_email

logger = get_logger("nexacommerce.tasks")


def cleanup_expired_carts(db: Session) -> int:
    now = datetime.now(timezone.utc)
    expired_carts = db.scalars(
        select(Cart).where(Cart.status == "active", Cart.expires_at.is_not(None), Cart.expires_at < now)
    ).all()
    for cart in expired_carts:
        cart.status = "expired"
    if expired_carts:
        db.commit()
    return len(expired_carts)


def cleanup_expired_sessions(db: Session) -> int:
    now = datetime.now(timezone.utc)
    expired_sessions = db.scalars(
        select(UserSession).where(UserSession.is_active.is_(True), UserSession.expires_at < now)
    ).all()
    for sess in expired_sessions:
        sess.is_active = False
        sess.revoked_at = now
        sess.revoked_reason = "session_expired_cleanup"

    expired_tokens = db.scalars(
        select(RefreshToken).where(RefreshToken.is_revoked.is_(False), RefreshToken.expires_at < now)
    ).all()
    for rt in expired_tokens:
        rt.is_revoked = True
        rt.revoked_at = now

    if expired_sessions or expired_tokens:
        db.commit()
    return len(expired_sessions)


def release_expired_order_reservations(db: Session) -> int:
    now = datetime.now(timezone.utc)
    expired_orders = db.scalars(
        select(Order)
        .options(selectinload(Order.items))
        .where(
            Order.status == "pending_payment",
            Order.reservation_expires_at.is_not(None),
            Order.reservation_expires_at < now,
        )
    ).all()

    for order in expired_orders:
        for item in order.items:
            release_reserved_stock(
                db,
                product_id=item.product_id,
                variant_id=item.variant_id,
                quantity=item.quantity,
                order_reference=order.order_reference,
                reason="Reservation TTL expired before payment",
            )
        order.status = "canceled"
        order.canceled_at = now
        order.cancellation_reason = "Payment window expired"
        db.add(
            OrderStatusHistory(
                order_id=order.id,
                from_status="pending_payment",
                to_status="canceled",
                note="Automatically canceled after stock reservation TTL expired.",
            )
        )

    if expired_orders:
        db.commit()
    return len(expired_orders)


def process_pending_notifications(db: Session, max_batch: int = 25) -> int:
    pending = db.scalars(
        select(Notification)
        .where(
            Notification.delivery_status.in_(("queued", "failed")),
            Notification.retry_count < 3,
            Notification.recipient_email.is_not(None),
        )
        .order_by(Notification.created_at.asc())
        .limit(max_batch)
    ).all()
    processed = 0
    for notif in pending:
        dispatch_notification_email(db, notif)
        processed += 1
    if processed:
        db.commit()
    return processed


def run_all_maintenance_tasks(db: Session) -> dict[str, int]:
    return {
        "expired_carts": cleanup_expired_carts(db),
        "expired_sessions": cleanup_expired_sessions(db),
        "released_reservations": release_expired_order_reservations(db),
        "processed_notifications": process_pending_notifications(db),
    }
