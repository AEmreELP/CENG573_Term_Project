from email.message import EmailMessage
import logging
import smtplib
from typing import Any, Optional
from sqlalchemy.orm import Session
from app.core.config import get_settings
from app.models.admin import Notification
from app.models.customer import NotificationPreference

logger = logging.getLogger("nexacommerce.email")

EMAIL_TEMPLATES: dict[str, tuple[str, str]] = {
    "registration": (
        "Welcome to {app_name}, {first_name}!",
        "Hi {first_name},\n\nYour NexaCommerce account has been created. Please verify your email using token: {token}\n",
    ),
    "email_verification": (
        "Verify your {app_name} email address",
        "Hi {first_name},\n\nUse verification token: {token} to verify your email address.\n",
    ),
    "password_reset": (
        "{app_name} Password Reset Request",
        "Hi {first_name},\n\nA password reset was requested. Reset token: {token}\nThis token expires in 30 minutes.\n",
    ),
    "password_changed": (
        "Your {app_name} password was changed",
        "Hi {first_name},\n\nYour account password was successfully changed.\n",
    ),
    "login_alert": (
        "New sign-in to your {app_name} account",
        "Hi {first_name},\n\nA new login was recorded for your account from IP {ip_address}.\n",
    ),
    "order_confirmation": (
        "Order Confirmation — {order_reference}",
        "Hi {first_name},\n\nThank you for your order {order_reference}! Total: {total_amount} {currency}.\n",
    ),
    "payment_confirmation": (
        "Payment Confirmed — {order_reference}",
        "Hi {first_name},\n\nYour sandbox payment of {total_amount} {currency} for order {order_reference} succeeded.\n",
    ),
    "payment_failure": (
        "Payment Failed — {order_reference}",
        "Hi {first_name},\n\nPayment for order {order_reference} could not be completed: {reason}.\n",
    ),
    "shipping_update": (
        "Shipping Update — {order_reference}",
        "Hi {first_name},\n\nOrder {order_reference} status is now '{status}'. Tracking: {tracking_number}.\n",
    ),
    "order_cancellation": (
        "Order Canceled — {order_reference}",
        "Hi {first_name},\n\nYour order {order_reference} has been canceled.\n",
    ),
    "return_update": (
        "Return Request Update — {order_reference}",
        "Hi {first_name},\n\nYour return request #{return_id} for order {order_reference} is now '{status}'.\n",
    ),
    "refund_confirmation": (
        "Refund Processed — {order_reference}",
        "Hi {first_name},\n\nA refund of {refund_amount} {currency} has been processed for order {order_reference}.\n",
    ),
    "support_reply": (
        "Support Ticket Reply — {ticket_number}",
        "Hi {first_name},\n\nA new response was posted on ticket {ticket_number}: {message_preview}\n",
    ),
    "low_stock_alert": (
        "Low Stock Alert — SKU {sku}",
        "Inventory alert: {product_name} ({sku}) has {available_stock} units remaining.\n",
    ),
    "account_status_change": (
        "Account Status Update — {app_name}",
        "Hi {first_name},\n\nYour account status was updated: {detail}.\n",
    ),
}


def _should_deliver(db: Session, user_id: Optional[int], notification_type: str) -> bool:
    if user_id is None:
        return True
    pref = (
        db.query(NotificationPreference)
        .filter(NotificationPreference.user_id == user_id)
        .first()
    )
    if pref is None:
        return True
    if notification_type == "login_alert":
        return pref.login_notification_enabled
    if notification_type in ("order_confirmation", "order_cancellation"):
        return pref.email_order_updates
    if notification_type in ("payment_confirmation", "payment_failure", "refund_confirmation"):
        return pref.email_payment_alerts
    if notification_type in ("shipping_update", "return_update"):
        return pref.email_shipping_updates
    if notification_type == "support_reply":
        return pref.email_support_replies
    return True


def _attempt_smtp_send(recipient_email: str, subject: str, body: str) -> tuple[bool, Optional[str]]:
    settings = get_settings()
    msg = EmailMessage()
    msg["From"] = settings.EMAIL_FROM
    msg["To"] = recipient_email
    msg["Subject"] = subject
    msg.set_content(body)

    try:
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=1.5) as smtp:
            if settings.SMTP_USERNAME and settings.SMTP_PASSWORD:
                smtp.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
            smtp.send_message(msg)
        return True, None
    except Exception as exc:
        logger.debug("SMTP/Mailpit unreachable (%s:%s): %s", settings.SMTP_HOST, settings.SMTP_PORT, exc)
        return False, str(exc)[:240]


def send_templated_notification(
    db: Session,
    *,
    user_id: Optional[int],
    recipient_email: str,
    notification_type: str,
    context: Optional[dict[str, Any]] = None,
) -> Optional[Notification]:
    if not _should_deliver(db, user_id, notification_type):
        return None

    settings = get_settings()
    vars_map = {"app_name": settings.APP_NAME, "first_name": "Customer", **(context or {})}
    subj_tpl, body_tpl = EMAIL_TEMPLATES.get(
        notification_type,
        ("{app_name} Notification", "{detail}"),
    )
    subject = subj_tpl.format_map(_SafeFormatDict(vars_map))
    body = body_tpl.format_map(_SafeFormatDict(vars_map))

    sent, err = _attempt_smtp_send(recipient_email, subject, body)
    delivery_status = "sent" if sent else "logged_local"

    record = Notification(
        user_id=user_id,
        recipient_email=recipient_email,
        notification_type=notification_type,
        subject=subject,
        body=body,
        delivery_status=delivery_status,
        retry_count=0 if sent else 1,
        error_message=err if not sent else None,
    )
    db.add(record)
    db.flush()
    return record


class _SafeFormatDict(dict):
    def __missing__(self, key: str) -> str:
        return f"<{key}>"
