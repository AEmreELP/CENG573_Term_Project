from datetime import datetime
from decimal import Decimal
from typing import Any, Optional
from pydantic import BaseModel, Field
from app.schemas.common import APIModel, ValidEmailStr


class UploadedFileOut(APIModel):
    id: int
    owner_id: Optional[int] = None
    purpose: str
    original_filename: str
    stored_filename: str
    content_type: str
    size_bytes: int
    is_public: bool
    download_url: str
    created_at: datetime


class SupportTicketCreateRequest(BaseModel):
    category: str = Field(
        default="general_inquiries",
        pattern="^(account_issues|payment_issues|shipping_issues|product_issues|returns|refunds|general_inquiries)$",
    )
    priority: str = Field(default="medium", pattern="^(low|medium|high|urgent)$")
    subject: str = Field(min_length=3, max_length=200)
    message: str = Field(min_length=5, max_length=4000)
    order_id: Optional[int] = None
    attachment_file_id: Optional[int] = None


class SupportMessageCreateRequest(BaseModel):
    body: str = Field(min_length=1, max_length=4000)
    attachment_file_id: Optional[int] = None


class SupportTicketUpdateRequest(BaseModel):
    status: Optional[str] = Field(default=None, pattern="^(open|in_progress|resolved|closed)$")
    priority: Optional[str] = Field(default=None, pattern="^(low|medium|high|urgent)$")
    assigned_admin_id: Optional[int] = None


class SupportMessageOut(APIModel):
    id: int
    ticket_id: int
    sender_id: int
    sender_name: str = "User"
    is_staff_reply: bool
    body: str
    attachment_file_id: Optional[int] = None
    created_at: datetime


class SupportTicketOut(APIModel):
    id: int
    ticket_number: str
    user_id: int
    customer_email: Optional[str] = None
    assigned_admin_id: Optional[int] = None
    order_id: Optional[int] = None
    category: str
    priority: str
    status: str
    subject: str
    messages: list[SupportMessageOut] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class InventoryUpdateRequest(BaseModel):
    available_stock: Optional[int] = Field(default=None, ge=0)
    adjustment_delta: Optional[int] = None
    low_stock_threshold: Optional[int] = Field(default=None, ge=0)
    reason: str = Field(default="Manual administrative adjustment", min_length=2, max_length=255)


class InventoryOut(APIModel):
    id: int
    product_id: int
    product_name: str = ""
    sku: str = ""
    variant_id: Optional[int] = None
    variant_name: Optional[str] = None
    available_stock: int
    reserved_stock: int
    sold_stock: int
    low_stock_threshold: int
    is_low_stock: bool = False
    updated_at: datetime


class InventoryMovementOut(APIModel):
    id: int
    inventory_id: int
    product_id: int
    variant_id: Optional[int] = None
    movement_type: str
    quantity_change: int
    reason: str
    reference_type: Optional[str] = None
    reference_id: Optional[str] = None
    actor_id: Optional[int] = None
    created_at: datetime


class CouponCreateRequest(BaseModel):
    code: str = Field(min_length=2, max_length=60)
    description: str = Field(default="", max_length=255)
    discount_type: str = Field(pattern="^(percentage|fixed)$")
    discount_value: Decimal = Field(gt=Decimal("0.00"))
    min_order_amount: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"))
    max_discount_amount: Optional[Decimal] = Field(default=None, gt=Decimal("0.00"))
    starts_at: Optional[datetime] = None
    expires_at: Optional[datetime] = None
    usage_limit: Optional[int] = Field(default=None, ge=1)
    per_customer_limit: int = Field(default=1, ge=1)
    applicable_product_id: Optional[int] = None
    applicable_category_id: Optional[int] = None
    is_active: bool = True


class CouponUpdateRequest(BaseModel):
    description: Optional[str] = Field(default=None, max_length=255)
    discount_type: Optional[str] = Field(default=None, pattern="^(percentage|fixed)$")
    discount_value: Optional[Decimal] = Field(default=None, gt=Decimal("0.00"))
    min_order_amount: Optional[Decimal] = Field(default=None, ge=Decimal("0.00"))
    max_discount_amount: Optional[Decimal] = Field(default=None, gt=Decimal("0.00"))
    starts_at: Optional[datetime] = None
    expires_at: Optional[datetime] = None
    usage_limit: Optional[int] = Field(default=None, ge=1)
    per_customer_limit: Optional[int] = Field(default=None, ge=1)
    applicable_product_id: Optional[int] = None
    applicable_category_id: Optional[int] = None
    is_active: Optional[bool] = None


class CouponOut(APIModel):
    id: int
    code: str
    description: str
    discount_type: str
    discount_value: Decimal
    min_order_amount: Decimal
    max_discount_amount: Optional[Decimal] = None
    starts_at: Optional[datetime] = None
    expires_at: Optional[datetime] = None
    usage_limit: Optional[int] = None
    per_customer_limit: int
    used_count: int
    applicable_product_id: Optional[int] = None
    applicable_category_id: Optional[int] = None
    is_active: bool
    created_at: datetime


class PromotionCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    description: str = Field(default="", max_length=1000)
    discount_type: str = Field(default="percentage", pattern="^(percentage|fixed)$")
    discount_value: Decimal = Field(gt=Decimal("0.00"))
    category_id: Optional[int] = None
    starts_at: Optional[datetime] = None
    ends_at: Optional[datetime] = None
    is_active: bool = True


class PromotionOut(APIModel):
    id: int
    name: str
    description: str
    discount_type: str
    discount_value: Decimal
    category_id: Optional[int] = None
    starts_at: Optional[datetime] = None
    ends_at: Optional[datetime] = None
    is_active: bool
    created_at: datetime


class AdminUserUpdateRequest(BaseModel):
    first_name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    last_name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    phone_number: Optional[str] = Field(default=None, max_length=40)
    is_active: Optional[bool] = None
    is_verified: Optional[bool] = None
    is_locked: Optional[bool] = None


class SuperAdminCreateAdminRequest(BaseModel):
    email: ValidEmailStr
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=8, max_length=128)
    role_name: str = Field(default="admin", pattern="^(admin|super_admin)$")


class SuperAdminUpdateAdminRequest(BaseModel):
    first_name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    last_name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    is_active: Optional[bool] = None
    is_locked: Optional[bool] = None
    role_names: Optional[list[str]] = None


class PermissionOut(APIModel):
    id: int
    code: str
    name: str
    module: str
    description: str


class RoleCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=60)
    description: str = Field(default="", max_length=500)
    permission_codes: list[str] = Field(default_factory=list)


class RoleUpdateRequest(BaseModel):
    description: Optional[str] = Field(default=None, max_length=500)
    permission_codes: Optional[list[str]] = None


class RoleOut(APIModel):
    id: int
    name: str
    description: str
    is_system: bool
    permissions: list[PermissionOut] = Field(default_factory=list)


class ApplicationSettingOut(APIModel):
    id: int
    key: str
    category: str
    value_json: dict[str, Any]
    description: str
    is_secret: bool
    updated_at: datetime


class SettingItemPatch(BaseModel):
    key: str = Field(min_length=1, max_length=100)
    category: str = Field(default="general", max_length=60)
    value_json: dict[str, Any]
    description: Optional[str] = Field(default=None, max_length=255)


class SettingsBulkUpdateRequest(BaseModel):
    settings: list[SettingItemPatch] = Field(min_length=1)


class IntegrationSettingOut(APIModel):
    id: int
    provider_key: str
    display_name: str
    integration_type: str
    is_enabled: bool
    mode: str
    config_json: dict[str, Any]
    secret_masked: str
    status_message: str
    updated_at: datetime


class IntegrationSettingUpdateRequest(BaseModel):
    is_enabled: Optional[bool] = None
    mode: Optional[str] = Field(default=None, pattern="^(sandbox|test|mock|disabled)$")
    config_json: Optional[dict[str, Any]] = None
    new_secret_value: Optional[str] = Field(default=None, max_length=255)
    status_message: Optional[str] = Field(default=None, max_length=255)


class AuditLogOut(APIModel):
    id: int
    event_uuid: str
    actor_id: Optional[int] = None
    actor_role: str
    action_type: str
    resource_type: str
    resource_id: Optional[str] = None
    request_id: Optional[str] = None
    ip_address: Optional[str] = None
    outcome: str
    metadata_json: dict[str, Any]
    created_at: datetime


class ImportSummaryOut(BaseModel):
    total_rows: int
    created_count: int
    updated_count: int
    error_count: int
    errors: list[dict[str, Any]] = Field(default_factory=list)
