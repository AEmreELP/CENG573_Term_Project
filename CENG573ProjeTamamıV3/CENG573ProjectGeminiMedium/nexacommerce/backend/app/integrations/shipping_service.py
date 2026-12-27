from datetime import datetime, timedelta, timezone
from decimal import Decimal
import secrets
from typing import Any


SHIPPING_RATES: dict[str, dict[str, Any]] = {
    "standard": {
        "carrier": "NexaExpress",
        "label": "Standard Ground (3-5 business days)",
        "base_cost": Decimal("7.99"),
        "free_over": Decimal("100.00"),
        "estimated_days": 4,
    },
    "express": {
        "carrier": "NexaExpress Air",
        "label": "Express 2-Day Air",
        "base_cost": Decimal("18.99"),
        "free_over": Decimal("250.00"),
        "estimated_days": 2,
    },
    "overnight": {
        "carrier": "GlobalParcel Priority",
        "label": "Next-Day Overnight",
        "base_cost": Decimal("29.99"),
        "free_over": None,
        "estimated_days": 1,
    },
}


class MockShippingIntegration:
    """Configurable shipping rate calculator and mock shipment tracking integration."""

    def calculate_shipping_cost(
        self,
        shipping_method: str,
        discounted_subtotal: Decimal,
        custom_free_threshold: Decimal | None = None,
    ) -> Decimal:
        if discounted_subtotal <= Decimal("0.00"):
            return Decimal("0.00")
        info = SHIPPING_RATES.get(shipping_method, SHIPPING_RATES["standard"])
        threshold = custom_free_threshold if custom_free_threshold is not None else info["free_over"]
        if threshold is not None and discounted_subtotal >= threshold:
            return Decimal("0.00")
        return Decimal(str(info["base_cost"])).quantize(Decimal("0.01"))

    def create_shipment_payload(self, order_reference: str, shipping_method: str) -> dict[str, Any]:
        info = SHIPPING_RATES.get(shipping_method, SHIPPING_RATES["standard"])
        now = datetime.now(timezone.utc)
        tracking_number = f"NX-{order_reference.replace('NX-', '')}-{secrets.token_hex(4).upper()}"
        est = now + timedelta(days=int(info["estimated_days"]))
        return {
            "carrier": info["carrier"],
            "service_level": shipping_method if shipping_method in SHIPPING_RATES else "standard",
            "tracking_number": tracking_number,
            "estimated_delivery": est,
            "tracking_events": [
                {
                    "timestamp": now.isoformat(),
                    "status": "label_created",
                    "location": "NexaCommerce Fulfillment Center",
                    "description": "Shipping label generated and package queued for carrier pickup.",
                }
            ],
        }

    def build_tracking_event(self, status: str, description: str) -> dict[str, str]:
        return {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "status": status,
            "location": "NexaExpress Regional Hub",
            "description": description,
        }


shipping_integration = MockShippingIntegration()
