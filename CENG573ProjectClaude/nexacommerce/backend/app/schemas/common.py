"""Request and response schemas. Requests reject unknown fields."""
import re
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any, Generic, Literal, TypeVar

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, model_validator


def _strong(value: str) -> str:
    if not (re.search(r"[a-z]", value) and re.search(r"[A-Z]", value) and re.search(r"\d", value)):
        raise ValueError("must contain upper case, lower case and a digit")
    return value


Password = Annotated[str, Field(min_length=10, max_length=128), AfterValidator(_strong)]
Name = Annotated[str, Field(min_length=1, max_length=80)]
Price = Annotated[Decimal, Field(ge=0, max_digits=10, decimal_places=2)]
Ident = Annotated[int, Field(ge=1, le=2**31 - 1)]


class In(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Out(BaseModel):
    model_config = ConfigDict(extra="allow")


T = TypeVar("T")


class PageOut(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int
    pages: int


class Message(Out):
    message: str


class Register(In):
    first_name: Name
    last_name: Name
    email: EmailStr
    password: Password
    password_confirmation: str
    phone: str | None = Field(None, max_length=32, pattern=r"^[0-9+ ()-]*$")
    accept_terms: bool

    @model_validator(mode="after")
    def check(self):
        if self.password != self.password_confirmation:
            raise ValueError("Passwords do not match")
        if not self.accept_terms:
            raise ValueError("The terms must be accepted")
        return self


class Login(In):
    email: str = Field(max_length=255)
    password: str = Field(max_length=128)
    otp: str | None = Field(None, max_length=8)


class Refresh(In):
    refresh_token: str | None = Field(None, max_length=200)


class Email(In):
    email: EmailStr


class Token(In):
    token: str = Field(min_length=10, max_length=200)


class ResetPassword(Token):
    password: Password


class ChangePassword(In):
    current_password: str = Field(max_length=128)
    new_password: Password


class Otp(In):
    otp: str = Field(min_length=6, max_length=8)


class ProfileUpdate(In):
    first_name: Name | None = None
    last_name: Name | None = None
    phone: str | None = Field(None, max_length=32, pattern=r"^[0-9+ ()-]*$")
    bio: str | None = Field(None, max_length=500)
    avatar_file_id: Ident | None = None


class AddressIn(In):
    kind: Literal["shipping", "billing"]
    full_name: str = Field(min_length=1, max_length=160)
    line1: str = Field(min_length=1, max_length=200)
    line2: str | None = Field(None, max_length=200)
    city: str = Field(min_length=1, max_length=100)
    state: str | None = Field(None, max_length=100)
    postal_code: str = Field(min_length=2, max_length=24)
    country: str = Field(pattern=r"^[A-Z]{2}$")
    phone: str | None = Field(None, max_length=32)
    is_default: bool = False


class Preferences(In):
    login_alerts: bool | None = None
    order_updates: bool | None = None
    support_updates: bool | None = None


class CartAdd(In):
    product_id: Ident
    variant_id: Ident | None = None
    quantity: int = Field(1, ge=1, le=99)


class CartUpdate(In):
    quantity: int = Field(ge=1, le=99)


class CouponApply(In):
    code: str = Field(min_length=1, max_length=40)


class OrderCreate(In):
    shipping_address_id: Ident
    billing_address_id: Ident
    shipping_method: str = Field(max_length=32)
    idempotency_key: str = Field(min_length=8, max_length=80)
    expected_total: Price | None = None


class Reason(In):
    reason: str = Field("Requested by customer", min_length=3, max_length=255)


class ReturnLine(In):
    order_item_id: Ident
    quantity: int = Field(ge=1, le=99)


class ReturnIn(In):
    reason: str = Field(min_length=3, max_length=1000)
    items: list[ReturnLine] = Field(min_length=1, max_length=50)


class ReturnAction(In):
    action: Literal["approve", "reject", "receive", "refund"]
    notes: str = Field("", max_length=1000)
    restock: bool = True


class Checkout(In):
    order_id: Ident


class MockOutcome(In):
    outcome: Literal["succeeded", "failed", "canceled"]


class RefundIn(In):
    order_id: Ident
    amount: Price | None = None
    reason: str = Field(min_length=3, max_length=255)


class ReviewIn(In):
    rating: int = Field(ge=1, le=5)
    title: str = Field(min_length=2, max_length=150)
    content: str = Field(min_length=5, max_length=4000)


class Moderation(In):
    status: Literal["approved", "rejected"]


TicketCategory = Literal["account", "payment", "shipping", "product", "returns", "refunds", "general"]
Priority = Literal["low", "normal", "high", "urgent"]


class TicketIn(In):
    subject: str = Field(min_length=3, max_length=200)
    category: TicketCategory
    priority: Priority = "normal"
    message: str = Field(min_length=2, max_length=4000)
    file_id: Ident | None = None


class MessageIn(In):
    body: str = Field(min_length=1, max_length=4000)
    file_id: Ident | None = None


class TicketUpdate(In):
    status: Literal["open", "pending", "closed"] | None = None
    priority: Priority | None = None
    assignee_id: Ident | None = None


class VariantIn(In):
    sku: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=120)
    price_delta: Decimal = Field(Decimal("0"), max_digits=10, decimal_places=2)
    is_active: bool = True
    initial_stock: int = Field(0, ge=0, le=1_000_000)


class ImageIn(In):
    url: str = Field(max_length=500, pattern=r"^(/|https?://)")
    file_id: Ident | None = None
    alt_text: str = Field("", max_length=200)


class ProductFields(In):
    name: str | None = Field(None, min_length=2, max_length=200)
    short_description: str | None = Field(None, max_length=300)
    description: str | None = Field(None, max_length=10000)
    brand: str | None = Field(None, max_length=100)
    price: Price | None = None
    discount_price: Price | None = None
    tax_rate: Decimal | None = Field(None, ge=0, le=1, decimal_places=4)
    status: Literal["draft", "active", "inactive"] | None = None
    is_featured: bool | None = None
    category_ids: list[Ident] | None = None
    attributes: dict[str, str] | None = None
    variants: list[VariantIn] | None = None
    images: list[ImageIn] | None = None

    @model_validator(mode="after")
    def no_null_required(self):
        for name in ("name", "short_description", "description", "brand", "price", "status", "is_featured"):
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        return self


class ProductCreate(ProductFields):
    sku: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=2, max_length=200)
    price: Price
    initial_stock: int = Field(0, ge=0, le=1_000_000)


class CategoryIn(In):
    name: str = Field(min_length=2, max_length=100)
    description: str = Field("", max_length=2000)
    is_active: bool = True


class InventoryPatch(In):
    delta: int | None = Field(None, ge=-1_000_000, le=1_000_000)
    low_stock_threshold: int | None = Field(None, ge=0, le=1_000_000)
    note: str = Field("", max_length=255)


class CouponFields(In):
    kind: Literal["percent", "fixed"] | None = None
    value: Price | None = None
    min_order_amount: Price | None = None
    max_discount_amount: Price | None = None
    starts_at: datetime | None = None
    expires_at: datetime | None = None
    usage_limit: int | None = Field(None, ge=1)
    per_customer_limit: int | None = Field(None, ge=1)
    product_ids: list[Ident] | None = None
    category_ids: list[Ident] | None = None
    is_active: bool | None = None


class CouponCreate(CouponFields):
    code: str = Field(pattern=r"^[A-Za-z0-9_-]{3,40}$")
    kind: Literal["percent", "fixed"]
    value: Price


class PromotionIn(In):
    name: str = Field(min_length=2, max_length=120)
    percent: Decimal = Field(gt=0, le=90, decimal_places=2)
    category_id: Ident | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    is_active: bool = True


class OrderStatusIn(In):
    status: Literal["processing", "shipped", "delivered", "canceled"]
    note: str = Field("", max_length=255)


class CustomerPatch(In):
    first_name: Name | None = None
    last_name: Name | None = None
    phone: str | None = Field(None, max_length=32)
    is_active: bool | None = None
    unlock: bool | None = None
    admin_note: str | None = Field(None, max_length=500)


class ExportIn(In):
    kind: Literal["orders", "products", "customers", "financial"]
    format: Literal["csv", "json"] = "csv"
    status: str | None = Field(None, max_length=24)
    start: str | None = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    end: str | None = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")


class AdminCreate(In):
    email: EmailStr
    first_name: Name
    last_name: Name
    password: Password
    role_ids: list[Ident] = Field(min_length=1)


class AdminPatch(In):
    first_name: Name | None = None
    last_name: Name | None = None
    is_active: bool | None = None
    role_ids: list[Ident] | None = Field(None, min_length=1)


class RoleIn(In):
    name: str = Field(pattern=r"^[a-z][a-z0-9_]{2,63}$")
    description: str = Field("", max_length=255)
    permissions: list[str] = []


class RolePatch(In):
    description: str | None = Field(None, max_length=255)
    permissions: list[str] | None = None


class SettingsPatch(In):
    settings: dict[str, dict[str, Any]]


class IntegrationPatch(In):
    enabled: bool | None = None
    config: dict[str, str] | None = None
