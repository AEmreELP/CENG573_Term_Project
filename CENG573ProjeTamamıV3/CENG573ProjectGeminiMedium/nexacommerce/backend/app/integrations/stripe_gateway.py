from decimal import Decimal
import json
import logging
import secrets
from typing import Any, Optional
import stripe
from app.core.config import get_settings
from app.core.security import verify_hmac_signature

logger = logging.getLogger("nexacommerce.stripe")


class StripePaymentGateway:
    """
    Stripe payment integration supporting both official Stripe Python SDK test-mode
    and a deterministic local MockPaymentAdapter when sandbox credentials are not configured.
    """

    @property
    def settings(self):
        return get_settings()

    @property
    def is_live_stripe_test_mode(self) -> bool:
        return self.settings.stripe_live_sandbox_enabled

    def create_checkout_session(
        self,
        *,
        order_id: int,
        order_reference: str,
        amount: Decimal,
        currency: str,
        customer_email: str,
        success_url: Optional[str] = None,
        cancel_url: Optional[str] = None,
    ) -> dict[str, Any]:
        cents = int((amount * Decimal("100")).quantize(Decimal("1")))
        resolved_success = success_url or f"{self.settings.PAYMENT_SUCCESS_URL}?order_id={order_id}"
        resolved_cancel = cancel_url or f"{self.settings.PAYMENT_CANCEL_URL}?order_id={order_id}"

        if self.is_live_stripe_test_mode:
            stripe.api_key = self.settings.STRIPE_SECRET_KEY
            session = stripe.checkout.Session.create(
                payment_method_types=["card"],
                mode="payment",
                customer_email=customer_email,
                line_items=[
                    {
                        "price_data": {
                            "currency": currency.lower(),
                            "product_data": {"name": f"NexaCommerce Order {order_reference}"},
                            "unit_amount": cents,
                        },
                        "quantity": 1,
                    }
                ],
                metadata={"order_id": str(order_id), "order_reference": order_reference},
                success_url=resolved_success,
                cancel_url=resolved_cancel,
            )
            return {
                "provider": "stripe_test",
                "session_id": session.id,
                "payment_intent_id": getattr(session, "payment_intent", None) or f"pi_{secrets.token_hex(10)}",
                "checkout_url": session.url,
                "status": "pending",
                "raw": {"id": session.id, "mode": "stripe_sdk_test"},
            }

        # Mock sandbox adapter
        session_id = f"cs_test_mock_{secrets.token_hex(12)}"
        intent_id = f"pi_test_mock_{secrets.token_hex(12)}"
        mock_url = f"{resolved_success}&session_id={session_id}&mock=1"
        logger.info("Created mock Stripe sandbox checkout session %s for order %s", session_id, order_reference)
        return {
            "provider": "stripe_mock_sandbox",
            "session_id": session_id,
            "payment_intent_id": intent_id,
            "checkout_url": mock_url,
            "status": "pending",
            "raw": {
                "id": session_id,
                "payment_intent": intent_id,
                "amount_total": cents,
                "currency": currency.lower(),
                "mode": "mock_sandbox_adapter",
            },
        }

    def create_refund(
        self,
        *,
        payment_intent_id: str,
        amount: Decimal,
        currency: str,
        reason: str,
    ) -> dict[str, Any]:
        cents = int((amount * Decimal("100")).quantize(Decimal("1")))
        if self.is_live_stripe_test_mode and not payment_intent_id.startswith("pi_test_mock_"):
            stripe.api_key = self.settings.STRIPE_SECRET_KEY
            refund = stripe.Refund.create(
                payment_intent=payment_intent_id,
                amount=cents,
                metadata={"reason_note": reason[:200]},
            )
            return {
                "refund_id": refund.id,
                "status": refund.status or "succeeded",
                "amount": amount,
                "raw": {"id": refund.id, "amount": cents, "currency": currency.lower()},
            }

        refund_id = f"re_test_mock_{secrets.token_hex(12)}"
        return {
            "refund_id": refund_id,
            "status": "succeeded",
            "amount": amount,
            "raw": {
                "id": refund_id,
                "payment_intent": payment_intent_id,
                "amount": cents,
                "currency": currency.lower(),
                "mode": "mock_sandbox_adapter",
            },
        }

    def parse_and_verify_webhook(
        self, payload_bytes: bytes, signature_header: Optional[str]
    ) -> dict[str, Any]:
        secret = self.settings.STRIPE_WEBHOOK_SECRET
        if self.is_live_stripe_test_mode:
            stripe.api_key = self.settings.STRIPE_SECRET_KEY
            event = stripe.Webhook.construct_event(
                payload=payload_bytes,
                sig_header=signature_header or "",
                secret=secret,
            )
            return dict(event)

        if not signature_header or not verify_hmac_signature(payload_bytes, signature_header, secret):
            raise ValueError("Invalid webhook signature.")
        data = json.loads(payload_bytes.decode("utf-8"))
        if not isinstance(data, dict) or "id" not in data or "type" not in data:
            raise ValueError("Malformed webhook event payload.")
        return data

    def verify_settlement_eligibility(
        self,
        *,
        provider: str,
        session_id: Optional[str],
        payment_intent_id: Optional[str],
        interactive_sandbox: bool,
    ) -> dict[str, Any]:
        env_name = (self.settings.APP_ENV or "").lower()
        if interactive_sandbox:
            if env_name not in {"development", "testing"} or self.is_live_stripe_test_mode:
                raise PermissionError(
                    "Interactive sandbox payment settlement is restricted to local mock development/testing environments."
                )
            if provider != "stripe_mock_sandbox" or not (session_id or "").startswith("cs_test_mock_"):
                raise PermissionError(
                    "Only local mock sandbox sessions can be settled interactively; Stripe sessions require signed webhooks."
                )
            return {"verified_by": "mock_sandbox_environment_guard", "session_id": session_id}

        if self.is_live_stripe_test_mode and provider == "stripe_test" and payment_intent_id:
            stripe.api_key = self.settings.STRIPE_SECRET_KEY
            intent = stripe.PaymentIntent.retrieve(payment_intent_id)
            if getattr(intent, "status", None) != "succeeded":
                raise ValueError("Stripe PaymentIntent has not settled.")
            return {"verified_by": "stripe_sdk_intent_lookup", "intent_id": intent.id}

        return {"verified_by": "signed_webhook_hmac", "session_id": session_id}

    def status_report(self) -> dict[str, Any]:
        mode = "stripe_sdk_test" if self.is_live_stripe_test_mode else "mock_sandbox_adapter"
        return {
            "provider": "stripe",
            "mode": mode,
            "healthy": True,
            "currency": self.settings.PAYMENT_CURRENCY,
        }


payment_gateway = StripePaymentGateway()
