from datetime import timedelta
from decimal import Decimal
import secrets
from typing import Optional
from sqlalchemy.orm import Session
from app.core.config import get_settings
from app.core.deps import ensure_utc
from app.core.exceptions import AppError
from app.core.security import utc_now
from app.integrations.shipping_service import shipping_integration
from app.models.admin import ApplicationSetting
from app.models.catalog import Product, ProductVariant
from app.models.commerce import Cart, CartItem, Coupon, CouponUsage, Promotion
from app.models.iam import User
from app.schemas.commerce import CartItemAddRequest, CartItemOut, CartOut
from app.schemas.common import quantize_money
from app.services.catalog_service import get_product_available_stock


def _get_custom_shipping_free_threshold(db: Session) -> Optional[Decimal]:
    setting = db.query(ApplicationSetting).filter(ApplicationSetting.key == "shipping_config").first()
    if setting and "free_shipping_threshold" in setting.value_json:
        try:
            return Decimal(str(setting.value_json["free_shipping_threshold"]))
        except (ValueError, TypeError, ArithmeticError):
            return None
    return None


def _get_default_tax_rate(db: Session) -> Decimal:
    setting = db.query(ApplicationSetting).filter(ApplicationSetting.key == "tax_config").first()
    if setting and "default_tax_rate" in setting.value_json:
        try:
            return Decimal(str(setting.value_json["default_tax_rate"]))
        except (ValueError, TypeError, ArithmeticError) as exc:
            _ = exc
    return get_settings().DEFAULT_TAX_RATE


def get_or_create_cart(
    db: Session,
    *,
    user: Optional[User],
    guest_token: Optional[str],
) -> Cart:
    now = utc_now()
    if user is not None:
        cart = (
            db.query(Cart)
            .filter(Cart.user_id == user.id, Cart.status == "active")
            .order_by(Cart.id.desc())
            .first()
        )
        if cart is None:
            cart = Cart(
                user_id=user.id,
                status="active",
                shipping_method="standard",
                expires_at=now + timedelta(days=30),
            )
            db.add(cart)
            db.commit()
            db.refresh(cart)
        return cart

    cleaned_token = (guest_token or "").strip() or f"guest_{secrets.token_urlsafe(18)}"
    cart = (
        db.query(Cart)
        .filter(Cart.guest_token == cleaned_token, Cart.status == "active")
        .first()
    )
    if cart is not None:
        exp = ensure_utc(cart.expires_at)
        if exp is not None and exp < now:
            cart.status = "expired"
            db.flush()
            cart = None

    if cart is None:
        cart = Cart(
            user_id=None,
            guest_token=cleaned_token,
            status="active",
            shipping_method="standard",
            expires_at=now + timedelta(days=7),
        )
        db.add(cart)
        db.commit()
        db.refresh(cart)
    return cart


def validate_and_compute_coupon_discount(
    db: Session,
    *,
    coupon: Coupon,
    line_records: list[tuple[Product, CartItemOut]],
    subtotal: Decimal,
    user_id: Optional[int],
    raise_on_invalid: bool = False,
) -> Decimal:
    now = utc_now()

    def _fail(code: str, msg: str) -> Decimal:
        if raise_on_invalid:
            raise AppError(400, code, msg)
        return Decimal("0.00")

    if not coupon.is_active:
        return _fail("coupon_inactive", "This coupon is inactive.")

    starts_at = ensure_utc(coupon.starts_at)
    if starts_at is not None and starts_at > now:
        return _fail("coupon_not_started", "This coupon is not active yet.")

    expires_at = ensure_utc(coupon.expires_at)
    if expires_at is not None and expires_at < now:
        return _fail("coupon_expired", "This coupon has expired.")

    if coupon.usage_limit is not None and coupon.used_count >= coupon.usage_limit:
        return _fail("coupon_usage_exceeded", "This coupon has reached its maximum usage limit.")

    if user_id is not None:
        user_uses = (
            db.query(CouponUsage)
            .filter(CouponUsage.coupon_id == coupon.id, CouponUsage.user_id == user_id)
            .count()
        )
        if user_uses >= coupon.per_customer_limit:
            return _fail("coupon_customer_limit", "You have already used this coupon the maximum allowed times.")

    if subtotal < Decimal(str(coupon.min_order_amount)):
        return _fail(
            "coupon_min_order_not_met",
            f"Minimum order subtotal of {quantize_money(coupon.min_order_amount)} is required for this coupon.",
        )

    eligible_subtotal = Decimal("0.00")
    for prod, item_out in line_records:
        if coupon.applicable_product_id is not None and prod.id != coupon.applicable_product_id:
            continue
        if coupon.applicable_category_id is not None:
            prod_cat_ids = {c.id for c in prod.categories}
            if prod.primary_category_id:
                prod_cat_ids.add(prod.primary_category_id)
            if coupon.applicable_category_id not in prod_cat_ids:
                continue
        eligible_subtotal += item_out.line_subtotal

    if eligible_subtotal <= Decimal("0.00"):
        return _fail("coupon_not_applicable", "No items in your cart qualify for this coupon.")

    if coupon.discount_type == "percentage":
        discount = (eligible_subtotal * Decimal(str(coupon.discount_value)) / Decimal("100")).quantize(
            Decimal("0.01")
        )
    else:
        discount = quantize_money(coupon.discount_value)

    if coupon.max_discount_amount is not None:
        discount = min(discount, quantize_money(coupon.max_discount_amount))

    return min(discount, eligible_subtotal)


def _compute_active_promotion_discount(
    db: Session,
    line_records: list[tuple[Product, CartItemOut]],
) -> Decimal:
    now = utc_now()
    promos = db.query(Promotion).filter(Promotion.is_active.is_(True)).all()
    best_promo = Decimal("0.00")
    for promo in promos:
        s_at = ensure_utc(promo.starts_at)
        e_at = ensure_utc(promo.ends_at)
        if s_at and s_at > now:
            continue
        if e_at and e_at < now:
            continue
        eligible = Decimal("0.00")
        for prod, line in line_records:
            if promo.category_id is not None:
                cids = {c.id for c in prod.categories}
                if prod.primary_category_id:
                    cids.add(prod.primary_category_id)
                if promo.category_id not in cids:
                    continue
            eligible += line.line_subtotal
        if eligible <= Decimal("0.00"):
            continue
        if promo.discount_type == "percentage":
            val = (eligible * Decimal(str(promo.discount_value)) / Decimal("100")).quantize(Decimal("0.01"))
        else:
            val = min(quantize_money(promo.discount_value), eligible)
        if val > best_promo:
            best_promo = val
    return best_promo


def serialize_cart(db: Session, cart: Cart) -> CartOut:
    settings = get_settings()
    fallback_tax = _get_default_tax_rate(db)
    items_out: list[CartItemOut] = []
    line_records: list[tuple[Product, CartItemOut]] = []
    subtotal = Decimal("0.00")
    total_qty = 0

    for ci in cart.items:
        prod = db.query(Product).filter(Product.id == ci.product_id).first()
        if prod is None or prod.deleted_at is not None or prod.status != "active":
            continue
        variant: Optional[ProductVariant] = None
        if ci.variant_id is not None:
            variant = (
                db.query(ProductVariant)
                .filter(ProductVariant.id == ci.variant_id, ProductVariant.product_id == prod.id)
                .first()
            )
        unit_price = (
            quantize_money(variant.price_override)
            if (variant is not None and variant.price_override is not None)
            else quantize_money(prod.effective_price)
        )
        avail = get_product_available_stock(db, prod.id, variant.id if variant else None)
        line_sub = quantize_money(unit_price * ci.quantity)
        sorted_imgs = sorted(prod.images, key=lambda im: (not im.is_primary, im.sort_order, im.id))
        img_url = sorted_imgs[0].url if sorted_imgs else None

        item_out = CartItemOut(
            id=ci.id,
            product_id=prod.id,
            variant_id=variant.id if variant else None,
            sku=variant.sku if variant else prod.sku,
            product_name=prod.name,
            product_slug=prod.slug,
            variant_name=f"{variant.option_name}: {variant.option_value}" if variant else None,
            image_url=img_url,
            unit_price=unit_price,
            tax_rate=prod.tax_rate if prod.tax_rate is not None else fallback_tax,
            quantity=ci.quantity,
            available_stock=avail,
            line_subtotal=line_sub,
        )
        items_out.append(item_out)
        line_records.append((prod, item_out))
        subtotal += line_sub
        total_qty += ci.quantity

    discount = Decimal("0.00")
    coupon_code: Optional[str] = None
    if cart.coupon is not None and subtotal > Decimal("0.00"):
        discount = validate_and_compute_coupon_discount(
            db,
            coupon=cart.coupon,
            line_records=line_records,
            subtotal=subtotal,
            user_id=cart.user_id,
            raise_on_invalid=False,
        )
        if discount > Decimal("0.00"):
            coupon_code = cart.coupon.code
    elif subtotal > Decimal("0.00"):
        discount = _compute_active_promotion_discount(db, line_records)

    discounted_subtotal = max(Decimal("0.00"), subtotal - discount)

    # Proportional per-line tax calculation
    tax_amount = Decimal("0.00")
    if subtotal > Decimal("0.00") and discounted_subtotal > Decimal("0.00"):
        ratio = discounted_subtotal / subtotal
        for _, line in line_records:
            taxable_line = line.line_subtotal * ratio
            tax_amount += taxable_line * Decimal(str(line.tax_rate))
        tax_amount = quantize_money(tax_amount)

    shipping_amount = (
        shipping_integration.calculate_shipping_cost(
            shipping_method=cart.shipping_method,
            discounted_subtotal=discounted_subtotal,
            custom_free_threshold=_get_custom_shipping_free_threshold(db),
        )
        if items_out
        else Decimal("0.00")
    )

    total_amount = quantize_money(discounted_subtotal + tax_amount + shipping_amount)
    return CartOut(
        id=cart.id,
        user_id=cart.user_id,
        guest_token=cart.guest_token,
        coupon_code=coupon_code,
        shipping_method=cart.shipping_method,
        currency=settings.DEFAULT_CURRENCY,
        items=items_out,
        item_count=total_qty,
        subtotal_amount=quantize_money(subtotal),
        discount_amount=quantize_money(discount),
        tax_amount=tax_amount,
        shipping_amount=shipping_amount,
        total_amount=total_amount,
    )


def add_item_to_cart(
    db: Session,
    cart: Cart,
    payload: CartItemAddRequest,
) -> CartOut:
    product = (
        db.query(Product)
        .filter(Product.id == payload.product_id, Product.deleted_at.is_(None))
        .first()
    )
    if product is None or product.status != "active":
        raise AppError(404, "product_unavailable", "Requested product is not available.")

    if payload.variant_id is not None:
        variant = (
            db.query(ProductVariant)
            .filter(
                ProductVariant.id == payload.variant_id,
                ProductVariant.product_id == product.id,
                ProductVariant.is_active.is_(True),
            )
            .first()
        )
        if variant is None:
            raise AppError(404, "variant_not_found", "Requested product variant was not found.")

    existing = (
        db.query(CartItem)
        .filter(
            CartItem.cart_id == cart.id,
            CartItem.product_id == product.id,
            CartItem.variant_id == payload.variant_id,
        )
        .first()
    )
    desired_qty = (existing.quantity if existing else 0) + payload.quantity
    avail = get_product_available_stock(db, product.id, payload.variant_id)
    if desired_qty > avail:
        raise AppError(
            409,
            "insufficient_stock",
            f"Only {avail} unit(s) available in stock for '{product.name}'.",
        )

    if existing is not None:
        existing.quantity = desired_qty
    else:
        db.add(
            CartItem(
                cart_id=cart.id,
                product_id=product.id,
                variant_id=payload.variant_id,
                quantity=payload.quantity,
            )
        )
    db.commit()
    db.refresh(cart)
    return serialize_cart(db, cart)


def update_cart_item_quantity(
    db: Session,
    cart: Cart,
    item_id: int,
    quantity: int,
) -> CartOut:
    item = (
        db.query(CartItem)
        .filter(CartItem.id == item_id, CartItem.cart_id == cart.id)
        .first()
    )
    if item is None:
        raise AppError(404, "cart_item_not_found", "Shopping cart item not found.")

    if quantity <= 0:
        db.delete(item)
        db.commit()
        db.refresh(cart)
        return serialize_cart(db, cart)

    avail = get_product_available_stock(db, item.product_id, item.variant_id)
    if quantity > avail:
        raise AppError(409, "insufficient_stock", f"Only {avail} unit(s) available in stock.")

    item.quantity = quantity
    db.commit()
    db.refresh(cart)
    return serialize_cart(db, cart)


def remove_cart_item(db: Session, cart: Cart, item_id: int) -> CartOut:
    item = (
        db.query(CartItem)
        .filter(CartItem.id == item_id, CartItem.cart_id == cart.id)
        .first()
    )
    if item is None:
        raise AppError(404, "cart_item_not_found", "Shopping cart item not found.")
    db.delete(item)
    db.commit()
    db.refresh(cart)
    return serialize_cart(db, cart)


def apply_coupon_to_cart(db: Session, cart: Cart, code: str) -> CartOut:
    normalized = code.strip().upper()
    coupon = db.query(Coupon).filter(Coupon.code == normalized).first()
    if coupon is None:
        raise AppError(404, "coupon_not_found", f"Coupon code '{normalized}' was not found.")

    current = serialize_cart(db, cart)
    if not current.items:
        raise AppError(400, "empty_cart", "Cannot apply a coupon to an empty shopping cart.")

    line_records: list[tuple[Product, CartItemOut]] = []
    for item_out in current.items:
        prod = db.query(Product).filter(Product.id == item_out.product_id).first()
        if prod:
            line_records.append((prod, item_out))

    validate_and_compute_coupon_discount(
        db,
        coupon=coupon,
        line_records=line_records,
        subtotal=current.subtotal_amount,
        user_id=cart.user_id,
        raise_on_invalid=True,
    )
    cart.coupon_id = coupon.id
    db.commit()
    db.refresh(cart)
    return serialize_cart(db, cart)


def remove_coupon_from_cart(db: Session, cart: Cart) -> CartOut:
    cart.coupon_id = None
    db.commit()
    db.refresh(cart)
    return serialize_cart(db, cart)


def merge_guest_cart_into_user(db: Session, *, user: User, guest_token: str) -> Cart:
    cleaned = (guest_token or "").strip()
    user_cart = get_or_create_cart(db, user=user, guest_token=None)
    if not cleaned:
        return user_cart

    guest_cart = (
        db.query(Cart)
        .filter(Cart.guest_token == cleaned, Cart.status == "active", Cart.user_id.is_(None))
        .first()
    )
    if guest_cart is None or not guest_cart.items:
        return user_cart

    for g_item in list(guest_cart.items):
        avail = get_product_available_stock(db, g_item.product_id, g_item.variant_id)
        if avail <= 0:
            continue
        existing = (
            db.query(CartItem)
            .filter(
                CartItem.cart_id == user_cart.id,
                CartItem.product_id == g_item.product_id,
                CartItem.variant_id == g_item.variant_id,
            )
            .first()
        )
        if existing is not None:
            existing.quantity = min(avail, existing.quantity + g_item.quantity)
        else:
            db.add(
                CartItem(
                    cart_id=user_cart.id,
                    product_id=g_item.product_id,
                    variant_id=g_item.variant_id,
                    quantity=min(avail, g_item.quantity),
                )
            )

    if user_cart.coupon_id is None and guest_cart.coupon_id is not None:
        user_cart.coupon_id = guest_cart.coupon_id

    guest_cart.status = "merged"
    db.flush()
    db.refresh(user_cart)
    return user_cart
