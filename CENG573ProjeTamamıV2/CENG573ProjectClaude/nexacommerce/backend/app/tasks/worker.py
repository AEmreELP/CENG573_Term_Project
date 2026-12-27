"""Background worker: email outbox, queued exports and cleanup. Run: python -m app.tasks.worker

State lives in PostgreSQL; Redis only wakes the worker early, so a Redis outage delays work by a few seconds.
"""
import logging
import time

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.core import redis
from app.core.config import settings
from app.core.db import SessionLocal
from app.core.errors import ExternalServiceError
from app.core.logging import configure_logging
from app.core.security import now
from app.integrations.payments import get_gateway
from app.models import Cart, Notification, Order, Payment, UserSession
from app.services import notifications, orders, payments, reports

log = logging.getLogger("app.worker")


def close_sessions(db: Session, order_id: int) -> bool:
    """Expires open provider sessions so the customer cannot pay an expired order."""
    for payment in db.scalars(select(Payment).where(Payment.order_id == order_id,
                                                    Payment.status.in_(["pending", "failed"]))):
        if payment.session_ref:
            try:
                get_gateway(payment.provider).cancel_session(payment.session_ref)
            except ExternalServiceError:
                return False
    return True


def expire_orders(db: Session) -> int:
    """Releases stock reservations of orders that were not paid in time."""
    ids = db.scalars(select(Order.id).where(Order.status == "pending_payment", Order.expires_at <= now())).all()
    done = 0
    for order_id in ids:
        order = orders.lock(db, order_id)
        if order.status != "pending_payment" or order.expires_at > now():
            db.rollback()
            continue
        waiting = db.scalar(select(Payment).where(Payment.order_id == order.id, Payment.status == "processing"))
        if waiting:
            db.rollback()
            continue
        if not close_sessions(db, order.id):
            db.rollback()  # the provider did not confirm; try again on the next cycle
            continue
        orders.cancel_unpaid(db, order, None, "Payment window expired")
        done += 1
        db.commit()
    return done


def cleanup(db: Session) -> None:
    db.execute(delete(Cart).where(Cart.expires_at <= now()))
    db.execute(update(UserSession).where(UserSession.expires_at <= now(), UserSession.revoked_at.is_(None))
               .values(revoked_at=now()))
    # Remove one-time links from delivered messages.
    db.execute(update(Notification).where(Notification.sensitive, Notification.status != "pending")
               .values(body="[removed after delivery]"))
    db.commit()


def run_once(db: Session, with_cleanup: bool = True) -> None:
    for job in (notifications.deliver_pending, reports.process_pending_exports, expire_orders,
                *((cleanup,) if with_cleanup else ())):
        try:
            job(db)
        except Exception:
            db.rollback()
            log.exception("job %s failed", job.__name__)


def main() -> None:
    configure_logging(settings.LOG_LEVEL)
    log.info("worker started")
    last_cleanup = 0.0
    while True:
        due = time.monotonic() - last_cleanup > 60
        with SessionLocal() as db:
            run_once(db, with_cleanup=due)
        if due:
            last_cleanup = time.monotonic()
        redis.wait_for_work()


if __name__ == "__main__":
    main()
