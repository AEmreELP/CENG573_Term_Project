from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger("nexacommerce.shipping")


class MockShippingIntegration:
    """Configurable shipping carrier and shipment tracking service abstraction."""

    CARRIER_NAME = "NexaExpress Sandbox Logistics"

    def get_status(self) -> dict[str, Any]:
        return {
            "provider": "shipping_carrier",
            "carrier": self.CARRIER_NAME,
            "mode": "mock",
            "status": "healthy",
        }

    def quote_rates(self, subtotal_after_discount: Decimal) -> list[dict[str, Any]]:
        std_cost = (
            Decimal("0.00")
            if subtotal_after_discount >= settings.FREE_SHIPPING_THRESHOLD
            else settings.STANDARD_SHIPPING_RATE
        )
        return [
            {
                "service_level": "standard",
                "name": "Standard Ground (3-5 business days)",
                "cost": str(std_cost.quantize(Decimal("0.01"))),
                "estimated_days": 5,
            },
            {
                "service_level": "express",
                "name": "NexaExpress Priority Air (1-2 business days)",
                "cost": str(settings.EXPRESS_SHIPPING_RATE.quantize(Decimal("0.01"))),
                "estimated_days": 2,
            },
        ]

    def create_shipment_label(self, order_reference: str, service_level: str) -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        days = 2 if service_level == "express" else 5
        tracking_number = f"NXTRK-{uuid.uuid4().hex[:10].upper()}"
        tracking_url = f"{settings.FRONTEND_URL}/account/orders?track={tracking_number}"
        events = [
            {
                "timestamp": now.isoformat(),
                "status": "label_created",
                "location": "Central Fulfillment Hub",
                "description": f"Shipping label generated for {order_reference}",
            },
            {
                "timestamp": now.isoformat(),
                "status": "in_transit",
                "location": "Regional Sort Facility",
                "description": "Package departed NexaExpress origin facility",
            },
        ]
        logger.info("Created mock shipment label %s for order %s", tracking_number, order_reference)
        return {
            "carrier": self.CARRIER_NAME,
            "service_level": service_level,
            "tracking_number": tracking_number,
            "tracking_url": tracking_url,
            "estimated_delivery_at": now + timedelta(days=days),
            "shipped_at": now,
            "events": events,
        }

    def get_tracking_timeline(self, tracking_number: str, current_status: str) -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        return {
            "tracking_number": tracking_number,
            "carrier": self.CARRIER_NAME,
            "status": current_status,
            "checked_at": now.isoformat(),
        }


shipping_integration = MockShippingIntegration()
