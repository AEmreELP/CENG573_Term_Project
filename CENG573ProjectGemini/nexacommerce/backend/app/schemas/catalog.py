from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field, model_validator

from app.schemas.common import ORMModel


class CategoryResponse(ORMModel):
    id: int
    parent_id: int | None = None
    name: str
    slug: str
    description: str | None = None
    image_url: str | None = None
    is_active: bool
    sort_order: int
    product_count: int = 0


class CategoryCreateRequest(BaseModel):
    parent_id: int | None = None
    name: str = Field(..., min_length=2, max_length=120)
    slug: str | None = Field(default=None, max_length=150)
    description: str | None = None
    image_url: str | None = None
    is_active: bool = True
    sort_order: int = 0


class CategoryUpdateRequest(BaseModel):
    parent_id: int | None = None
    name: str | None = Field(default=None, min_length=2, max_length=120)
    slug: str | None = Field(default=None, max_length=150)
    description: str | None = None
    image_url: str | None = None
    is_active: bool | None = None
    sort_order: int | None = None


class ProductImageSchema(ORMModel):
    id: int
    file_id: int | None = None
    url: str
    alt_text: str | None = None
    is_primary: bool
    sort_order: int


class ProductAttributeSchema(ORMModel):
    id: int
    attribute_name: str
    attribute_value: str
    sort_order: int


class ProductVariantSchema(BaseModel):
    id: int
    sku: str
    name: str
    option_name: str
    option_value: str
    price_adjustment: Decimal
    regular_price_override: Decimal | None = None
    effective_price: Decimal
    available_stock: int = 0
    is_active: bool = True


class ProductCardResponse(BaseModel):
    id: int
    sku: str
    name: str
    slug: str
    short_description: str
    brand: str
    category_id: int | None = None
    category_name: str | None = None
    category_slug: str | None = None
    regular_price: Decimal
    discount_price: Decimal | None = None
    effective_price: Decimal
    currency: str
    tax_rate: Decimal
    status: str
    is_featured: bool
    available_stock: int
    in_stock: bool
    average_rating: Decimal
    review_count: int
    sold_count: int
    primary_image: str | None = None
    created_at: datetime


class ProductDetailResponse(ProductCardResponse):
    detailed_description: str
    images: list[ProductImageSchema] = []
    variants: list[ProductVariantSchema] = []
    attributes: list[ProductAttributeSchema] = []
    categories: list[CategoryResponse] = []
    related_products: list[ProductCardResponse] = []
    updated_at: datetime


class ProductVariantInput(BaseModel):
    sku: str = Field(..., min_length=2, max_length=80)
    name: str = Field(..., min_length=1, max_length=150)
    option_name: str = Field(..., min_length=1, max_length=64)
    option_value: str = Field(..., min_length=1, max_length=80)
    price_adjustment: Decimal = Decimal("0.00")
    regular_price_override: Decimal | None = None
    initial_stock: int = Field(default=20, ge=0)
    is_active: bool = True


class ProductAttributeInput(BaseModel):
    attribute_name: str = Field(..., min_length=1, max_length=100)
    attribute_value: str = Field(..., min_length=1, max_length=255)
    sort_order: int = 0


class ProductImageInput(BaseModel):
    url: str = Field(..., min_length=1, max_length=512)
    file_id: int | None = None
    alt_text: str | None = None
    is_primary: bool = False
    sort_order: int = 0


class ProductCreateRequest(BaseModel):
    sku: str = Field(..., min_length=2, max_length=64)
    name: str = Field(..., min_length=2, max_length=255)
    slug: str | None = Field(default=None, max_length=280)
    short_description: str = Field(..., min_length=5, max_length=500)
    detailed_description: str = Field(..., min_length=10)
    primary_category_id: int | None = None
    category_ids: list[int] = []
    brand: str = Field(..., min_length=1, max_length=120)
    regular_price: Decimal = Field(..., gt=Decimal("0"))
    discount_price: Decimal | None = Field(default=None, gt=Decimal("0"))
    tax_rate: Decimal = Field(default=Decimal("0.0800"), ge=Decimal("0"), le=Decimal("1"))
    currency: str = Field(default="USD", min_length=3, max_length=3)
    initial_stock: int = Field(default=25, ge=0)
    low_stock_threshold: int = Field(default=10, ge=0)
    status: str = Field(default="active", pattern="^(active|draft|inactive|archived)$")
    is_featured: bool = False
    images: list[ProductImageInput] = []
    variants: list[ProductVariantInput] = []
    attributes: list[ProductAttributeInput] = []

    @model_validator(mode="after")
    def validate_prices(self) -> ProductCreateRequest:
        if self.discount_price is not None and self.discount_price >= self.regular_price:
            raise ValueError("Discount price must be strictly lower than regular price.")
        return self


class ProductUpdateRequest(BaseModel):
    sku: str | None = Field(default=None, min_length=2, max_length=64)
    name: str | None = Field(default=None, min_length=2, max_length=255)
    slug: str | None = Field(default=None, max_length=280)
    short_description: str | None = Field(default=None, min_length=5, max_length=500)
    detailed_description: str | None = None
    primary_category_id: int | None = None
    category_ids: list[int] | None = None
    brand: str | None = Field(default=None, min_length=1, max_length=120)
    regular_price: Decimal | None = Field(default=None, gt=Decimal("0"))
    discount_price: Decimal | None = None
    clear_discount_price: bool = False
    tax_rate: Decimal | None = Field(default=None, ge=Decimal("0"), le=Decimal("1"))
    status: str | None = Field(default=None, pattern="^(active|draft|inactive|archived)$")
    is_featured: bool | None = None
    images: list[ProductImageInput] | None = None
    attributes: list[ProductAttributeInput] | None = None


class ReviewCreateRequest(BaseModel):
    rating: int = Field(..., ge=1, le=5)
    title: str = Field(..., min_length=2, max_length=200)
    content: str = Field(..., min_length=5, max_length=3000)


class ReviewUpdateRequest(BaseModel):
    rating: int | None = Field(default=None, ge=1, le=5)
    title: str | None = Field(default=None, min_length=2, max_length=200)
    content: str | None = Field(default=None, min_length=5, max_length=3000)


class ReviewModerateRequest(BaseModel):
    moderation_status: str = Field(..., pattern="^(pending|approved|rejected)$")
    moderation_notes: str | None = Field(default=None, max_length=500)


class ReviewResponse(BaseModel):
    id: int
    product_id: int
    product_name: str | None = None
    user_id: int
    author_name: str
    rating: int
    title: str
    content: str
    moderation_status: str
    moderation_notes: str | None = None
    is_verified_purchase: bool
    created_at: datetime
    updated_at: datetime


class InventoryRecordResponse(BaseModel):
    id: int
    product_id: int
    product_name: str
    product_sku: str
    variant_id: int | None = None
    variant_name: str | None = None
    variant_sku: str | None = None
    available_stock: int
    reserved_stock: int
    sold_stock: int
    low_stock_threshold: int
    is_low_stock: bool
    warehouse_location: str
    updated_at: datetime


class InventoryAdjustRequest(BaseModel):
    adjustment_type: str = Field(..., pattern="^(replenishment|adjustment|set_available)$")
    quantity: int = Field(...)
    low_stock_threshold: int | None = Field(default=None, ge=0)
    warehouse_location: str | None = Field(default=None, max_length=64)
    reason: str = Field(..., min_length=2, max_length=255)


class InventoryMovementResponse(ORMModel):
    id: int
    inventory_id: int
    movement_type: str
    quantity_delta: int
    available_after: int
    reserved_after: int
    sold_after: int
    reference_type: str | None = None
    reference_id: str | None = None
    reason: str | None = None
    actor_id: int | None = None
    created_at: datetime
