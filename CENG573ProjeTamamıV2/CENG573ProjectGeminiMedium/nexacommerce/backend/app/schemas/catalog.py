from datetime import datetime
from decimal import Decimal
from typing import Optional
from pydantic import BaseModel, Field, model_validator
from app.schemas.common import APIModel


class CategoryCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    slug: Optional[str] = Field(default=None, max_length=140)
    description: str = Field(default="", max_length=2000)
    parent_id: Optional[int] = None
    is_active: bool = True


class CategoryUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    slug: Optional[str] = Field(default=None, max_length=140)
    description: Optional[str] = Field(default=None, max_length=2000)
    parent_id: Optional[int] = None
    is_active: Optional[bool] = None


class CategoryOut(APIModel):
    id: int
    name: str
    slug: str
    description: str
    parent_id: Optional[int] = None
    is_active: bool
    product_count: int = 0
    created_at: datetime


class ProductImageIn(BaseModel):
    url: str = Field(min_length=1, max_length=500)
    alt_text: str = Field(default="", max_length=200)
    is_primary: bool = False
    sort_order: int = 0
    file_id: Optional[int] = None


class ProductImageOut(APIModel):
    id: int
    url: str
    alt_text: str
    is_primary: bool
    sort_order: int
    file_id: Optional[int] = None


class ProductVariantIn(BaseModel):
    sku: str = Field(min_length=2, max_length=80)
    name: str = Field(min_length=1, max_length=150)
    option_name: str = Field(default="Option", max_length=60)
    option_value: str = Field(min_length=1, max_length=80)
    price_override: Optional[Decimal] = Field(default=None, ge=Decimal("0.01"))
    stock_quantity: int = Field(default=10, ge=0)
    is_active: bool = True


class ProductVariantOut(APIModel):
    id: int
    product_id: int
    sku: str
    name: str
    option_name: str
    option_value: str
    price_override: Optional[Decimal] = None
    available_stock: int = 0
    is_active: bool


class ProductAttributeIn(BaseModel):
    attribute_name: str = Field(min_length=1, max_length=100)
    attribute_value: str = Field(min_length=1, max_length=255)


class ProductAttributeOut(APIModel):
    id: int
    attribute_name: str
    attribute_value: str


class ProductCreateRequest(BaseModel):
    sku: str = Field(min_length=2, max_length=64)
    name: str = Field(min_length=2, max_length=200)
    slug: Optional[str] = Field(default=None, max_length=220)
    short_description: str = Field(default="", max_length=500)
    detailed_description: str = Field(default="", max_length=10000)
    primary_category_id: Optional[int] = None
    category_ids: list[int] = Field(default_factory=list)
    brand: str = Field(default="NexaBrand", min_length=1, max_length=120)
    regular_price: Decimal = Field(gt=Decimal("0.00"))
    discount_price: Optional[Decimal] = Field(default=None, gt=Decimal("0.00"))
    tax_rate: Decimal = Field(default=Decimal("0.0800"), ge=Decimal("0.0000"), le=Decimal("1.0000"))
    currency: str = Field(default="USD", min_length=3, max_length=10)
    stock_quantity: int = Field(default=0, ge=0)
    low_stock_threshold: int = Field(default=5, ge=0)
    status: str = Field(default="active", pattern="^(active|draft|inactive|archived)$")
    is_featured: bool = False
    images: list[ProductImageIn] = Field(default_factory=list)
    variants: list[ProductVariantIn] = Field(default_factory=list)
    attributes: list[ProductAttributeIn] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_prices(self):
        if self.discount_price is not None and self.discount_price >= self.regular_price:
            raise ValueError("Discount price must be strictly lower than regular price.")
        return self


class ProductUpdateRequest(BaseModel):
    sku: Optional[str] = Field(default=None, min_length=2, max_length=64)
    name: Optional[str] = Field(default=None, min_length=2, max_length=200)
    slug: Optional[str] = Field(default=None, max_length=220)
    short_description: Optional[str] = Field(default=None, max_length=500)
    detailed_description: Optional[str] = Field(default=None, max_length=10000)
    primary_category_id: Optional[int] = None
    category_ids: Optional[list[int]] = None
    brand: Optional[str] = Field(default=None, min_length=1, max_length=120)
    regular_price: Optional[Decimal] = Field(default=None, gt=Decimal("0.00"))
    discount_price: Optional[Decimal] = Field(default=None, ge=Decimal("0.00"))
    clear_discount_price: bool = False
    tax_rate: Optional[Decimal] = Field(default=None, ge=Decimal("0.0000"), le=Decimal("1.0000"))
    currency: Optional[str] = Field(default=None, min_length=3, max_length=10)
    stock_quantity: Optional[int] = Field(default=None, ge=0)
    status: Optional[str] = Field(default=None, pattern="^(active|draft|inactive|archived)$")
    is_featured: Optional[bool] = None
    images: Optional[list[ProductImageIn]] = None
    attributes: Optional[list[ProductAttributeIn]] = None


class ProductOut(APIModel):
    id: int
    sku: str
    name: str
    slug: str
    short_description: str
    detailed_description: str
    primary_category_id: Optional[int] = None
    category_name: Optional[str] = None
    categories: list[CategoryOut] = Field(default_factory=list)
    brand: str
    regular_price: Decimal
    discount_price: Optional[Decimal] = None
    effective_price: Decimal
    tax_rate: Decimal
    currency: str
    stock_quantity: int
    in_stock: bool
    status: str
    is_featured: bool
    average_rating: Decimal
    review_count: int
    popularity_score: int = 0
    primary_image_url: Optional[str] = None
    images: list[ProductImageOut] = Field(default_factory=list)
    variants: list[ProductVariantOut] = Field(default_factory=list)
    attributes: list[ProductAttributeOut] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class ReviewCreateRequest(BaseModel):
    rating: int = Field(ge=1, le=5)
    title: str = Field(min_length=2, max_length=160)
    content: str = Field(min_length=5, max_length=3000)


class ReviewUpdateRequest(BaseModel):
    rating: Optional[int] = Field(default=None, ge=1, le=5)
    title: Optional[str] = Field(default=None, min_length=2, max_length=160)
    content: Optional[str] = Field(default=None, min_length=5, max_length=3000)


class ReviewModerationRequest(BaseModel):
    moderation_status: str = Field(pattern="^(approved|pending|rejected)$")


class ReviewOut(APIModel):
    id: int
    product_id: int
    product_name: Optional[str] = None
    user_id: int
    customer_name: str = "Customer"
    rating: int
    title: str
    content: str
    moderation_status: str
    is_verified_purchase: bool
    created_at: datetime
    updated_at: datetime


class WishlistItemOut(BaseModel):
    id: int
    product_id: int
    added_at: datetime
    product: ProductOut
