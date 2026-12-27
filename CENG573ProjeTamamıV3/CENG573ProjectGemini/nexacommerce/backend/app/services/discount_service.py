from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppException, ConflictError, NotFoundError
from app.models.iam import User
from app.models.shopping import Coupon, CouponUsage, Promotion
from app.schemas.shopping import (
    CouponCreateRequest,
    CouponResponse,
    CouponUpdateRequest,
    PromotionCreateRequest,
    PromotionResponse,
)
from app.services.audit_service import record_audit_event
from app.services.catalog_service import slugify


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def validate_and_calculate_coupon_discount(
    db: Session,
    *,
    coupon: Coupon,
    subtotal: Decimal,
    line_items: list[dict[str, object]],
    user_id: int | None = None,
) -> Decimal:
    now = datetime.now(timezone.utc)
    if not coupon.is_active:
        raise AppException("This coupon code is inactive.", code="COUPON_INACTIVE")

    starts = _aware(coupon.starts_at)
    if starts and starts > now:
        raise AppException("This coupon is not yet active.", code="COUPON_NOT_STARTED")

    expires = _aware(coupon.expires_at)
    if expires and expires < now:
        raise AppException("This coupon has expired.", code="COUPON_EXPIRED")

    if subtotal < Decimal(coupon.min_order_amount):
        raise AppException(
            f"Coupon requires a minimum order subtotal of {coupon.min_order_amount} {coupon.currency}.",
            code="COUPON_MIN_ORDER_NOT_MET",
        )

    if coupon.usage_limit is not None and coupon.usage_count >= coupon.usage_limit:
        raise AppException("This coupon has reached its maximum redemption limit.", code="COUPON_USAGE_LIMIT_REACHED")

    if user_id is not None:
        user_uses = int(
            db.scalar(
                select(func.count(CouponUsage.id)).where(
                    CouponUsage.coupon_id == coupon.id,
                    CouponUsage.user_id == user_id,
                )
            )
            or 0
        )
        if user_uses >= coupon.per_customer_limit:
            raise AppException(
                "You have already used this coupon the maximum number of times.",
                code="COUPON_CUSTOMER_LIMIT_REACHED",
            )

    eligible_subtotal = Decimal("0.00")
    for item in line_items:
        p_id = int(item["product_id"])  # type: ignore[arg-type]
        cat_ids: set[int] = item.get("category_ids", set())  # type: ignore[assignment]
        line_sub = Decimal(str(item["line_subtotal"]))

        if coupon.applicable_product_id is not None and p_id != coupon.applicable_product_id:
            continue
        if coupon.applicable_category_id is not None and coupon.applicable_category_id not in cat_ids:
            continue
        eligible_subtotal += line_sub

    if eligible_subtotal <= Decimal("0.00"):
        raise AppException("No items in your cart qualify for this coupon.", code="COUPON_NO_ELIGIBLE_ITEMS")

    if coupon.discount_type == "percentage":
        raw_discount = (eligible_subtotal * Decimal(coupon.discount_value) / Decimal("100")).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
    else:
        raw_discount = min(eligible_subtotal, Decimal(coupon.discount_value))

    if coupon.max_discount_amount is not None:
        raw_discount = min(raw_discount, Decimal(coupon.max_discount_amount))

    return min(raw_discount, subtotal).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def create_coupon(db: Session, payload: CouponCreateRequest, actor: User, ip: str | None = None) -> CouponResponse:
    code_norm = payload.code.strip().upper()
    if db.scalar(select(Coupon).where(Coupon.code == code_norm)) is not None:
        raise ConflictError(f"Coupon code '{code_norm}' already exists.")
    if payload.discount_type == "percentage" and payload.discount_value > Decimal("100"):
        raise AppException("Percentage discount cannot exceed 100%.")

    coupon = Coupon(
        code=code_norm,
        name=payload.name.strip(),
        description=payload.description,
        discount_type=payload.discount_type,
        discount_value=payload.discount_value,
        min_order_amount=payload.min_order_amount,
        max_discount_amount=payload.max_discount_amount,
        currency=payload.currency.upper(),
        starts_at=payload.starts_at,
        expires_at=payload.expires_at,
        usage_limit=payload.usage_limit,
        per_customer_limit=payload.per_customer_limit,
        applicable_product_id=payload.applicable_product_id,
        applicable_category_id=payload.applicable_category_id,
        is_active=payload.is_active,
        created_by=actor.id,
    )
    db.add(coupon)
    db.flush()

    record_audit_event(
        db,
        action_type="coupon.created",
        resource_type="coupon",
        resource_id=coupon.id,
        actor=actor,
        ip_address=ip,
        metadata={"code": coupon.code, "type": coupon.discount_type, "value": str(coupon.discount_value)},
    )
    db.commit()
    db.refresh(coupon)
    return CouponResponse.model_validate(coupon)


def update_coupon(
    db: Session, coupon_id: int, payload: CouponUpdateRequest, actor: User, ip: str | None = None
) -> CouponResponse:
    coupon = db.get(Coupon, coupon_id)
    if coupon is None:
        raise NotFoundError("Coupon not found.")

    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(coupon, k, v)

    record_audit_event(
        db,
        action_type="coupon.updated",
        resource_type="coupon",
        resource_id=coupon.id,
        actor=actor,
        ip_address=ip,
        metadata={"code": coupon.code, "is_active": coupon.is_active},
    )
    db.commit()
    db.refresh(coupon)
    return CouponResponse.model_validate(coupon)


def list_coupons(db: Session) -> list[CouponResponse]:
    rows = db.scalars(select(Coupon).order_by(Coupon.created_at.desc())).all()
    return [CouponResponse.model_validate(r) for r in rows]


def create_promotion(db: Session, payload: PromotionCreateRequest, actor: User, ip: str | None = None) -> PromotionResponse:
    slug = slugify(payload.slug or payload.name)
    if db.scalar(select(Promotion).where(Promotion.slug == slug)) is not None:
        raise ConflictError("Promotion slug already exists.")
    promo = Promotion(
        name=payload.name.strip(),
        slug=slug,
        description=payload.description,
        discount_type=payload.discount_type,
        discount_value=payload.discount_value,
        category_id=payload.category_id,
        product_id=payload.product_id,
        banner_text=payload.banner_text,
        starts_at=payload.starts_at,
        ends_at=payload.ends_at,
        is_active=payload.is_active,
    )
    db.add(promo)
    record_audit_event(
        db,
        action_type="promotion.created",
        resource_type="promotion",
        actor=actor,
        ip_address=ip,
        metadata={"name": promo.name},
    )
    db.commit()
    db.refresh(promo)
    return PromotionResponse.model_validate(promo)


def list_promotions(db: Session, active_only: bool = False) -> list[PromotionResponse]:
    stmt = select(Promotion).order_by(Promotion.created_at.desc())
    if active_only:
        stmt = stmt.where(Promotion.is_active.is_(True))
    rows = db.scalars(stmt).all()
    return [PromotionResponse.model_validate(r) for r in rows]
