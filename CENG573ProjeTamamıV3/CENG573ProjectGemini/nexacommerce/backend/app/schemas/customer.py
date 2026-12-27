from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from app.schemas.auth import UserSummaryResponse
from app.schemas.common import ORMModel


class CustomerProfileDetail(ORMModel):
    date_of_birth: date | None = None
    company_name: str | None = None
    tax_id: str | None = None
    preferred_currency: str = "USD"
    preferred_language: str = "en"
    loyalty_points: int = 0
    notes: str | None = None


class UserMeResponse(UserSummaryResponse):
    profile: CustomerProfileDetail | None = None


class UpdateUserMeRequest(BaseModel):
    first_name: str | None = Field(default=None, min_length=1, max_length=100)
    last_name: str | None = Field(default=None, min_length=1, max_length=100)
    phone: str | None = Field(default=None, max_length=32)
    avatar_file_id: int | None = None
    date_of_birth: date | None = None
    company_name: str | None = Field(default=None, max_length=150)
    tax_id: str | None = Field(default=None, max_length=64)
    preferred_currency: str | None = Field(default=None, min_length=3, max_length=3)
    preferred_language: str | None = Field(default=None, min_length=2, max_length=10)


class AddressCreateRequest(BaseModel):
    address_type: str = Field(default="both", pattern="^(shipping|billing|both)$")
    label: str | None = Field(default=None, max_length=80)
    recipient_name: str = Field(..., min_length=1, max_length=150)
    phone: str | None = Field(default=None, max_length=32)
    line1: str = Field(..., min_length=2, max_length=255)
    line2: str | None = Field(default=None, max_length=255)
    city: str = Field(..., min_length=1, max_length=120)
    state: str = Field(..., min_length=1, max_length=120)
    postal_code: str = Field(..., min_length=2, max_length=32)
    country_code: str = Field(default="US", min_length=2, max_length=2)
    is_default_shipping: bool = False
    is_default_billing: bool = False


class AddressUpdateRequest(BaseModel):
    address_type: str | None = Field(default=None, pattern="^(shipping|billing|both)$")
    label: str | None = Field(default=None, max_length=80)
    recipient_name: str | None = Field(default=None, min_length=1, max_length=150)
    phone: str | None = Field(default=None, max_length=32)
    line1: str | None = Field(default=None, min_length=2, max_length=255)
    line2: str | None = Field(default=None, max_length=255)
    city: str | None = Field(default=None, min_length=1, max_length=120)
    state: str | None = Field(default=None, min_length=1, max_length=120)
    postal_code: str | None = Field(default=None, min_length=2, max_length=32)
    country_code: str | None = Field(default=None, min_length=2, max_length=2)
    is_default_shipping: bool | None = None
    is_default_billing: bool | None = None


class AddressResponse(ORMModel):
    id: int
    user_id: int
    address_type: str
    label: str | None = None
    recipient_name: str
    phone: str | None = None
    line1: str
    line2: str | None = None
    city: str
    state: str
    postal_code: str
    country_code: str
    is_default_shipping: bool
    is_default_billing: bool
    created_at: datetime
    updated_at: datetime


class NotificationPreferenceResponse(ORMModel):
    email_order_updates: bool
    email_payment_updates: bool
    email_shipping_updates: bool
    email_support_updates: bool
    email_promotions: bool
    email_security_alerts: bool
    login_alert_enabled: bool


class NotificationPreferenceUpdateRequest(BaseModel):
    email_order_updates: bool | None = None
    email_payment_updates: bool | None = None
    email_shipping_updates: bool | None = None
    email_support_updates: bool | None = None
    email_promotions: bool | None = None
    email_security_alerts: bool | None = None
    login_alert_enabled: bool | None = None


class NotificationResponse(ORMModel):
    id: int
    notification_type: str
    channel: str
    subject: str
    body_text: str
    is_read: bool
    delivery_status: str
    sent_at: datetime | None = None
    created_at: datetime


class WishlistItemCreateRequest(BaseModel):
    product_id: int
    variant_id: int | None = None
    notes: str | None = Field(default=None, max_length=255)


class WishlistItemResponse(BaseModel):
    id: int
    product_id: int
    product_name: str
    product_slug: str
    product_price: Decimal
    product_image: str | None = None
    variant_id: int | None = None
    variant_name: str | None = None
    notes: str | None = None
    created_at: datetime


class ActivityEventResponse(ORMModel):
    id: int
    event_uuid: str
    action_type: str
    resource_type: str
    resource_id: str | None = None
    ip_address: str | None = None
    outcome: str
    created_at: datetime
