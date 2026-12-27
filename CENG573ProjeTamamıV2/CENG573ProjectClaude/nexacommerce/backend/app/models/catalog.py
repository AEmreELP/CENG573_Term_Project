from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, Column, ForeignKey, Index, Numeric, String, Table, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, Model, Money, fk

product_categories = Table(
    "product_categories", Base.metadata,
    Column("product_id", ForeignKey("products.id", ondelete="CASCADE"), primary_key=True),
    Column("category_id", ForeignKey("categories.id", ondelete="CASCADE"), primary_key=True, index=True),
)


class Category(Model):
    __tablename__ = "categories"
    name: Mapped[str] = mapped_column(String(100), unique=True)
    slug: Mapped[str] = mapped_column(String(120), unique=True)
    description: Mapped[str] = mapped_column(Text, default="")
    is_active: Mapped[bool] = mapped_column(default=True)


class Product(Model):
    __tablename__ = "products"
    sku: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(200), index=True)
    slug: Mapped[str] = mapped_column(String(220), unique=True)
    short_description: Mapped[str] = mapped_column(String(300), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    brand: Mapped[str] = mapped_column(String(100), default="", index=True)
    price: Mapped[Money] = mapped_column(index=True)
    discount_price: Mapped[Decimal | None]
    tax_rate: Mapped[Decimal | None] = mapped_column(Numeric(5, 4))
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    status: Mapped[str] = mapped_column(String(16), default="active", index=True)  # draft|active|inactive
    is_featured: Mapped[bool] = mapped_column(default=False)
    rating_avg: Mapped[Decimal] = mapped_column(Numeric(3, 2), default=0)
    review_count: Mapped[int] = mapped_column(default=0)
    sales_count: Mapped[int] = mapped_column(default=0)
    deleted_at: Mapped[datetime | None]
    categories: Mapped[list[Category]] = relationship(secondary=product_categories, lazy="selectin")
    images: Mapped[list["ProductImage"]] = relationship(
        order_by="ProductImage.position", cascade="all, delete-orphan", lazy="selectin")
    variants: Mapped[list["ProductVariant"]] = relationship(
        order_by="ProductVariant.id", cascade="all, delete-orphan", lazy="selectin")
    attributes: Mapped[list["ProductAttribute"]] = relationship(
        order_by="ProductAttribute.id", cascade="all, delete-orphan", lazy="selectin")

    __table_args__ = (
        CheckConstraint("price >= 0", name="price_positive"),
        CheckConstraint("discount_price IS NULL OR (discount_price >= 0 AND discount_price < price)",
                        name="discount_below_price"),
    )


class ProductImage(Model):
    __tablename__ = "product_images"
    product_id: Mapped[int] = fk("products.id", ondelete="CASCADE")
    file_id: Mapped[int | None] = fk("uploaded_files.id", ondelete="CASCADE", nullable=True)
    url: Mapped[str] = mapped_column(String(500))
    alt_text: Mapped[str] = mapped_column(String(200), default="")
    position: Mapped[int] = mapped_column(default=0)


class ProductVariant(Model):
    __tablename__ = "product_variants"
    product_id: Mapped[int] = fk("products.id", ondelete="CASCADE")
    sku: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    price_delta: Mapped[Money]
    is_active: Mapped[bool] = mapped_column(default=True)


class ProductAttribute(Model):
    __tablename__ = "product_attributes"
    product_id: Mapped[int] = fk("products.id", ondelete="CASCADE")
    name: Mapped[str] = mapped_column(String(80))
    value: Mapped[str] = mapped_column(String(200))
    __table_args__ = (UniqueConstraint("product_id", "name"),)


class Inventory(Model):
    """on_hand includes reserved units. available = on_hand - reserved."""
    __tablename__ = "inventory"
    product_id: Mapped[int] = fk("products.id", ondelete="CASCADE")
    variant_id: Mapped[int | None] = fk("product_variants.id", ondelete="CASCADE", nullable=True)
    on_hand: Mapped[int] = mapped_column(default=0)
    reserved: Mapped[int] = mapped_column(default=0)
    sold: Mapped[int] = mapped_column(default=0)
    low_stock_threshold: Mapped[int] = mapped_column(default=5)

    __table_args__ = (
        CheckConstraint("on_hand >= 0 AND reserved >= 0 AND reserved <= on_hand", name="stock_valid"),
        Index("uq_inventory_product_base", "product_id", unique=True, postgresql_where=text("variant_id IS NULL")),
        Index("uq_inventory_variant", "variant_id", unique=True, postgresql_where=text("variant_id IS NOT NULL")),
    )

    @property
    def available(self) -> int:
        return self.on_hand - self.reserved


class InventoryMovement(Model):
    __tablename__ = "inventory_movements"
    inventory_id: Mapped[int] = fk("inventory.id", ondelete="CASCADE")
    kind: Mapped[str] = mapped_column(String(24))  # replenish|adjust|reserve|release|sale|restore|import
    quantity: Mapped[int]
    order_id: Mapped[int | None] = fk("orders.id", ondelete="SET NULL", nullable=True)
    actor_id: Mapped[int | None] = fk("users.id", ondelete="SET NULL", nullable=True)
    note: Mapped[str] = mapped_column(String(255), default="")


class ProductReview(Model):
    __tablename__ = "product_reviews"
    product_id: Mapped[int] = fk("products.id", ondelete="CASCADE")
    user_id: Mapped[int] = fk("users.id", ondelete="CASCADE")
    rating: Mapped[int]
    title: Mapped[str] = mapped_column(String(150))
    content: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), default="pending", index=True)  # pending|approved|rejected
    verified_purchase: Mapped[bool] = mapped_column(default=False)
    __table_args__ = (
        UniqueConstraint("product_id", "user_id"),
        CheckConstraint("rating BETWEEN 1 AND 5", name="rating_range"),
    )
