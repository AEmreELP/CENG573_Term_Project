"""Audit, settings, notifications, support, files, exports and wishlists."""
from datetime import datetime

from sqlalchemy import String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Model, fk


class AuditLog(Model):
    __tablename__ = "audit_logs"
    actor_id: Mapped[int | None] = fk("users.id", ondelete="SET NULL", nullable=True)
    actor_role: Mapped[str] = mapped_column(String(64), default="anonymous")
    action: Mapped[str] = mapped_column(String(64), index=True)
    resource_type: Mapped[str] = mapped_column(String(48), index=True)
    resource_id: Mapped[str | None] = mapped_column(String(64))
    request_id: Mapped[str] = mapped_column(String(64), default="-")
    outcome: Mapped[str] = mapped_column(String(16), default="success")
    details: Mapped[dict] = mapped_column(JSONB, default=dict)


class ApplicationSetting(Model):
    __tablename__ = "application_settings"
    key: Mapped[str] = mapped_column(String(64), unique=True)
    value: Mapped[dict] = mapped_column(JSONB)


class IntegrationSetting(Model):
    """Non-secret configuration only. Credentials live in environment variables."""
    __tablename__ = "integration_settings"
    name: Mapped[str] = mapped_column(String(32), unique=True)
    enabled: Mapped[bool] = mapped_column(default=True)
    config: Mapped[dict] = mapped_column(JSONB, default=dict)
    last_status: Mapped[str] = mapped_column(String(32), default="unknown")
    last_checked_at: Mapped[datetime | None]


class Notification(Model):
    """Doubles as the email outbox processed by the worker."""
    __tablename__ = "notifications"
    user_id: Mapped[int | None] = fk("users.id", ondelete="CASCADE", nullable=True)
    recipient: Mapped[str] = mapped_column(String(255))
    kind: Mapped[str] = mapped_column(String(48), index=True)
    subject: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    sensitive: Mapped[bool] = mapped_column(default=False)
    status: Mapped[str] = mapped_column(String(16), default="pending", index=True)  # pending|sent|failed
    attempts: Mapped[int] = mapped_column(default=0)
    next_attempt_at: Mapped[datetime | None] = mapped_column(index=True)
    sent_at: Mapped[datetime | None]
    last_error: Mapped[str | None] = mapped_column(String(255))


class SupportTicket(Model):
    __tablename__ = "support_tickets"
    user_id: Mapped[int] = fk("users.id", ondelete="CASCADE")
    assignee_id: Mapped[int | None] = fk("users.id", ondelete="SET NULL", nullable=True)
    subject: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(24), index=True)
    priority: Mapped[str] = mapped_column(String(12), default="normal")
    status: Mapped[str] = mapped_column(String(16), default="open", index=True)
    messages: Mapped[list["SupportMessage"]] = relationship(order_by="SupportMessage.id", lazy="selectin")


class SupportMessage(Model):
    __tablename__ = "support_messages"
    ticket_id: Mapped[int] = fk("support_tickets.id", ondelete="CASCADE")
    author_id: Mapped[int] = fk("users.id", ondelete="CASCADE")
    body: Mapped[str] = mapped_column(Text)
    is_staff: Mapped[bool] = mapped_column(default=False)
    file_id: Mapped[int | None] = fk("uploaded_files.id", ondelete="SET NULL", nullable=True)


class UploadedFile(Model):
    __tablename__ = "uploaded_files"
    owner_id: Mapped[int | None] = fk("users.id", ondelete="SET NULL", nullable=True)
    purpose: Mapped[str] = mapped_column(String(24), index=True)
    original_name: Mapped[str] = mapped_column(String(255))
    storage_path: Mapped[str] = mapped_column(String(255), unique=True)
    content_type: Mapped[str] = mapped_column(String(100))
    size: Mapped[int]
    is_public: Mapped[bool] = mapped_column(default=False)
    return_id: Mapped[int | None] = fk("return_requests.id", ondelete="SET NULL", nullable=True)
    deleted_at: Mapped[datetime | None]


class ReportExport(Model):
    __tablename__ = "report_exports"
    requested_by: Mapped[int | None] = fk("users.id", ondelete="SET NULL", nullable=True)
    kind: Mapped[str] = mapped_column(String(24))
    format: Mapped[str] = mapped_column(String(8))
    filters: Mapped[dict] = mapped_column(JSONB, default=dict)
    status: Mapped[str] = mapped_column(String(12), default="pending", index=True)
    row_count: Mapped[int] = mapped_column(default=0)
    content: Mapped[str | None] = mapped_column(Text)


class Wishlist(Model):
    __tablename__ = "wishlists"
    user_id: Mapped[int] = fk("users.id", ondelete="CASCADE")
    __table_args__ = (UniqueConstraint("user_id"),)


class WishlistItem(Model):
    __tablename__ = "wishlist_items"
    wishlist_id: Mapped[int] = fk("wishlists.id", ondelete="CASCADE")
    product_id: Mapped[int] = fk("products.id", ondelete="CASCADE")
    __table_args__ = (UniqueConstraint("wishlist_id", "product_id"),)
