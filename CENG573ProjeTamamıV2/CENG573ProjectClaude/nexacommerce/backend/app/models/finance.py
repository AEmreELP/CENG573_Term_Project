from decimal import Decimal

from sqlalchemy import CheckConstraint, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Model, Money, fk


class Payment(Model):
    __tablename__ = "payments"
    order_id: Mapped[int] = fk("orders.id")
    provider: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(24), default="pending", index=True)
    amount: Mapped[Money]
    refunded_amount: Mapped[Money]
    currency: Mapped[str] = mapped_column(String(3))
    session_ref: Mapped[str | None] = mapped_column(String(255), unique=True)
    intent_ref: Mapped[str | None] = mapped_column(String(255), index=True)
    checkout_url: Mapped[str | None] = mapped_column(String(2000))
    failure_reason: Mapped[str | None] = mapped_column(String(255))
    __table_args__ = (CheckConstraint("refunded_amount <= amount", name="refund_within_amount"),)


class PaymentTransaction(Model):
    __tablename__ = "payment_transactions"
    payment_id: Mapped[int] = fk("payments.id", ondelete="CASCADE")
    kind: Mapped[str] = mapped_column(String(24))  # session|capture|failure|cancel|refund
    status: Mapped[str] = mapped_column(String(24))
    amount: Mapped[Money]
    provider_ref: Mapped[str | None] = mapped_column(String(255))


class PaymentEvent(Model):
    __tablename__ = "payment_events"
    provider: Mapped[str] = mapped_column(String(16))
    event_id: Mapped[str] = mapped_column(String(255))
    event_type: Mapped[str] = mapped_column(String(80))
    payment_id: Mapped[int | None] = fk("payments.id", ondelete="SET NULL", nullable=True)
    payload: Mapped[dict] = mapped_column(JSONB)
    __table_args__ = (UniqueConstraint("provider", "event_id", name="uq_payment_events_event"),)


class Refund(Model):
    __tablename__ = "refunds"
    payment_id: Mapped[int] = fk("payments.id")
    order_id: Mapped[int] = fk("orders.id")
    return_id: Mapped[int | None] = fk("return_requests.id", ondelete="SET NULL", nullable=True)
    amount: Mapped[Decimal]
    reason: Mapped[str] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(16), default="pending", index=True)  # pending|succeeded|failed
    actor_id: Mapped[int | None] = fk("users.id", ondelete="SET NULL", nullable=True)
    provider_ref: Mapped[str | None] = mapped_column(String(255), index=True)
    __table_args__ = (CheckConstraint("amount > 0", name="amount_positive"),)


class RefundTransaction(Model):
    __tablename__ = "refund_transactions"
    refund_id: Mapped[int] = fk("refunds.id", ondelete="CASCADE")
    status: Mapped[str] = mapped_column(String(16))
    provider_ref: Mapped[str | None] = mapped_column(String(255))
    message: Mapped[str] = mapped_column(String(255), default="")
