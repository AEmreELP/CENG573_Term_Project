"""Transactional email outbox: rows are committed with the business change and sent by the worker."""
import logging
from datetime import timedelta
from string import Template

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import now
from app.integrations import smtp
from app.models import Notification, NotificationPreference, Role, User

log = logging.getLogger("app.notifications")
MAX_ATTEMPTS = 5

TEMPLATES: dict[str, tuple[str, str]] = {
    "registration": ("Welcome to $app", "Hello $name,\n\nYour $app account has been created."),
    "email_verification": ("Verify your email", "Hello $name,\n\nVerify your address:\n$link"),
    "password_reset": ("Reset your password", "Hello $name,\n\nReset your password (valid for 1 hour):\n$link"),
    "password_changed": ("Your password was changed", "Hello $name,\n\nYour password has just been changed."),
    "login_alert": ("New sign-in", "Hello $name,\n\nA new sign-in from $ip was recorded."),
    "order_confirmation": ("Order $reference confirmed", "Hello $name,\n\nOrder $reference is confirmed. Total: $total $currency."),
    "payment_confirmation": ("Payment received for $reference", "Hello $name,\n\nWe received $total $currency."),
    "payment_failed": ("Payment failed for $reference", "Hello $name,\n\nThe payment for order $reference did not succeed."),
    "shipping_update": ("Order $reference: $status", "Hello $name,\n\nOrder $reference is now $status.\nTracking: $tracking"),
    "order_canceled": ("Order $reference canceled", "Hello $name,\n\nOrder $reference was canceled."),
    "return_approved": ("Return approved for $reference", "Hello $name,\n\nYour return for order $reference was approved."),
    "return_rejected": ("Return rejected for $reference", "Hello $name,\n\nYour return for order $reference was rejected."),
    "refund_confirmation": ("Refund for $reference", "Hello $name,\n\n$total $currency was refunded."),
    "ticket_reply": ("Reply on ticket #$ticket", "Hello $name,\n\nThere is a new reply on \"$subject\"."),
    "low_stock": ("Low stock: $sku", "$product ($sku) has $available units available."),
    "account_changed": ("Your account was updated", "Hello $name,\n\nAn administrator updated your account: $change."),
}
PREFERENCE_FOR = {"login_alert": "login_alerts", "order_confirmation": "order_updates",
                  "shipping_update": "order_updates", "ticket_reply": "support_updates"}
SENSITIVE = {"email_verification", "password_reset"}


def queue(db: Session, user: User | None, kind: str, recipient: str | None = None, **variables) -> None:
    if user is not None and kind in PREFERENCE_FOR:
        pref = db.scalar(select(NotificationPreference).where(NotificationPreference.user_id == user.id))
        default = PREFERENCE_FOR[kind] != "login_alerts"
        if not (getattr(pref, PREFERENCE_FOR[kind]) if pref else default):
            return
    subject_t, body_t = TEMPLATES[kind]
    values = {"app": settings.APP_NAME, "name": user.first_name if user else "", **variables}
    db.add(Notification(user_id=user.id if user else None, recipient=recipient or user.email, kind=kind,
                        subject=Template(subject_t).safe_substitute(values)[:200],
                        body=Template(body_t).safe_substitute(values), sensitive=kind in SENSITIVE))


def alert_staff(db: Session, kind: str, **variables) -> None:
    staff = db.scalars(select(User).join(User.roles).where(Role.name.in_(["admin", "super_admin"]),
                                                          User.is_active).distinct()).all()
    for user in staff:
        queue(db, user, kind, **variables)


def deliver_pending(db: Session, batch: int = 50) -> int:
    rows = db.scalars(
        select(Notification)
        .where(Notification.status == "pending",
               or_(Notification.next_attempt_at.is_(None), Notification.next_attempt_at <= now()))
        .order_by(Notification.id).limit(batch).with_for_update(skip_locked=True)).all()
    sent = 0
    for note in rows:
        note.attempts += 1
        try:
            smtp.send(db, note.recipient, note.subject, note.body)
        except Exception as exc:  # delivery errors never break the worker
            note.last_error = f"{type(exc).__name__}: {exc}"[:255]
            if note.attempts >= MAX_ATTEMPTS:
                note.status = "failed"
            else:
                note.next_attempt_at = now() + timedelta(seconds=30 * 2 ** (note.attempts - 1))
            log.warning("email %s failed (attempt %s)", note.id, note.attempts)
        else:
            note.status, note.sent_at, note.last_error = "sent", now(), None
            sent += 1
    db.commit()
    return sent
