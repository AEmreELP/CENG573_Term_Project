from __future__ import annotations

import hashlib
import hmac
import json
import uuid
from decimal import Decimal
from typing import Any

import stripe

from app.core.config import settings
from app.core.exceptions import AppException, ExternalIntegrationError
from app.core.logging import get_logger

logger = get_logger("nexacommerce.stripe")


class PaymentGatewayAdapter:
    """
    Dual-mode sandbox payment integration:
    - Uses official Stripe Python SDK in test mode when PAYMENT_PROVIDER_MODE='stripe' and a non-placeholder sk_test_ key is configured.
    - Falls back cleanly to the deterministic Mock Sandbox Adapter when PAYMENT_PROVIDER_MODE='mock' or placeholder credentials are used.
    Never collects or stores raw card numbers or CVV codes.
    """

    @property
    def use_live_stripe_sdk(self) -> bool:
        key = settings.STRIPE_SECRET_KEY or ""
        return (
            settings.PAYMENT_PROVIDER_MODE.lower() == "stripe"
            and key.startswith("sk_test_")
            and "placeholder" not in key.lower()
        )

    def get_status(self) -> dict[str, Any]:
        mode = "stripe_test_sdk" if self.use_live_stripe_sdk else "mock_sandbox"
        return {
            "provider": "stripe",
            "mode": mode,
            "status": "healthy",
            "currency": settings.PAYMENT_CURRENCY,
        }

    def create_checkout_session(
        self,
        *,
        payment_reference: str,
        order_reference: str,
        amount: Decimal,
        currency: str,
        customer_email: str,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        cents = int((amount * Decimal("100")).quantize(Decimal("1")))
        if self.use_live_stripe_sdk:
            stripe.api_key = settings.STRIPE_SECRET_KEY
            try:
                session = stripe.checkout.Session.create(
                    mode="payment",
                    customer_email=customer_email,
                    client_reference_id=order_reference,
                    line_items=[
                        {
                            "price_data": {
                                "currency": currency.lower(),
                                "unit_amount": cents,
                                "product_data": {"name": f"NexaCommerce Order {order_reference}"},
                            },
                            "quantity": 1,
                        }
                    ],
                    metadata={
                        "payment_reference": payment_reference,
                        "order_reference": order_reference,
                    },
                    success_url=f"{settings.PAYMENT_SUCCESS_URL}?order={order_reference}&payment={payment_reference}",
                    cancel_url=f"{settings.PAYMENT_CANCEL_URL}?order={order_reference}&payment={payment_reference}",
                    idempotency_key=idempotency_key,
                )
                return {
                    "provider": "stripe",
                    "session_id": session.id,
                    "payment_intent_id": str(session.payment_intent or f"pi_{uuid.uuid4().hex[:18]}"),
                    "checkout_url": session.url,
                    "raw": {"id": session.id, "status": session.status},
                }
            except stripe.StripeError as exc:
                logger.error("Stripe SDK checkout session error: %s", type(exc).__name__)
                raise ExternalIntegrationError("Stripe sandbox session creation failed.") from exc

        session_id = f"cs_test_mock_{uuid.uuid4().hex[:20]}"
        intent_id = f"pi_test_mock_{uuid.uuid4().hex[:20]}"
        checkout_url = f"{settings.FRONTEND_URL}/checkout?payment_ref={payment_reference}&session_id={session_id}"
        return {
            "provider": "mock",
            "session_id": session_id,
            "payment_intent_id": intent_id,
            "checkout_url": checkout_url,
            "raw": {
                "id": session_id,
                "payment_intent": intent_id,
                "amount_total": cents,
                "currency": currency.lower(),
                "mode": "mock_sandbox",
            },
        }

    def issue_refund(
        self,
        *,
        payment_intent_id: str | None,
        amount: Decimal,
        currency: str,
        reason: str,
    ) -> dict[str, Any]:
        cents = int((amount * Decimal("100")).quantize(Decimal("1")))
        if self.use_live_stripe_sdk and payment_intent_id and not payment_intent_id.startswith("pi_test_mock_"):
            stripe.api_key = settings.STRIPE_SECRET_KEY
            try:
                refund = stripe.Refund.create(
                    payment_intent=payment_intent_id,
                    amount=cents,
                    metadata={"reason": reason[:200]},
                )
                return {
                    "provider_refund_id": refund.id,
                    "status": "succeeded" if refund.status in ("succeeded", "pending") else "failed",
                    "raw": {"id": refund.id, "status": refund.status, "amount": cents},
                }
            except stripe.StripeError as exc:
                logger.error("Stripe SDK refund error: %s", type(exc).__name__)
                raise ExternalIntegrationError("Stripe sandbox refund request failed.") from exc

        refund_id = f"re_test_mock_{uuid.uuid4().hex[:18]}"
        return {
            "provider_refund_id": refund_id,
            "status": "succeeded",
            "raw": {
                "id": refund_id,
                "payment_intent": payment_intent_id,
                "amount": cents,
                "currency": currency.lower(),
                "status": "succeeded",
                "mode": "mock_sandbox",
            },
        }

    def verify_and_parse_webhook(self, raw_body: bytes, signature_header: str | None) -> dict[str, Any]:
        if self.use_live_stripe_sdk:
            if not signature_header:
                raise AppException("Missing Stripe-Signature header.", status_code=400, code="INVALID_WEBHOOK_SIGNATURE")
            try:
                event = stripe.Webhook.construct_event(
                    payload=raw_body,
                    sig_header=signature_header,
                    secret=settings.STRIPE_WEBHOOK_SECRET,
                )
                return dict(event)
            except Exception as exc:
                raise AppException("Webhook signature verification failed.", status_code=400, code="INVALID_WEBHOOK_SIGNATURE") from exc

        # Mock / Sandbox HMAC verification if signature provided, otherwise parse JSON in local test/mock mode
        if signature_header and signature_header.startswith("sha256="):
            expected = "sha256=" + hmac.new(
                settings.STRIPE_WEBHOOK_SECRET.encode("utf-8"),
                raw_body,
                hashlib.sha256,
            ).hexdigest()
            if not hmac.compare_digest(expected, signature_header):
                raise AppException("Invalid sandbox webhook HMAC signature.", status_code=400, code="INVALID_WEBHOOK_SIGNATURE")

        try:
            parsed = json.loads(raw_body.decode("utf-8"))
            if not isinstance(parsed, dict) or "id" not in parsed or "type" not in parsed:
                raise ValueError("Missing event id or type")
            return parsed
        except ValueError as exc:
            raise AppException("Malformed webhook event payload.", status_code=400, code="MALFORMED_WEBHOOK") from exc


payment_gateway = PaymentGatewayAdapter()
