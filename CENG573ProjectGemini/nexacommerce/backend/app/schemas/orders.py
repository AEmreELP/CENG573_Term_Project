from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field, model_validator

from app.schemas.common import ORMModel


class InlineAddressInput(BaseModel):
    recipient_name: str = Field(..., min_length=1, max_length=150)
    phone: str | None = Field(default=None, max_length=32)
    line1: str = Field(..., min_length=2, max_length=255)
    line2: str | None = Field(default=None, max_length=255)
    city: str = Field(..., min_length=1, max_length=120)
    state: str = Field(..., min_length=1, max_length=120)
    postal_code: str = Field(..., min_length=2, max_length=32)
    country_code: str = Field(default="US", min_length=2, max_length=2)


class OrderCreateRequest(BaseModel):
    shipping_address_id: int | None = None
    shipping_address: InlineAddressInput | None = None
    billing_address_id: int | None = None
    billing_address: InlineAddressInput | None = None
    use_shipping_for_billing: bool = True
    shipping_method: str = Field(default="standard", pattern="^(standard|express)$")
    coupon_code: str | None = Field(default=None, max_length=64)
    idempotency_key: str | None = Field(default=None, max_length=128)
    notes: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def check_addresses(self) -> OrderCreateRequest:
        if self.shipping_address_id is None and self.shipping_address is None:
            raise ValueError("Either shipping_address_id or shipping_address must be provided.")
        if not self.use_shipping_for_billing and self.billing_address_id is None and self.billing_address is None:
            raise ValueError("Billing address is required when use_shipping_for_billing is false.")
        return self


class OrderItemResponse(ORMModel):
    id: int
    product_id: int
    variant_id: int | None = None
    sku_snapshot: str
    product_name_snapshot: str
    variant_name_snapshot: str | None = None
    quantity: int
    returned_quantity: int
    unit_price: Decimal
    tax_rate: Decimal
    tax_amount: Decimal
    discount_amount: Decimal
    line_total: Decimal


class OrderStatusHistoryResponse(ORMModel):
    id: int
    from_status: str | None = None
    to_status: str
    note: str | None = None
    actor_id: int | None = None
    created_at: datetime


class ShipmentResponse(ORMModel):
    id: int
    carrier: str
    service_level: str
    tracking_number: str | None = None
    tracking_url: str | None = None
    status: str
    shipping_cost: Decimal
    estimated_delivery_at: datetime | None = None
    shipped_at: datetime | None = None
    delivered_at: datetime | None = None
    tracking_events: list[dict[str, Any]] = []


class InvoiceSummaryResponse(ORMModel):
    id: int
    invoice_number: str
    status: str
    total_amount: Decimal
    currency: str
    issued_at: datetime


class OrderResponse(BaseModel):
    id: int
    order_reference: str
    user_id: int
    customer_email: str | None = None
    customer_name: str | None = None
    status: str
    currency: str
    subtotal: Decimal
    discount_amount: Decimal
    tax_amount: Decimal
    shipping_amount: Decimal
    total_amount: Decimal
    coupon_code_snapshot: str | None = None
    shipping_method: str
    shipping_address_snapshot: dict[str, Any]
    billing_address_snapshot: dict[str, Any]
    payment_reference: str | None = None
    notes: str | None = None
    cancellation_reason: str | None = None
    placed_at: datetime
    paid_at: datetime | None = None
    canceled_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    items: list[OrderItemResponse] = []
    status_history: list[OrderStatusHistoryResponse] = []
    shipments: list[ShipmentResponse] = []
    invoice: InvoiceSummaryResponse | None = None


class OrderCancelRequest(BaseModel):
    reason: str = Field(default="Canceled by customer request", min_length=3, max_length=255)


class AdminOrderStatusUpdateRequest(BaseModel):
    status: str = Field(
        ...,
        pattern="^(pending_payment|paid|processing|shipped|delivered|canceled|return_requested|returned|partially_refunded|refunded)$",
    )
    note: str | None = Field(default=None, max_length=255)


class ReturnItemInput(BaseModel):
    order_item_id: int
    quantity: int = Field(..., ge=1)
    reason: str | None = Field(default=None, max_length=200)


class ReturnCreateRequest(BaseModel):
    reason: str = Field(..., min_length=3, max_length=200)
    customer_notes: str | None = Field(default=None, max_length=1500)
    attachment_file_id: int | None = None
    items: list[ReturnItemInput] = Field(..., min_length=1)


class AdminReturnUpdateRequest(BaseModel):
    status: str = Field(..., pattern="^(approved|rejected|received|inspected|refunded|closed)$")
    admin_notes: str | None = Field(default=None, max_length=1000)
    inspection_result: str | None = Field(default=None, max_length=255)
    approved_refund_amount: Decimal | None = Field(default=None, ge=Decimal("0"))
    restock_items: bool = True
    issue_refund_now: bool = False


class ReturnItemResponse(ORMModel):
    id: int
    order_item_id: int
    quantity: int
    reason: str | None = None
    condition_notes: str | None = None
    refund_amount: Decimal


class ReturnRequestResponse(BaseModel):
    id: int
    return_reference: str
    order_id: int
    order_reference: str | None = None
    user_id: int
    status: str
    reason: str
    customer_notes: str | None = None
    admin_notes: str | None = None
    inspection_result: str | None = None
    requested_refund_amount: Decimal
    approved_refund_amount: Decimal | None = None
    restock_items: bool
    attachment_file_id: int | None = None
    reviewed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    items: list[ReturnItemResponse] = []


class PaymentCheckoutRequest(BaseModel):
    order_id: int
    idempotency_key: str | None = Field(default=None, max_length=128)
    simulate_outcome: str | None = Field(
        default=None,
        pattern="^(succeeded|failed|canceled|pending)$",
        description="Optional immediate sandbox outcome for local demonstration & automated tests",
    )


class PaymentSimulateActionRequest(BaseModel):
    outcome: str = Field(..., pattern="^(succeeded|failed|canceled)$")
    failure_reason: str | None = Field(default=None, max_length=200)


class PaymentTransactionResponse(ORMModel):
    id: int
    transaction_type: str
    provider_transaction_id: str
    amount: Decimal
    currency: str
    status: str
    created_at: datetime


class PaymentResponse(BaseModel):
    id: int
    payment_reference: str
    order_id: int
    order_reference: str | None = None
    user_id: int
    provider: str
    provider_session_id: str | None = None
    provider_payment_intent_id: str | None = None
    status: str
    amount: Decimal
    refunded_amount: Decimal
    currency: str
    checkout_url: str | None = None
    failure_code: str | None = None
    failure_message: str | None = None
    paid_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    transactions: list[PaymentTransactionResponse] = []


class AdminRefundCreateRequest(BaseModel):
    payment_id: int | None = None
    order_id: int | None = None
    return_request_id: int | None = None
    amount: Decimal | None = Field(default=None, gt=Decimal("0"))
    reason: str = Field(..., min_length=3, max_length=255)
    restock_order_items: bool = False


class RefundResponse(ORMModel):
    id: int
    refund_reference: str
    payment_id: int
    order_id: int
    return_request_id: int | None = None
    amount: Decimal
    currency: str
    reason: str
    status: str
    provider_refund_id: str | None = None
    initiated_by: int | None = None
    processed_at: datetime | None = None
    created_at: datetime
