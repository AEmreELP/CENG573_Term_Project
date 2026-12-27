from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field
from app.schemas.auth import UserSummaryOut
from app.schemas.common import APIModel


class CustomerProfileOut(APIModel):
    company_name: Optional[str] = None
    bio: str = ""
    preferred_currency: str = "USD"
    preferred_language: str = "en"
    loyalty_points: int = 0


class UserMeOut(BaseModel):
    user: UserSummaryOut
    profile: CustomerProfileOut


class UpdateProfileRequest(BaseModel):
    first_name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    last_name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    phone_number: Optional[str] = Field(default=None, max_length=40)
    avatar_file_id: Optional[int] = None
    company_name: Optional[str] = Field(default=None, max_length=150)
    bio: Optional[str] = Field(default=None, max_length=1000)
    preferred_currency: Optional[str] = Field(default=None, max_length=10)
    preferred_language: Optional[str] = Field(default=None, max_length=10)


class AddressCreateRequest(BaseModel):
    address_type: str = Field(default="shipping", pattern="^(shipping|billing)$")
    label: str = Field(default="Home", min_length=1, max_length=60)
    recipient_name: str = Field(min_length=1, max_length=150)
    phone_number: Optional[str] = Field(default=None, max_length=40)
    line1: str = Field(min_length=2, max_length=255)
    line2: Optional[str] = Field(default=None, max_length=255)
    city: str = Field(min_length=1, max_length=100)
    state: str = Field(default="", max_length=100)
    postal_code: str = Field(min_length=2, max_length=30)
    country: str = Field(default="United States", min_length=2, max_length=80)
    is_default: bool = False


class AddressUpdateRequest(BaseModel):
    address_type: Optional[str] = Field(default=None, pattern="^(shipping|billing)$")
    label: Optional[str] = Field(default=None, min_length=1, max_length=60)
    recipient_name: Optional[str] = Field(default=None, min_length=1, max_length=150)
    phone_number: Optional[str] = Field(default=None, max_length=40)
    line1: Optional[str] = Field(default=None, min_length=2, max_length=255)
    line2: Optional[str] = Field(default=None, max_length=255)
    city: Optional[str] = Field(default=None, min_length=1, max_length=100)
    state: Optional[str] = Field(default=None, max_length=100)
    postal_code: Optional[str] = Field(default=None, min_length=2, max_length=30)
    country: Optional[str] = Field(default=None, min_length=2, max_length=80)
    is_default: Optional[bool] = None


class AddressOut(APIModel):
    id: int
    user_id: int
    address_type: str
    label: str
    recipient_name: str
    phone_number: Optional[str] = None
    line1: str
    line2: Optional[str] = None
    city: str
    state: str
    postal_code: str
    country: str
    is_default: bool
    created_at: datetime
    updated_at: datetime


class NotificationPreferenceOut(APIModel):
    email_order_updates: bool
    email_payment_alerts: bool
    email_shipping_updates: bool
    email_support_replies: bool
    email_promotions: bool
    email_security_alerts: bool
    login_notification_enabled: bool
    updated_at: datetime


class NotificationPreferenceUpdateRequest(BaseModel):
    email_order_updates: Optional[bool] = None
    email_payment_alerts: Optional[bool] = None
    email_shipping_updates: Optional[bool] = None
    email_support_replies: Optional[bool] = None
    email_promotions: Optional[bool] = None
    email_security_alerts: Optional[bool] = None
    login_notification_enabled: Optional[bool] = None


class NotificationOut(APIModel):
    id: int
    recipient_email: str
    notification_type: str
    subject: str
    body: str
    is_read: bool
    delivery_status: str
    created_at: datetime


class WishlistItemAddRequest(BaseModel):
    product_id: int = Field(gt=0)
