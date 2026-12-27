from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class CartItemAddRequest(BaseModel):
    product_id: int
    variant_id: int | None = None
    quantity: int = Field(default=1, ge=1, le=99)


class CartItemUpdateRequest(BaseModel):
    quantity: int = Field(..., ge=0, le=99)


class ApplyCouponRequest(BaseModel):
    code: str = Field(..., min_length=2, max_length=64)


class UpdateCartShippingRequest(BaseModel):
    shipping_method: str = Field(..., pattern="^(standard|express)$")


class CartItemResponse(BaseModel):
    id: int
    product_id: int
    product_name: str
    product_slug: str
    sku: str
    image_url: str | None = None
    variant_id: int | None = None
    variant_name: str | None = None
    quantity: int
    unit_price: Decimal
    line_subtotal: Decimal
    tax_rate: Decimal
    available_stock: int
    is_available: bool


class CartResponse(BaseModel):
    id: int
    guest_token: str | None = None
    currency: str
    shipping_method: str
    coupon_code: str | None = None
    coupon_description: str | None = None
    items: list[CartItemResponse]
    item_count: int
    subtotal: Decimal
    discount_amount: Decimal
    tax_amount: Decimal
    shipping_amount: Decimal
    total_amount: Decimal
    has_stock_issues: bool = False


class CouponCreateRequest(BaseModel):
    code: str = Field(..., min_length=3, max_length=64)
    name: str = Field(..., min_length=2, max_length=150)
    description: str | None = None
    discount_type: str = Field(..., pattern="^(percentage|fixed_amount)$")
    discount_value: Decimal = Field(..., gt=Decimal("0"))
    min_order_amount: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    max_discount_amount: Decimal | None = Field(default=None, gt=Decimal("0"))
    currency: str = Field(default="USD", min_length=3, max_length=3)
    starts_at: datetime | None = None
    expires_at: datetime | None = None
    usage_limit: int | None = Field(default=None, ge=1)
    per_customer_limit: int = Field(default=1, ge=1)
    applicable_product_id: int | None = None
    applicable_category_id: int | None = None
    is_active: bool = True


class CouponUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=150)
    description: str | None = None
    discount_type: str | None = Field(default=None, pattern="^(percentage|fixed_amount)$")
    discount_value: Decimal | None = Field(default=None, gt=Decimal("0"))
    min_order_amount: Decimal | None = Field(default=None, ge=Decimal("0"))
    max_discount_amount: Decimal | None = None
    starts_at: datetime | None = None
    expires_at: datetime | None = None
    usage_limit: int | None = None
    per_customer_limit: int | None = Field(default=None, ge=1)
    applicable_product_id: int | None = None
    applicable_category_id: int | None = None
    is_active: bool | None = None


class CouponResponse(ORMModel):
    id: int
    code: str
    name: str
    description: str | None = None
    discount_type: str
    discount_value: Decimal
    min_order_amount: Decimal
    max_discount_amount: Decimal | None = None
    currency: str
    starts_at: datetime | None = None
    expires_at: datetime | None = None
    usage_limit: int | None = None
    usage_count: int
    per_customer_limit: int
    applicable_product_id: int | None = None
    applicable_category_id: int | None = None
    is_active: bool
    created_at: datetime


class PromotionCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=160)
    slug: str | None = Field(default=None, max_length=180)
    description: str | None = None
    discount_type: str = Field(..., pattern="^(percentage|fixed_amount)$")
    discount_value: Decimal = Field(..., gt=Decimal("0"))
    category_id: int | None = None
    product_id: int | None = None
    banner_text: str | None = Field(default=None, max_length=255)
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    is_active: bool = True


class PromotionResponse(ORMModel):
    id: int
    name: str
    slug: str
    description: str | None = None
    discount_type: str
    discount_value: Decimal
    category_id: int | None = None
    product_id: int | None = None
    banner_text: str | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    is_active: bool
    created_at: datetime
