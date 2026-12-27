"""Payment gateways: Stripe test mode, plus a mock adapter for environments without credentials.

Both translate provider events into one normalized shape consumed by the payment service:
{id, type, session_ref, intent_ref, amount, refund_ref, refund_status, reason}
type is one of: succeeded | processing | failed | canceled | refund | ignored
"""
import logging
import secrets
from dataclasses import dataclass
from decimal import Decimal

import stripe

from app.core.config import settings
from app.core.errors import ExternalServiceError, Invalid

log = logging.getLogger("app.integrations.payments")


def to_minor(amount: Decimal) -> int:
    return int((amount * 100).to_integral_value())


def from_minor(value: int | None) -> Decimal | None:
    return None if value is None else (Decimal(value) / 100).quantize(Decimal("0.01"))


@dataclass
class Session:
    session_ref: str
    intent_ref: str | None
    url: str


class MockGateway:
    name = "mock"

    def create_session(self, payment_id: int, reference: str, amount: Decimal, currency: str, email: str) -> Session:
        ref = f"mock_cs_{secrets.token_hex(12)}"
        return Session(ref, f"mock_pi_{secrets.token_hex(12)}", f"{settings.FRONTEND_URL}/mock-pay/{payment_id}")

    def cancel_session(self, session_ref: str) -> None:
        return None

    def refund(self, intent_ref: str, amount: Decimal, idempotency_key: str) -> tuple[str, str]:
        return f"mock_re_{idempotency_key}", "succeeded"

    def status(self, session_ref: str) -> str | None:
        return None


class StripeGateway:
    name = "stripe"

    def __init__(self) -> None:
        self.client = stripe.StripeClient(settings.STRIPE_SECRET_KEY, max_network_retries=2,
                                          http_client=stripe.RequestsClient(timeout=10))

    def _guard(self, fn):
        try:
            return fn()
        except stripe.StripeError as exc:
            log.warning("stripe error: %s", type(exc).__name__)
            raise ExternalServiceError("The payment provider could not process the request.")

    def create_session(self, payment_id: int, reference: str, amount: Decimal, currency: str, email: str) -> Session:
        session = self._guard(lambda: self.client.v1.checkout.sessions.create(
            params={
                "mode": "payment",
                "customer_email": email,
                "client_reference_id": reference,
                "line_items": [{"quantity": 1, "price_data": {
                    "currency": currency.lower(), "unit_amount": to_minor(amount),
                    "product_data": {"name": f"Order {reference}"}}}],
                "success_url": f"{settings.PAYMENT_SUCCESS_URL}?payment_id={payment_id}",
                "cancel_url": f"{settings.PAYMENT_CANCEL_URL}?payment_id={payment_id}",
                "payment_intent_data": {"metadata": {"payment_id": str(payment_id)}},
                "metadata": {"payment_id": str(payment_id)},
            },
            options={"idempotency_key": f"checkout-{reference}-{payment_id}"}))
        return Session(session.id, session.payment_intent, session.url)

    def cancel_session(self, session_ref: str) -> None:
        self._guard(lambda: self.client.v1.checkout.sessions.expire(session_ref))

    def refund(self, intent_ref: str, amount: Decimal, idempotency_key: str) -> tuple[str, str]:
        refund = self._guard(lambda: self.client.v1.refunds.create(
            params={"payment_intent": intent_ref, "amount": to_minor(amount)},
            options={"idempotency_key": f"refund-{idempotency_key}"}))
        status = {"succeeded": "succeeded", "failed": "failed", "canceled": "failed"}.get(refund.status, "pending")
        return refund.id, status

    def status(self, session_ref: str) -> str | None:
        session = self._guard(lambda: self.client.v1.checkout.sessions.retrieve(session_ref))
        if session.payment_status == "paid":
            return "succeeded"
        return "canceled" if session.status == "expired" else None

    def parse_webhook(self, payload: bytes, signature: str) -> dict:
        try:
            stripe.Webhook.construct_event(payload, signature, settings.STRIPE_WEBHOOK_SECRET)
        except (ValueError, stripe.SignatureVerificationError):
            raise Invalid("Invalid webhook signature.", code="invalid_signature")
        import json

        return normalize_stripe(json.loads(payload))


def normalize_stripe(event: dict) -> dict:
    kind, obj = event["type"], event["data"]["object"]
    out = {"id": event["id"], "raw_type": kind, "type": "ignored", "session_ref": None, "intent_ref": None,
           "payment_id": (obj.get("metadata") or {}).get("payment_id"), "amount": None, "refund_ref": None,
           "refund_status": None, "reason": None}
    if kind.startswith("checkout.session."):
        out.update(session_ref=obj["id"], intent_ref=obj.get("payment_intent"),
                   amount=from_minor(obj.get("amount_total")))
        if kind in ("checkout.session.completed", "checkout.session.async_payment_succeeded"):
            out["type"] = "succeeded" if obj.get("payment_status") == "paid" else "processing"
        elif kind == "checkout.session.expired":
            out["type"] = "canceled"
        elif kind == "checkout.session.async_payment_failed":
            out["type"] = "failed"
    elif kind == "payment_intent.payment_failed":
        out.update(type="failed", intent_ref=obj["id"],
                   reason=(obj.get("last_payment_error") or {}).get("code"))
    elif kind in ("refund.created", "refund.updated", "refund.failed"):
        out.update(type="refund", intent_ref=obj.get("payment_intent"), refund_ref=obj["id"],
                   amount=from_minor(obj.get("amount")),
                   refund_status={"succeeded": "succeeded", "failed": "failed",
                                  "canceled": "failed"}.get(obj.get("status"), "pending"))
    return out


def get_gateway(name: str | None = None):
    """The provider recorded on a payment is used for its later operations."""
    chosen = name or ("stripe" if settings.stripe_enabled else "mock")
    if chosen == "stripe":
        if not settings.stripe_enabled:
            raise ExternalServiceError("Stripe is not configured.")
        return StripeGateway()
    if settings.APP_ENV == "production":
        raise ExternalServiceError("The mock payment adapter is disabled in production.")
    return MockGateway()
