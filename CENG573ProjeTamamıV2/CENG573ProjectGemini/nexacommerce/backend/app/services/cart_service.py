from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.config import settings
from app.core.exceptions import AppException, InventoryConflictError, NotFoundError
from app.models.admin import ApplicationSetting
from app.models.catalog import Product, ProductVariant
from app.models.iam import User
from app.models.shopping import Cart, CartItem, Coupon
from app.schemas.shopping import CartItemAddRequest, CartItemResponse, CartResponse
from app.services.discount_service import validate_and_calculate_coupon_discount
from app.services.inventory_service import get_inventory_record


def _get_commerce_rates(db: Session) -> tuple[Decimal, Decimal, Decimal, Decimal]:
    """Return (default_tax_rate, free_shipping_threshold, standard_rate, express_rate)."""
    tax_rate = settings.DEFAULT_TAX_RATE
    free_thresh = settings.FREE_SHIPPING_THRESHOLD
    std_rate = settings.STANDARD_SHIPPING_RATE
    exp_rate = settings.EXPRESS_SHIPPING_RATE

    tax_setting = db.scalar(select(ApplicationSetting).where(ApplicationSetting.key == "tax_config"))
    if tax_setting and isinstance(tax_setting.value_json, dict):
        if "default_tax_rate" in tax_setting.value_json:
            tax_rate = Decimal(str(tax_setting.value_json["default_tax_rate"]))

    ship_setting = db.scalar(select(ApplicationSetting).where(ApplicationSetting.key == "shipping_config"))
    if ship_setting and isinstance(ship_setting.value_json, dict):
        cfg = ship_setting.value_json
        if "free_shipping_threshold" in cfg:
            free_thresh = Decimal(str(cfg["free_shipping_threshold"]))
        if "standard_rate" in cfg:
            std_rate = Decimal(str(cfg["standard_rate"]))
        if "express_rate" in cfg:
            exp_rate = Decimal(str(cfg["express_rate"]))

    return tax_rate, free_thresh, std_rate, exp_rate


def calculate_shipping_cost(
    db: Session, subtotal_after_discount: Decimal, shipping_method: str, has_items: bool
) -> Decimal:
    if not has_items:
        return Decimal("0.00")
    _, free_thresh, std_rate, exp_rate = _get_commerce_rates(db)
    if shipping_method == "express":
        return exp_rate.quantize(Decimal("0.01"))
    if subtotal_after_discount >= free_thresh:
        return Decimal("0.00")
    return std_rate.quantize(Decimal("0.01"))


def resolve_or_create_cart(
    db: Session,
    user: User | None,
    guest_token: str | None,
) -> Cart:
    now = datetime.now(timezone.utc)
    stmt_opts = (
        selectinload(Cart.items).selectinload(CartItem.product).selectinload(Product.images),
        selectinload(Cart.items).selectinload(CartItem.product).selectinload(Product.category_links),
        selectinload(Cart.items).selectinload(CartItem.variant),
        selectinload(Cart.coupon),
    )

    cart: Cart | None = None
    if user is not None:
        cart = db.scalar(
            select(Cart).options(*stmt_opts).where(Cart.user_id == user.id, Cart.status == "active")
        )
        if cart is None:
            cart = Cart(
                user_id=user.id,
                guest_token=None,
                status="active",
                currency=settings.DEFAULT_CURRENCY,
                expires_at=now + timedelta(days=30),
            )
            db.add(cart)
            db.flush()
            db.refresh(cart)
    else:
        if guest_token:
            cart = db.scalar(
                select(Cart).options(*stmt_opts).where(Cart.guest_token == guest_token, Cart.status == "active")
            )
        if cart is None:
            new_token = guest_token or f"gst_{uuid.uuid4().hex}"
            cart = Cart(
                user_id=None,
                guest_token=new_token,
                status="active",
                currency=settings.DEFAULT_CURRENCY,
                expires_at=now + timedelta(days=7),
            )
            db.add(cart)
            db.flush()
            db.refresh(cart)

    return cart


def _compute_unit_price(product: Product, variant: ProductVariant | None) -> Decimal:
    if variant is not None:
        if variant.regular_price_override is not None:
            return Decimal(variant.regular_price_override).quantize(Decimal("0.01"))
        return (product.effective_price + Decimal(variant.price_adjustment)).quantize(Decimal("0.01"))
    return product.effective_price.quantize(Decimal("0.01"))


def build_cart_response(db: Session, cart: Cart, user: User | None = None) -> CartResponse:
    default_tax_rate, _, _, _ = _get_commerce_rates(db)
    items_out: list[CartItemResponse] = []
    line_meta_for_coupon: list[dict[str, object]] = []
    subtotal = Decimal("0.00")
    has_stock_issues = False

    for ci in cart.items:
        product = ci.product
        if product is None:
            continue
        variant = ci.variant
        unit_price = _compute_unit_price(product, variant)
        ci.unit_price_snapshot = unit_price
        line_sub = (unit_price * ci.quantity).quantize(Decimal("0.01"))

        inv = get_inventory_record(db, product.id, ci.variant_id)
        avail = inv.available_stock if inv else 0
        is_avail = product.status == "active" and product.deleted_at is None and avail >= ci.quantity
        if not is_avail:
            has_stock_issues = True

        img_url = product.images[0].url if product.images else None
        sku = variant.sku if variant else product.sku
        p_tax = Decimal(product.tax_rate) if product.tax_rate is not None else default_tax_rate

        items_out.append(
            CartItemResponse(
                id=ci.id,
                product_id=product.id,
                product_name=product.name,
                product_slug=product.slug,
                sku=sku,
                image_url=img_url,
                variant_id=ci.variant_id,
                variant_name=variant.name if variant else None,
                quantity=ci.quantity,
                unit_price=unit_price,
                line_subtotal=line_sub,
                tax_rate=p_tax,
                available_stock=avail,
                is_available=is_avail,
            )
        )
        cat_ids = {link.category_id for link in product.category_links}
        if product.primary_category_id is not None:
            cat_ids.add(product.primary_category_id)
        line_meta_for_coupon.append(
            {
                "product_id": product.id,
                "category_ids": cat_ids,
                "line_subtotal": line_sub,
                "tax_rate": p_tax,
            }
        )
        subtotal += line_sub

    discount_amount = Decimal("0.00")
    coupon_code: str | None = None
    coupon_desc: str | None = None

    if cart.coupon_id is not None and cart.coupon is not None and subtotal > Decimal("0.00"):
        try:
            discount_amount = validate_and_calculate_coupon_discount(
                db,
                coupon=cart.coupon,
                subtotal=subtotal,
                line_items=line_meta_for_coupon,
                user_id=user.id if user else None,
            )
            coupon_code = cart.coupon.code
            coupon_desc = cart.coupon.description or cart.coupon.name
        except AppException:
            # Automatically detach coupon if cart changes invalidate eligibility
            cart.coupon_id = None
            discount_amount = Decimal("0.00")
            db.flush()

    tax_amount = Decimal("0.00")
    if subtotal > Decimal("0.00"):
        discount_ratio = ( subtotal - discount_amount ) / subtotal
        for lm in line_meta_for_coupon:
            taxable_line = Decimal(str(lm["line_subtotal"])) * discount_ratio
            rate = Decimal(str(lm["tax_rate"]))
            tax_amount += (taxable_line * rate).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    discounted_sub = max(Decimal("0.00"), subtotal - discount_amount)
    shipping_amount = calculate_shipping_cost(db, discounted_sub, cart.shipping_method, len(items_out) > 0)
    total_amount = (discounted_sub + tax_amount + shipping_amount).quantize(Decimal("0.01"))

    return CartResponse(
        id=cart.id,
        guest_token=cart.guest_token,
        currency=cart.currency,
        shipping_method=cart.shipping_method,
        coupon_code=coupon_code,
        coupon_description=coupon_desc,
        items=items_out,
        item_count=sum(i.quantity for i in items_out),
        subtotal=subtotal,
        discount_amount=discount_amount,
        tax_amount=tax_amount,
        shipping_amount=shipping_amount,
        total_amount=total_amount,
        has_stock_issues=has_stock_issues,
    )


def get_cart(db: Session, user: User | None, guest_token: str | None) -> CartResponse:
    cart = resolve_or_create_cart(db, user, guest_token)
    resp = build_cart_response(db, cart, user)
    db.commit()
    return resp


def add_item_to_cart(
    db: Session,
    user: User | None,
    guest_token: str | None,
    payload: CartItemAddRequest,
) -> CartResponse:
    product = db.scalar(
        select(Product)
        .options(selectinload(Product.variants))
        .where(Product.id == payload.product_id, Product.deleted_at.is_(None), Product.status == "active")
    )
    if product is None:
        raise NotFoundError("Product is unavailable or does not exist.")

    variant: ProductVariant | None = None
    if payload.variant_id is not None:
        variant = db.scalar(
            select(ProductVariant).where(
                ProductVariant.id == payload.variant_id,
                ProductVariant.product_id == product.id,
                ProductVariant.is_active.is_(True),
            )
        )
        if variant is None:
            raise NotFoundError("Selected product variant is unavailable.")
    elif product.variants and any(v.is_active for v in product.variants):
        # Default to first active variant if caller omitted variant_id on a variant product
        variant = next(v for v in product.variants if v.is_active)

    resolved_variant_id = variant.id if variant else None
    inv = get_inventory_record(db, product.id, resolved_variant_id)
    avail = inv.available_stock if inv else 0

    cart = resolve_or_create_cart(db, user, guest_token)
    existing = next(
        (ci for ci in cart.items if ci.product_id == product.id and ci.variant_id == resolved_variant_id),
        None,
    )
    desired_qty = (existing.quantity if existing else 0) + payload.quantity
    if desired_qty > avail:
        raise InventoryConflictError(
            f"Only {avail} unit(s) currently available in stock.",
            details={"available_stock": avail, "requested": desired_qty},
        )

    unit_price = _compute_unit_price(product, variant)
    if existing is not None:
        existing.quantity = desired_qty
        existing.unit_price_snapshot = unit_price
    else:
        db.add(
            CartItem(
                cart_id=cart.id,
                product_id=product.id,
                variant_id=resolved_variant_id,
                quantity=payload.quantity,
                unit_price_snapshot=unit_price,
            )
        )
    db.flush()
    db.expire(cart, ["items"])
    cart = resolve_or_create_cart(db, user, cart.guest_token)
    resp = build_cart_response(db, cart, user)
    db.commit()
    return resp


def update_cart_item_quantity(
    db: Session,
    user: User | None,
    guest_token: str | None,
    item_id: int,
    quantity: int,
) -> CartResponse:
    cart = resolve_or_create_cart(db, user, guest_token)
    target = next((ci for ci in cart.items if ci.id == item_id), None)
    if target is None:
        raise NotFoundError("Cart item not found.")

    if quantity <= 0:
        db.delete(target)
    else:
        inv = get_inventory_record(db, target.product_id, target.variant_id)
        avail = inv.available_stock if inv else 0
        if quantity > avail:
            raise InventoryConflictError(
                f"Cannot set quantity to {quantity}; only {avail} unit(s) available.",
                details={"available_stock": avail},
            )
        target.quantity = quantity

    db.flush()
    db.expire(cart, ["items"])
    cart = resolve_or_create_cart(db, user, cart.guest_token)
    resp = build_cart_response(db, cart, user)
    db.commit()
    return resp


def remove_cart_item(
    db: Session,
    user: User | None,
    guest_token: str | None,
    item_id: int,
) -> CartResponse:
    return update_cart_item_quantity(db, user, guest_token, item_id, 0)


def apply_coupon_to_cart(
    db: Session,
    user: User | None,
    guest_token: str | None,
    code: str,
) -> CartResponse:
    cart = resolve_or_create_cart(db, user, guest_token)
    if not cart.items:
        raise AppException("Cannot apply a coupon to an empty shopping cart.", code="EMPTY_CART")

    code_norm = code.strip().upper()
    coupon = db.scalar(select(Coupon).where(Coupon.code == code_norm))
    if coupon is None:
        raise NotFoundError(f"Coupon code '{code_norm}' was not found.")

    temp_resp = build_cart_response(db, cart, user)
    line_meta = []
    for ci in cart.items:
        p = ci.product
        if not p:
            continue
        cat_ids = {link.category_id for link in p.category_links}
        if p.primary_category_id:
            cat_ids.add(p.primary_category_id)
        line_meta.append(
            {
                "product_id": p.id,
                "category_ids": cat_ids,
                "line_subtotal": (_compute_unit_price(p, ci.variant) * ci.quantity).quantize(Decimal("0.01")),
            }
        )

    validate_and_calculate_coupon_discount(
        db,
        coupon=coupon,
        subtotal=temp_resp.subtotal,
        line_items=line_meta,
        user_id=user.id if user else None,
    )

    cart.coupon_id = coupon.id
    db.flush()
    db.expire(cart, ["coupon"])
    cart = resolve_or_create_cart(db, user, cart.guest_token)
    resp = build_cart_response(db, cart, user)
    db.commit()
    return resp


def remove_coupon_from_cart(
    db: Session,
    user: User | None,
    guest_token: str | None,
) -> CartResponse:
    cart = resolve_or_create_cart(db, user, guest_token)
    cart.coupon_id = None
    db.flush()
    db.expire(cart, ["coupon"])
    cart = resolve_or_create_cart(db, user, cart.guest_token)
    resp = build_cart_response(db, cart, user)
    db.commit()
    return resp


def set_cart_shipping_method(
    db: Session,
    user: User | None,
    guest_token: str | None,
    shipping_method: str,
) -> CartResponse:
    cart = resolve_or_create_cart(db, user, guest_token)
    cart.shipping_method = shipping_method
    db.flush()
    resp = build_cart_response(db, cart, user)
    db.commit()
    return resp
