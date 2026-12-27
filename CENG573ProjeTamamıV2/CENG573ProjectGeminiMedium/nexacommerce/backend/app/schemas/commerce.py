from datetime import datetime
from decimal import Decimal
from typing import Optional
from pydantic import BaseModel, Field
from app.schemas.common import APIModel


class CartItemAddRequest(BaseModel):
    product_id: int = Field(gt=0)
    variant_id: Optional[int] = None
    quantity: int = Field(default=1, ge=1, le=100)


class CartItemUpdateRequest(BaseModel):
    quantity: int = Field(ge=0, le=100)


class ApplyCouponRequest(BaseModel):
    code: str = Field(min_length=2, max_length=60)


class CartShippingMethodRequest(BaseModel):
    shipping_method: str = Field(pattern="^(standard|express|overnight)$")


class CartMergeRequest(BaseModel):
    guest_token: str = Field(min_length=4, max_length=120)


class CartItemOut(BaseModel):
    id: int
    product_id: int
    variant_id: Optional[int] = None
    sku: str
    product_name: str
    product_slug: str
    variant_name: Optional[str] = None
    image_url: Optional[str] = None
    unit_price: Decimal
    tax_rate: Decimal
    quantity: int
    available_stock: int
    line_subtotal: Decimal


class CartOut(BaseModel):
    id: int
    user_id: Optional[int] = None
    guest_token: Optional[str] = None
    coupon_code: Optional[str] = None
    shipping_method: str
    currency: str
    items: list[CartItemOut]
    item_count: int
    subtotal_amount: Decimal
    discount_amount: Decimal
    tax_amount: Decimal
    shipping_amount: Decimal
    total_amount: Decimal


class InlineAddressPayload(BaseModel):
    recipient_name: str = Field(min_length=1, max_length=150)
    phone_number: Optional[str] = Field(default=None, max_length=40)
    line1: str = Field(min_length=2, max_length=255)
    line2: Optional[str] = Field(default=None, max_length=255)
    city: str = Field(min_length=1, max_length=100)
    state: str = Field(default="", max_length=100)
    postal_code: str = Field(min_length=2, max_length=30)
    country: str = Field(default="United States", min_length=2, max_length=80)


class OrderCreateRequest(BaseModel):
    shipping_address_id: Optional[int] = None
    billing_address_id: Optional[int] = None
    shipping_address: Optional[InlineAddressPayload] = None
    billing_address: Optional[InlineAddressPayload] = None
    use_shipping_for_billing: bool = True
    shipping_method: str = Field(default="standard", pattern="^(standard|express|overnight)$")
    coupon_code: Optional[str] = Field(default=None, max_length=60)
    notes: str = Field(default="", max_length=1000)
    idempotency_key: Optional[str] = Field(default=None, max_length=100)


class OrderItemOut(APIModel):
    id: int
    product_id: int
    variant_id: Optional[int] = None
    sku_snapshot: str
    product_name_snapshot: str
    variant_name_snapshot: Optional[str] = None
    unit_price: Decimal
    tax_rate: Decimal
    quantity: int
    line_subtotal: Decimal
    returned_quantity: int


class OrderStatusHistoryOut(APIModel):
    id: int
    from_status: Optional[str] = None
    to_status: str
    actor_id: Optional[int] = None
    note: str
    created_at: datetime


class ShipmentOut(APIModel):
    id: int
    carrier: str
    service_level: str
    tracking_number: str
    status: str
    estimated_delivery: Optional[datetime] = None
    shipped_at: Optional[datetime] = None
    delivered_at: Optional[datetime] = None
    tracking_events: list[dict] = Field(default_factory=list)


class InvoiceSummaryOut(APIModel):
    id: int
    invoice_number: str
    issued_at: datetime
    total_amount: Decimal
    currency: str


class OrderOut(APIModel):
    id: int
    order_reference: str
    user_id: int
    customer_email: Optional[str] = None
    coupon_code: Optional[str] = None
    shipping_address_snapshot: dict
    billing_address_snapshot: dict
    shipping_method: str
    subtotal_amount: Decimal
    discount_amount: Decimal
    tax_amount: Decimal
    shipping_amount: Decimal
    total_amount: Decimal
    currency: str
    payment_reference: Optional[str] = None
    status: str
    notes: str
    items: list[OrderItemOut] = Field(default_factory=list)
    status_history: list[OrderStatusHistoryOut] = Field(default_factory=list)
    shipment: Optional[ShipmentOut] = None
    invoice: Optional[InvoiceSummaryOut] = None
    created_at: datetime
    updated_at: datetime


class OrderCancelRequest(BaseModel):
    reason: str = Field(default="Customer requested cancellation", max_length=500)


class OrderStatusUpdateRequest(BaseModel):
    status: str = Field(
        pattern="^(pending_payment|paid|processing|shipped|delivered|canceled|return_requested|returned|partially_refunded|refunded)$"
    )
    note: str = Field(default="", max_length=255)


class PaymentCheckoutRequest(BaseModel):
    order_id: int = Field(gt=0)
    success_url: Optional[str] = Field(default=None, max_length=500)
    cancel_url: Optional[str] = Field(default=None, max_length=500)


class PaymentSimulationActionRequest(BaseModel):
    reason: Optional[str] = Field(default=None, max_length=255)


class PaymentTransactionOut(APIModel):
    id: int
    transaction_reference: str
    transaction_type: str
    amount: Decimal
    currency: str
    status: str
    created_at: datetime


class PaymentOut(APIModel):
    id: int
    order_id: int
    order_reference: Optional[str] = None
    user_id: int
    provider: str
    provider_session_id: Optional[str] = None
    provider_payment_intent_id: Optional[str] = None
    amount: Decimal
    refunded_amount: Decimal
    currency: str
    status: str
    checkout_url: Optional[str] = None
    failure_reason: Optional[str] = None
    transactions: list[PaymentTransactionOut] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class ReturnItemInput(BaseModel):
    order_item_id: int = Field(gt=0)
    quantity: int = Field(ge=1)
    reason: str = Field(default="", max_length=255)


class ReturnRequestCreate(BaseModel):
    reason: str = Field(min_length=5, max_length=1500)
    attachment_file_id: Optional[int] = None
    items: list[ReturnItemInput] = Field(min_length=1)


class ReturnReviewUpdateRequest(BaseModel):
    status: str = Field(pattern="^(approved|rejected|received|completed)$")
    inspection_notes: str = Field(default="", max_length=1500)


class ReturnItemOut(APIModel):
    id: int
    order_item_id: int
    product_name: Optional[str] = None
    quantity: int
    reason: str
    condition_status: str


class ReturnRequestOut(APIModel):
    id: int
    order_id: int
    order_reference: Optional[str] = None
    user_id: int
    status: str
    reason: str
    inspection_notes: str
    requested_refund_amount: Decimal
    reviewed_by_id: Optional[int] = None
    attachment_file_id: Optional[int] = None
    items: list[ReturnItemOut] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class RefundCreateRequest(BaseModel):
    order_id: int = Field(gt=0)
    payment_id: Optional[int] = None
    return_request_id: Optional[int] = None
    amount: Optional[Decimal] = Field(default=None, gt=Decimal("0.00"))
    reason: str = Field(min_length=3, max_length=1000)


class RefundOut(APIModel):
    id: int
    order_id: int
    order_reference: Optional[str] = None
    payment_id: int
    return_request_id: Optional[int] = None
    initiated_by_id: Optional[int] = None
    amount: Decimal
    currency: str
    reason: str
    status: str
    provider_refund_id: Optional[str] = None
    created_at: datetime
