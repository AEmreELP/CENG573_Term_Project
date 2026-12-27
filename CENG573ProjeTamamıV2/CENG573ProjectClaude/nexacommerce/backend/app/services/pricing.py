"""Authoritative price, discount, tax and shipping calculation.

Rules:
1. Unit price = (discount_price or price) + variant delta, then the best active promotion (not stacked).
2. A coupon applies to eligible lines only; it is capped by max_discount_amount and the eligible subtotal.
3. The discount is allocated across eligible lines in proportion (last line absorbs the rounding cent).
4. Tax is computed per line on the discounted amount; shipping is not taxed.
"""
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import Invalid
from app.core.security import now
from app.integrations.shipping import get_provider
from app.models import Coupon, CouponUsage, Product, ProductVariant, Promotion
from app.services import app_settings

CENT = Decimal("0.01")
ZERO = Decimal("0.00")


def money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


@dataclass
class Line:
    product: Product
    variant: ProductVariant | None
    quantity: int
    unit_price: Decimal
    tax_rate: Decimal
    item_id: int | None = None
    discount: Decimal = ZERO
    tax: Decimal = ZERO

    @property
    def gross(self) -> Decimal:
        return money(self.unit_price * self.quantity)

    @property
    def total(self) -> Decimal:
        return self.gross - self.discount + self.tax


@dataclass
class Quote:
    lines: list[Line]
    subtotal: Decimal = ZERO
    discount: Decimal = ZERO
    tax: Decimal = ZERO
    shipping: Decimal = ZERO
    total: Decimal = ZERO
    shipping_method: str = "standard"
    coupon: Coupon | None = None
    coupon_error: str | None = None
    warnings: list[str] = field(default_factory=list)


def active_promotions(db: Session) -> list[Promotion]:
    moment = now()
    return list(db.scalars(select(Promotion).where(
        Promotion.is_active, or_(Promotion.starts_at.is_(None), Promotion.starts_at <= moment),
        or_(Promotion.ends_at.is_(None), Promotion.ends_at > moment))))


def unit_price(product: Product, variant: ProductVariant | None, promotions: list[Promotion]) -> Decimal:
    base = product.discount_price if product.discount_price is not None else product.price
    base += variant.price_delta if variant else ZERO
    category_ids = {c.id for c in product.categories}
    best = max((p.percent for p in promotions if p.category_id is None or p.category_id in category_ids), default=0)
    return max(money(base * (Decimal(100) - best) / 100), ZERO)


def tax_rate(db: Session, product: Product) -> Decimal:
    if product.tax_rate is not None:
        return product.tax_rate
    return Decimal(app_settings.get(db, "tax")["default_rate"])


def _eligible(coupon: Coupon, line: Line) -> bool:
    if not coupon.product_ids and not coupon.category_ids:
        return True
    return line.product.id in coupon.product_ids or any(c.id in coupon.category_ids for c in line.product.categories)


def coupon_discount(db: Session, coupon: Coupon, lines: list[Line], user_id: int | None) -> Decimal:
    """Returns the discount or raises Invalid with the reason the coupon is not eligible."""
    def refuse(message: str):
        raise Invalid(message, code="coupon_not_eligible")

    moment = now()
    if not coupon.is_active:
        refuse("This coupon is not active.")
    if coupon.starts_at and coupon.starts_at > moment:
        refuse("This coupon is not valid yet.")
    if coupon.expires_at and coupon.expires_at <= moment:
        refuse("This coupon has expired.")
    used = select(func.count()).select_from(CouponUsage).where(CouponUsage.coupon_id == coupon.id,
                                                              CouponUsage.released.is_(False))
    if coupon.usage_limit is not None and db.scalar(used) >= coupon.usage_limit:
        refuse("This coupon has reached its usage limit.")
    if user_id and coupon.per_customer_limit is not None \
            and db.scalar(used.where(CouponUsage.user_id == user_id)) >= coupon.per_customer_limit:
        refuse("You have already used this coupon.")
    subtotal = sum((l.gross for l in lines), ZERO)
    if subtotal < coupon.min_order_amount:
        refuse(f"The minimum order amount is {coupon.min_order_amount}.")
    eligible = sum((l.gross for l in lines if _eligible(coupon, l)), ZERO)
    if eligible <= 0:
        refuse("No item in the cart is eligible for this coupon.")
    value = money(eligible * coupon.value / 100) if coupon.kind == "percent" else coupon.value
    if coupon.max_discount_amount is not None:
        value = min(value, coupon.max_discount_amount)
    return min(value, eligible)


def quote(db: Session, lines: list[Line], coupon: Coupon | None, user_id: int | None,
          shipping_method: str = "standard", strict_coupon: bool = False) -> Quote:
    result = Quote(lines=lines, shipping_method=shipping_method)
    result.subtotal = sum((l.gross for l in lines), ZERO)
    if coupon and lines:
        try:
            amount = coupon_discount(db, coupon, lines, user_id)
        except Invalid as exc:
            if strict_coupon:
                raise
            result.coupon_error = exc.message
        else:
            result.coupon = coupon
            targets = [l for l in lines if _eligible(coupon, l)]
            base = sum((l.gross for l in targets), ZERO)
            remaining = amount
            for index, line in enumerate(targets):
                share = remaining if index == len(targets) - 1 else money(amount * line.gross / base)
                line.discount = min(share, remaining, line.gross)
                remaining -= line.discount
    for line in lines:
        line.tax = money((line.gross - line.discount) * line.tax_rate)
    result.discount = sum((l.discount for l in lines), ZERO)
    result.tax = sum((l.tax for l in lines), ZERO)
    shipping = app_settings.get(db, "shipping")
    method = shipping["methods"].get(shipping_method)
    if method is None:
        raise Invalid("Unknown shipping method.")
    if lines:
        result.shipping = get_provider().quote(method, result.subtotal - result.discount,
                                               Decimal(shipping["free_threshold"]), shipping_method)
    result.total = result.subtotal - result.discount + result.tax + result.shipping
    return result
