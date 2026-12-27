"""Persistent carts for guests (hashed bearer token) and customers. A cart never reserves stock."""
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import Conflict, Invalid, NotFound
from app.core.security import hash_token, new_token, now
from app.models import Cart, CartItem, Coupon, Product, ProductVariant, User
from app.services import app_settings, inventory, pricing

MAX_QUANTITY = 99


def _expiry():
    return now() + timedelta(days=settings.CART_TTL_DAYS)


def find(db: Session, user: User | None, token: str | None) -> Cart | None:
    if user:
        return db.scalar(select(Cart).where(Cart.user_id == user.id))
    if not token:
        return None
    return db.scalar(select(Cart).where(Cart.token_hash == hash_token(token), Cart.user_id.is_(None),
                                        Cart.expires_at > now()))


def get_or_create(db: Session, user: User | None, token: str | None) -> tuple[Cart, str | None]:
    cart = find(db, user, token)
    if cart:
        cart.expires_at = _expiry()
        return cart, None
    if not user and not app_settings.feature_enabled(db, "guest_cart"):
        raise Invalid("Please sign in to use the shopping cart.")
    fresh = None if user else new_token()
    cart = Cart(user_id=user.id if user else None, token_hash=hash_token(fresh) if fresh else None,
                expires_at=_expiry(), items=[])
    db.add(cart)
    db.flush()
    return cart, fresh


def resolve(db: Session, product_id: int, variant_id: int | None) -> tuple[Product, ProductVariant | None]:
    product = db.get(Product, product_id)
    if not product or product.status != "active" or product.deleted_at:
        raise NotFound("This product is not available.")
    active = [v for v in product.variants if v.is_active]
    if active and variant_id is None:
        raise Invalid("Please choose a product variant.", code="variant_required")
    variant = None
    if variant_id is not None:
        variant = next((v for v in active if v.id == variant_id), None)
        if variant is None:
            raise NotFound("This product variant is not available.")
    return product, variant


def _check_stock(db: Session, product_id: int, variant_id: int | None, quantity: int) -> None:
    available = inventory.for_item(db, product_id, variant_id).available
    if quantity > available:
        raise Conflict(f"Only {max(available, 0)} units are available.", code="insufficient_stock")


def add_item(db: Session, cart: Cart, product_id: int, variant_id: int | None, quantity: int) -> None:
    resolve(db, product_id, variant_id)
    item = next((i for i in cart.items if i.product_id == product_id and i.variant_id == variant_id), None)
    total = quantity + (item.quantity if item else 0)
    if total > MAX_QUANTITY:
        raise Invalid(f"The maximum quantity per item is {MAX_QUANTITY}.")
    _check_stock(db, product_id, variant_id, total)
    if item:
        item.quantity = total
    else:
        cart.items.append(CartItem(product_id=product_id, variant_id=variant_id, quantity=quantity))
    db.flush()


def _own_item(cart: Cart | None, item_id: int) -> CartItem:
    item = next((i for i in (cart.items if cart else []) if i.id == item_id), None)
    if item is None:
        raise NotFound("Cart item was not found.")
    return item


def update_item(db: Session, cart: Cart | None, item_id: int, quantity: int) -> None:
    item = _own_item(cart, item_id)
    _check_stock(db, item.product_id, item.variant_id, quantity)
    item.quantity = quantity


def remove_item(db: Session, cart: Cart | None, item_id: int) -> None:
    cart_item = _own_item(cart, item_id)
    cart.items.remove(cart_item)


def lines(db: Session, cart: Cart | None) -> tuple[list[pricing.Line], list[str]]:
    result, warnings = [], []
    if not cart:
        return result, warnings
    promotions = pricing.active_promotions(db)
    for item in cart.items:
        try:
            product, variant = resolve(db, item.product_id, item.variant_id)
        except (NotFound, Invalid):
            warnings.append(f"An item in your cart is no longer available (item {item.id}).")
            continue
        result.append(pricing.Line(product=product, variant=variant, quantity=item.quantity, item_id=item.id,
                                   unit_price=pricing.unit_price(product, variant, promotions),
                                   tax_rate=pricing.tax_rate(db, product)))
    return result, warnings


def apply_coupon(db: Session, cart: Cart, code: str, user: User | None) -> None:
    coupon = db.scalar(select(Coupon).where(func.upper(Coupon.code) == code.strip().upper()))
    if coupon is None:
        raise NotFound("Coupon code was not found.")
    items, _ = lines(db, cart)
    if not items:
        raise Invalid("Add items before applying a coupon.")
    pricing.coupon_discount(db, coupon, items, user.id if user else None)
    cart.coupon_id = coupon.id


def view(db: Session, cart: Cart | None, user: User | None, shipping_method: str = "standard") -> dict:
    items, warnings = lines(db, cart)
    coupon = db.get(Coupon, cart.coupon_id) if cart and cart.coupon_id else None
    q = pricing.quote(db, items, coupon, user.id if user else None, shipping_method)
    out = []
    for line in q.lines:
        available = inventory.for_item(db, line.product.id, line.variant.id if line.variant else None).available
        out.append({"id": line.item_id, "product_id": line.product.id, "slug": line.product.slug,
                    "variant_id": line.variant.id if line.variant else None, "name": line.product.name,
                    "variant_name": line.variant.name if line.variant else None, "quantity": line.quantity,
                    "unit_price": str(line.unit_price), "line_subtotal": str(line.gross),
                    "discount": str(line.discount), "tax": str(line.tax), "available": available,
                    "image_url": line.product.images[0].url if line.product.images else None})
    shipping = app_settings.get(db, "shipping")
    return {"items": out, "warnings": warnings, "currency": settings.PAYMENT_CURRENCY,
            "subtotal": str(q.subtotal), "discount": str(q.discount), "tax": str(q.tax),
            "shipping": str(q.shipping), "total": str(q.total), "shipping_method": shipping_method,
            "shipping_methods": shipping["methods"], "coupon_code": coupon.code if coupon else None,
            "coupon_error": q.coupon_error}


def merge_guest_cart(db: Session, user: User, token: str | None) -> None:
    """Moves guest items into the customer's cart, capping quantities to available stock."""
    guest = find(db, None, token)
    if not guest:
        return
    target, _ = get_or_create(db, user, None)
    for item in list(guest.items):
        try:
            available = inventory.for_item(db, item.product_id, item.variant_id).available
        except NotFound:
            continue
        same = next((i for i in target.items
                     if i.product_id == item.product_id and i.variant_id == item.variant_id), None)
        quantity = min(item.quantity + (same.quantity if same else 0), available, MAX_QUANTITY)
        if quantity <= 0:
            continue
        if same:
            same.quantity = quantity
        else:
            target.items.append(CartItem(product_id=item.product_id, variant_id=item.variant_id, quantity=quantity))
    target.coupon_id = target.coupon_id or guest.coupon_id
    db.delete(guest)
    db.flush()
