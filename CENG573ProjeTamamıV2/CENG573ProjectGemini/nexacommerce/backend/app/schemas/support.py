from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

TICKET_CATEGORIES_PATTERN = (
    "^(account_issues|payment_issues|shipping_issues|product_issues|returns|refunds|general_inquiries)$"
)


class SupportTicketCreateRequest(BaseModel):
    category: str = Field(..., pattern=TICKET_CATEGORIES_PATTERN)
    priority: str = Field(default="medium", pattern="^(low|medium|high|urgent)$")
    subject: str = Field(..., min_length=3, max_length=255)
    message: str = Field(..., min_length=5, max_length=4000)
    order_id: int | None = None
    attachment_file_id: int | None = None


class SupportMessageCreateRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    attachment_file_id: int | None = None


class SupportTicketStatusUpdateRequest(BaseModel):
    status: str = Field(..., pattern="^(open|in_progress|waiting_customer|resolved|closed)$")
    priority: str | None = Field(default=None, pattern="^(low|medium|high|urgent)$")
    assigned_to: int | None = None


class SupportMessageResponse(BaseModel):
    id: int
    ticket_id: int
    sender_id: int
    sender_name: str
    is_staff_reply: bool
    message: str
    attachment_file_id: int | None = None
    created_at: datetime


class SupportTicketResponse(BaseModel):
    id: int
    ticket_number: str
    user_id: int
    customer_email: str | None = None
    customer_name: str | None = None
    order_id: int | None = None
    assigned_to: int | None = None
    assignee_name: str | None = None
    category: str
    priority: str
    status: str
    subject: str
    closed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    messages: list[SupportMessageResponse] = []
