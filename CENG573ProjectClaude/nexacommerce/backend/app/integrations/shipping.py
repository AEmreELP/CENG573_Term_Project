"""Shipping provider abstraction with a deterministic mock carrier.

A real carrier implements ShippingProvider and is returned by get_provider().
"""
import hashlib
import logging
from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol

from app.integrations.base import with_retry

log = logging.getLogger("app.integrations.shipping")


@dataclass
class Label:
    carrier: str
    tracking_number: str


class ShippingProvider(Protocol):
    def quote(self, method: dict, subtotal: Decimal, free_threshold: Decimal, method_code: str) -> Decimal: ...
    def create_label(self, order_reference: str) -> Label: ...
    def track(self, tracking_number: str, status: str) -> dict: ...


class MockShippingProvider:
    carrier = "NexaShip (mock)"

    def quote(self, method: dict, subtotal: Decimal, free_threshold: Decimal, method_code: str) -> Decimal:
        if method_code == "standard" and subtotal >= free_threshold:
            return Decimal("0.00")
        return Decimal(method["price"]).quantize(Decimal("0.01"))

    def create_label(self, order_reference: str) -> Label:
        def call() -> Label:
            digest = hashlib.sha256(order_reference.encode()).hexdigest()[:12].upper()
            return Label(self.carrier, f"NX{digest}")

        label = with_retry("shipping.create_label", call)
        log.info("label created for %s", order_reference)
        return label

    def track(self, tracking_number: str, status: str) -> dict:
        steps = ["label_created", "in_transit", "delivered"]
        reached = steps.index(status) if status in steps else 0
        return {"tracking_number": tracking_number, "carrier": self.carrier, "status": status,
                "checkpoints": [{"status": s, "completed": i <= reached} for i, s in enumerate(steps)]}


def get_provider() -> ShippingProvider:
    return MockShippingProvider()
