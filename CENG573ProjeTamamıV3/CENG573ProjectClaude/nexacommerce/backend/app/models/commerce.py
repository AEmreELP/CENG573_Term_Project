"""Carts, discounts and the order lifecycle."""
from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, Index, Numeric, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Model, Money, fk


class Coupon(Model):
    __tablename__ = "coupons"
    code: Mapped[str] = mapped_column(String(40), unique=True)
    kind: Mapped[str] = mapped_column(String(10))  # percent|fixed
    value: Mapped[Decimal]
    min_order_amount: Mapped[Money]
    max_discount_amount: Mapped[Decimal | None]
    starts_at: Mapped[datetime | None]
    expires_at: Mapped[datetime | None]
    usage_limit: Mapped[int | None]
    per_customer_limit: Mapped[int | None]
    product_ids: Mapped[list] = mapped_column(JSONB, default=list)
    category_ids: Mapped[list] = mapped_column(JSONB, default=list)
    is_active: Mapped[bool] = mapped_column(default=True)
    __table_args__ = (CheckConstraint("value > 0", name="value_positive"),)


class Promotion(Model):
    """Automatic campaign: percentage off a category (or everything) during a window."""
    __tablename__ = "promotions"
    name: Mapped[str] = mapped_column(String(120))
    percent: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    category_id: Mapped[int | None] = fk("categories.id", ondelete="CASCADE", nullable=True)
    starts_at: Mapped[datetime | None]
    ends_at: Mapped[datetime | None]
    is_active: Mapped[bool] = mapped_column(default=True)


class Cart(Model):
    __tablename__ = "carts"
    user_id: Mapped[int | None] = fk("users.id", ondelete="CASCADE", nullable=True)
    token_hash: Mapped[str | None] = mapped_column(String(64), unique=True)
    coupon_id: Mapped[int | None] = fk("coupons.id", ondelete="SET NULL", nullable=True)
    expires_at: Mapped[datetime] = mapped_column(index=True)
    items: Mapped[list["CartItem"]] = relationship(
        cascade="all, delete-orphan", order_by="CartItem.id", lazy="selectin")
    __table_args__ = (Index("uq_carts_user", "user_id", unique=True, postgresql_where=text("user_id IS NOT NULL")),)


class CartItem(Model):
    __tablename__ = "cart_items"
    cart_id: Mapped[int] = fk("carts.id", ondelete="CASCADE")
    product_id: Mapped[int] = fk("products.id", ondelete="CASCADE")
    variant_id: Mapped[int | None] = fk("product_variants.id", ondelete="CASCADE", nullable=True)
    quantity: Mapped[int]
    __table_args__ = (CheckConstraint("quantity > 0", name="quantity_positive"),)


class Order(Model):
    __tablename__ = "orders"
    reference: Mapped[str] = mapped_column(String(24), unique=True)
    user_id: Mapped[int] = fk("users.id")
    idempotency_key: Mapped[str] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(24), default="pending_payment", index=True)
    subtotal: Mapped[Money]
    discount_amount: Mapped[Money]
    tax_amount: Mapped[Money]
    shipping_amount: Mapped[Money]
    total: Mapped[Money]
    currency: Mapped[str] = mapped_column(String(3))
    shipping_method: Mapped[str] = mapped_column(String(32))
    shipping_address: Mapped[dict] = mapped_column(JSONB)
    billing_address: Mapped[dict] = mapped_column(JSONB)
    coupon_code: Mapped[str | None] = mapped_column(String(40))
    payment_reference: Mapped[str | None] = mapped_column(String(120))
    expires_at: Mapped[datetime | None] = mapped_column(index=True)
    paid_at: Mapped[datetime | None]
    delivered_at: Mapped[datetime | None]
    stock_state: Mapped[str] = mapped_column(String(12), default="reserved")  # reserved|sold|released|restored
    items: Mapped[list["OrderItem"]] = relationship(order_by="OrderItem.id", lazy="selectin")
    history: Mapped[list["OrderStatusHistory"]] = relationship(order_by="OrderStatusHistory.id", lazy="selectin")
    shipments: Mapped[list["Shipment"]] = relationship(lazy="selectin")
    __table_args__ = (UniqueConstraint("user_id", "idempotency_key", name="uq_orders_idempotency"),)


class OrderItem(Model):
    """Immutable price snapshot."""
    __tablename__ = "order_items"
    order_id: Mapped[int] = fk("orders.id", ondelete="CASCADE")
    product_id: Mapped[int] = fk("products.id")
    variant_id: Mapped[int | None] = fk("product_variants.id", ondelete="SET NULL", nullable=True)
    inventory_id: Mapped[int | None] = fk("inventory.id", ondelete="SET NULL", nullable=True)
    product_name: Mapped[str] = mapped_column(String(320))
    sku: Mapped[str] = mapped_column(String(64))
    unit_price: Mapped[Money]
    quantity: Mapped[int]
    discount_amount: Mapped[Money]
    tax_rate: Mapped[Decimal] = mapped_column(Numeric(5, 4))
    tax_amount: Mapped[Money]
    line_total: Mapped[Money]  # quantity*unit_price - discount + tax
    returned_quantity: Mapped[int] = mapped_column(default=0)


class CouponUsage(Model):
    __tablename__ = "coupon_usages"
    coupon_id: Mapped[int] = fk("coupons.id")
    user_id: Mapped[int] = fk("users.id", ondelete="CASCADE")
    order_id: Mapped[int] = fk("orders.id", ondelete="CASCADE")
    discount_amount: Mapped[Money]
    released: Mapped[bool] = mapped_column(default=False)
    __table_args__ = (UniqueConstraint("order_id"),)


class OrderStatusHistory(Model):
    __tablename__ = "order_status_history"
    order_id: Mapped[int] = fk("orders.id", ondelete="CASCADE")
    from_status: Mapped[str | None] = mapped_column(String(24))
    to_status: Mapped[str] = mapped_column(String(24))
    actor_id: Mapped[int | None] = fk("users.id", ondelete="SET NULL", nullable=True)
    note: Mapped[str] = mapped_column(String(255), default="")


class Shipment(Model):
    __tablename__ = "shipments"
    order_id: Mapped[int] = fk("orders.id", ondelete="CASCADE")
    carrier: Mapped[str] = mapped_column(String(64))
    tracking_number: Mapped[str] = mapped_column(String(64), unique=True)
    status: Mapped[str] = mapped_column(String(24), default="label_created")
    shipped_at: Mapped[datetime | None]
    delivered_at: Mapped[datetime | None]


class Invoice(Model):
    __tablename__ = "invoices"
    order_id: Mapped[int] = fk("orders.id", ondelete="CASCADE")
    number: Mapped[str] = mapped_column(String(32), unique=True)
    total: Mapped[Money]
    __table_args__ = (UniqueConstraint("order_id"),)


class ReturnRequest(Model):
    __tablename__ = "return_requests"
    order_id: Mapped[int] = fk("orders.id", ondelete="CASCADE")
    user_id: Mapped[int] = fk("users.id", ondelete="CASCADE")
    status: Mapped[str] = mapped_column(String(16), default="requested", index=True)
    reason: Mapped[str] = mapped_column(Text)
    inspection_notes: Mapped[str | None] = mapped_column(Text)
    decided_by: Mapped[int | None] = fk("users.id", ondelete="SET NULL", nullable=True)
    order_status_before: Mapped[str] = mapped_column(String(24), default="delivered")
    items: Mapped[list["ReturnItem"]] = relationship(cascade="all, delete-orphan", lazy="selectin")


class ReturnItem(Model):
    __tablename__ = "return_items"
    return_id: Mapped[int] = fk("return_requests.id", ondelete="CASCADE")
    order_item_id: Mapped[int] = fk("order_items.id", ondelete="CASCADE")
    quantity: Mapped[int]
    __table_args__ = (CheckConstraint("quantity > 0", name="quantity_positive"),)
