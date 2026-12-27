from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from jinja2 import BaseLoader, Environment
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.integrations.smtp_service import smtp_integration
from app.models.admin import Notification
from app.models.customer import NotificationPreference
from app.models.iam import User

jinja_env = Environment(loader=BaseLoader(), autoescape=True)

HTML_WRAPPER = """
<!DOCTYPE html>
<html lang="en">
<head><meta charset="utf-8"><title>{{ subject }}</title></head>
<body style="font-family: Inter, -apple-system, sans-serif; background:#f8fafc; padding:24px; color:#0f172a;">
  <div style="max-width:600px; margin:0 auto; background:#ffffff; border:1px solid #e2e8f0; border-radius:12px; padding:28px;">
    <div style="font-size:20px; font-weight:700; color:#4f46e5; margin-bottom:16px;">{{ app_name }}</div>
    <h2 style="font-size:18px; margin:0 0 12px;">{{ heading }}</h2>
    <div style="font-size:14px; line-height:1.6; color:#334155;">{{ content_html | safe }}</div>
    <hr style="border:none; border-top:1px solid #e2e8f0; margin:24px 0;">
    <p style="font-size:12px; color:#64748b; margin:0;">
      Transactional notification from {{ app_name }} ({{ frontend_url }}).
    </p>
  </div>
</body>
</html>
"""

TEMPLATES: dict[str, dict[str, str]] = {
    "account_registration": {
        "subject": "Welcome to {{ app_name }}, {{ first_name }}!",
        "heading": "Your NexaCommerce Account is Ready",
        "text": "Hi {{ first_name }},\n\nWelcome to {{ app_name }}! Please verify your email using token: {{ verification_token }} or visit {{ verify_url }}.\n",
        "html": "<p>Hi {{ first_name }},</p><p>Welcome to <strong>{{ app_name }}</strong>! Please verify your email address:</p><p><a href='{{ verify_url }}' style='color:#4f46e5;font-weight:600;'>Verify Email Address</a></p><p>Verification code: <code>{{ verification_token }}</code></p>",
    },
    "email_verification": {
        "subject": "Email Verified — {{ app_name }}",
        "heading": "Email Address Confirmed",
        "text": "Hi {{ first_name }}, your email address has been verified.",
        "html": "<p>Hi {{ first_name }}, your email address has been successfully verified.</p>",
    },
    "password_reset": {
        "subject": "Password Reset Request — {{ app_name }}",
        "heading": "Reset Your Password",
        "text": "Hi {{ first_name }},\nUse reset token {{ reset_token }} at {{ reset_url }} within 60 minutes.",
        "html": "<p>Hi {{ first_name }},</p><p>We received a request to reset your password. Visit <a href='{{ reset_url }}'>Reset Password</a> or enter token: <code>{{ reset_token }}</code>.</p>",
    },
    "password_changed": {
        "subject": "Security Alert: Password Updated — {{ app_name }}",
        "heading": "Your Password Was Changed",
        "text": "Hi {{ first_name }}, your account password was just updated.",
        "html": "<p>Hi {{ first_name }}, your account password was updated. If this wasn't you, contact support immediately.</p>",
    },
    "login_alert": {
        "subject": "New Sign-In Detected — {{ app_name }}",
        "heading": "Successful Account Sign-In",
        "text": "Hi {{ first_name }}, a sign-in occurred from IP {{ ip_address }}.",
        "html": "<p>Hi {{ first_name }}, a new sign-in occurred from IP <code>{{ ip_address }}</code>.</p>",
    },
    "order_confirmation": {
        "subject": "Order Confirmed ({{ order_reference }}) — {{ app_name }}",
        "heading": "Thank You for Your Order!",
        "text": "Your order {{ order_reference }} totaling {{ total_amount }} {{ currency }} has been created.",
        "html": "<p>Your order <strong>{{ order_reference }}</strong> totaling <strong>{{ total_amount }} {{ currency }}</strong> has been placed and stock has been reserved.</p>",
    },
    "payment_confirmation": {
        "subject": "Payment Received ({{ order_reference }}) — {{ app_name }}",
        "heading": "Payment Succeeded",
        "text": "Payment {{ payment_reference }} of {{ amount }} {{ currency }} for order {{ order_reference }} succeeded.",
        "html": "<p>Payment <code>{{ payment_reference }}</code> of <strong>{{ amount }} {{ currency }}</strong> for order <strong>{{ order_reference }}</strong> is confirmed. Your invoice is now available in your dashboard.</p>",
    },
    "payment_failure": {
        "subject": "Payment Failed ({{ order_reference }}) — {{ app_name }}",
        "heading": "Payment Could Not Be Processed",
        "text": "Payment for order {{ order_reference }} failed: {{ reason }}.",
        "html": "<p>Payment for order <strong>{{ order_reference }}</strong> could not be completed: {{ reason }}.</p>",
    },
    "shipping_update": {
        "subject": "Shipping Update for Order {{ order_reference }}",
        "heading": "Order Status: {{ status }}",
        "text": "Order {{ order_reference }} is now '{{ status }}'. Tracking: {{ tracking_number }}.",
        "html": "<p>Your order <strong>{{ order_reference }}</strong> is now <strong>{{ status }}</strong>. Tracking number: <code>{{ tracking_number }}</code>.</p>",
    },
    "order_cancellation": {
        "subject": "Order Canceled ({{ order_reference }}) — {{ app_name }}",
        "heading": "Order Canceled",
        "text": "Order {{ order_reference }} has been canceled. Reason: {{ reason }}.",
        "html": "<p>Order <strong>{{ order_reference }}</strong> has been canceled. Reason: {{ reason }}.</p>",
    },
    "return_update": {
        "subject": "Return Request {{ return_reference }} Updated",
        "heading": "Return Request Status: {{ status }}",
        "text": "Your return request {{ return_reference }} is now '{{ status }}'.",
        "html": "<p>Your return request <strong>{{ return_reference }}</strong> is now <strong>{{ status }}</strong>.</p>",
    },
    "refund_confirmation": {
        "subject": "Refund Processed ({{ refund_reference }}) — {{ app_name }}",
        "heading": "Refund Issued",
        "text": "A refund of {{ amount }} {{ currency }} (ref {{ refund_reference }}) was issued for order {{ order_reference }}.",
        "html": "<p>A refund of <strong>{{ amount }} {{ currency }}</strong> (<code>{{ refund_reference }}</code>) has been issued for order <strong>{{ order_reference }}</strong>.</p>",
    },
    "support_reply": {
        "subject": "Update on Support Ticket {{ ticket_number }}",
        "heading": "New Reply on Ticket {{ ticket_number }}",
        "text": "A new update was posted on your ticket '{{ ticket_subject }}'.",
        "html": "<p>A new reply was posted on support ticket <strong>{{ ticket_number }}</strong> ({{ ticket_subject }}).</p>",
    },
    "low_stock_alert": {
        "subject": "Low Stock Alert: {{ product_name }} ({{ sku }})",
        "heading": "Inventory Below Threshold",
        "text": "SKU {{ sku }} ({{ product_name }}) has {{ available_stock }} units remaining.",
        "html": "<p>Product <strong>{{ product_name }}</strong> (<code>{{ sku }}</code>) is down to <strong>{{ available_stock }}</strong> available units.</p>",
    },
    "admin_account_change": {
        "subject": "Account Update Notice — {{ app_name }}",
        "heading": "Administrative Account Update",
        "text": "Your account settings or roles were updated: {{ change_summary }}.",
        "html": "<p>An administrator updated your account: <strong>{{ change_summary }}</strong>.</p>",
    },
}

PREFERENCE_FIELD_MAP: dict[str, str] = dict(
    [
        ("order_confirmation", "email_order_updates"),
        ("order_cancellation", "email_order_updates"),
        ("payment_confirmation", "email_payment_updates"),
        ("payment_failure", "email_payment_updates"),
        ("refund_confirmation", "email_payment_updates"),
        ("shipping_update", "email_shipping_updates"),
        ("return_update", "email_order_updates"),
        ("support_reply", "email_support_updates"),
        ("password_changed", "email_security_alerts"),
        ("login_alert", "login_alert_enabled"),
    ]
)


def create_and_dispatch_notification(
    db: Session,
    *,
    notification_type: str,
    user: User | None = None,
    recipient_email: str | None = None,
    context: dict[str, Any] | None = None,
    deliver_immediately: bool = True,
) -> Notification:
    tpl = TEMPLATES.get(
        notification_type,
        {
            "subject": "{{ app_name }} Notification",
            "heading": "Account Notification",
            "text": "{{ message }}",
            "html": "<p>{{ message }}</p>",
        },
    )
    render_ctx: dict[str, Any] = {
        "app_name": settings.APP_NAME,
        "frontend_url": settings.FRONTEND_URL,
        "first_name": user.first_name if user else "Customer",
        **(context or {}),
    }

    subject = jinja_env.from_string(tpl["subject"]).render(**render_ctx)
    heading = jinja_env.from_string(tpl["heading"]).render(**render_ctx)
    body_text = jinja_env.from_string(tpl["text"]).render(**render_ctx)
    inner_html = jinja_env.from_string(tpl["html"]).render(**render_ctx)
    body_html = jinja_env.from_string(HTML_WRAPPER).render(
        subject=subject,
        heading=heading,
        content_html=inner_html,
        app_name=settings.APP_NAME,
        frontend_url=settings.FRONTEND_URL,
    )

    email_target = recipient_email or (user.email if user else None)
    should_send_email = bool(email_target)

    if user is not None and notification_type in PREFERENCE_FIELD_MAP:
        pref = db.scalar(select(NotificationPreference).where(NotificationPreference.user_id == user.id))
        if pref is not None:
            pref_attr = PREFERENCE_FIELD_MAP[notification_type]
            should_send_email = bool(getattr(pref, pref_attr, True))

    notif = Notification(
        user_id=user.id if user else None,
        recipient_email=email_target,
        notification_type=notification_type,
        channel="both" if should_send_email else "in_app",
        subject=subject,
        body_text=body_text,
        body_html=body_html,
        is_read=False,
        delivery_status="queued" if should_send_email else "skipped",
    )
    db.add(notif)
    db.flush()

    if should_send_email and deliver_immediately and email_target:
        dispatch_notification_email(db, notif)

    return notif


def dispatch_notification_email(db: Session, notif: Notification) -> Notification:
    if not notif.recipient_email or notif.delivery_status == "skipped":
        return notif

    ok, retries, err = smtp_integration.send_email(
        to_email=notif.recipient_email,
        subject=notif.subject,
        body_text=notif.body_text,
        body_html=notif.body_html,
    )
    notif.retry_count += retries
    if ok:
        notif.delivery_status = "sent"
        notif.sent_at = datetime.now(timezone.utc)
        notif.error_message = None
    else:
        notif.delivery_status = "failed"
        notif.error_message = (err or "SMTP error")[:250]
    db.flush()
    return notif
