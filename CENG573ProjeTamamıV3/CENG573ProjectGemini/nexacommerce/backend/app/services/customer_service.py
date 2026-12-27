from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import RequestContext
from app.core.exceptions import ConflictError, NotFoundError
from app.models.admin import AuditLog, Notification, UploadedFile
from app.models.catalog import Product, ProductReview, ProductVariant
from app.models.customer import Address, CustomerProfile, NotificationPreference, Wishlist, WishlistItem
from app.models.iam import User
from app.schemas.common import PaginatedResponse, PaginationMeta
from app.schemas.customer import (
    ActivityEventResponse,
    AddressCreateRequest,
    AddressResponse,
    AddressUpdateRequest,
    CustomerProfileDetail,
    NotificationPreferenceResponse,
    NotificationPreferenceUpdateRequest,
    NotificationResponse,
    UpdateUserMeRequest,
    UserMeResponse,
    WishlistItemCreateRequest,
    WishlistItemResponse,
)
from app.services.audit_service import record_audit_event
from app.services.auth_service import build_user_summary


def get_user_me(db: Session, user: User) -> UserMeResponse:
    profile = db.scalar(select(CustomerProfile).where(CustomerProfile.user_id == user.id))
    summary = build_user_summary(db, user)
    return UserMeResponse(
        **summary.model_dump(),
        profile=CustomerProfileDetail.model_validate(profile) if profile else CustomerProfileDetail(),
    )


def update_user_me(db: Session, user: User, payload: UpdateUserMeRequest, ctx: RequestContext) -> UserMeResponse:
    if payload.first_name is not None:
        user.first_name = payload.first_name.strip()
    if payload.last_name is not None:
        user.last_name = payload.last_name.strip()
    if payload.phone is not None:
        user.phone = payload.phone.strip() or None
    if payload.avatar_file_id is not None:
        f = db.get(UploadedFile, payload.avatar_file_id)
        if f is None or f.is_deleted:
            raise NotFoundError("Avatar file not found.")
        user.avatar_file_id = f.id

    profile = db.scalar(select(CustomerProfile).where(CustomerProfile.user_id == user.id))
    if profile is None:
        profile = CustomerProfile(user_id=user.id)
        db.add(profile)

    if payload.date_of_birth is not None:
        profile.date_of_birth = payload.date_of_birth
    if payload.company_name is not None:
        profile.company_name = payload.company_name.strip() or None
    if payload.tax_id is not None:
        profile.tax_id = payload.tax_id.strip() or None
    if payload.preferred_currency is not None:
        profile.preferred_currency = payload.preferred_currency.upper()
    if payload.preferred_language is not None:
        profile.preferred_language = payload.preferred_language.lower()

    record_audit_event(
        db,
        action_type="customer.profile_updated",
        resource_type="user",
        resource_id=user.id,
        actor=user,
        ip_address=ctx.ip_address,
    )
    db.commit()
    db.refresh(user)
    return get_user_me(db, user)


def list_addresses(db: Session, user: User) -> list[AddressResponse]:
    rows = db.scalars(
        select(Address)
        .where(Address.user_id == user.id, Address.deleted_at.is_(None))
        .order_by(Address.is_default_shipping.desc(), Address.created_at.desc())
    ).all()
    return [AddressResponse.model_validate(r) for r in rows]


def _clear_defaults(db: Session, user_id: int, clear_shipping: bool, clear_billing: bool) -> None:
    rows = db.scalars(select(Address).where(Address.user_id == user_id, Address.deleted_at.is_(None))).all()
    for r in rows:
        if clear_shipping:
            r.is_default_shipping = False
        if clear_billing:
            r.is_default_billing = False


def create_address(db: Session, user: User, payload: AddressCreateRequest) -> AddressResponse:
    if payload.is_default_shipping or payload.is_default_billing:
        _clear_defaults(db, user.id, payload.is_default_shipping, payload.is_default_billing)

    addr = Address(
        user_id=user.id,
        address_type=payload.address_type,
        label=payload.label,
        recipient_name=payload.recipient_name.strip(),
        phone=payload.phone,
        line1=payload.line1.strip(),
        line2=payload.line2.strip() if payload.line2 else None,
        city=payload.city.strip(),
        state=payload.state.strip(),
        postal_code=payload.postal_code.strip(),
        country_code=payload.country_code.upper(),
        is_default_shipping=payload.is_default_shipping,
        is_default_billing=payload.is_default_billing,
    )
    db.add(addr)
    db.commit()
    db.refresh(addr)
    return AddressResponse.model_validate(addr)


def update_address(db: Session, user: User, address_id: int, payload: AddressUpdateRequest) -> AddressResponse:
    addr = db.scalar(
        select(Address).where(Address.id == address_id, Address.user_id == user.id, Address.deleted_at.is_(None))
    )
    if addr is None:
        raise NotFoundError("Address not found.")

    if payload.is_default_shipping or payload.is_default_billing:
        _clear_defaults(
            db,
            user.id,
            bool(payload.is_default_shipping),
            bool(payload.is_default_billing),
        )

    for field, value in payload.model_dump(exclude_unset=True).items():
        if field == "country_code" and isinstance(value, str):
            value = value.upper()
        setattr(addr, field, value)

    db.commit()
    db.refresh(addr)
    return AddressResponse.model_validate(addr)


def delete_address(db: Session, user: User, address_id: int) -> None:
    addr = db.scalar(
        select(Address).where(Address.id == address_id, Address.user_id == user.id, Address.deleted_at.is_(None))
    )
    if addr is None:
        raise NotFoundError("Address not found.")
    addr.deleted_at = datetime.now(timezone.utc)
    db.commit()


def get_preferences(db: Session, user: User) -> NotificationPreferenceResponse:
    pref = db.scalar(select(NotificationPreference).where(NotificationPreference.user_id == user.id))
    if pref is None:
        pref = NotificationPreference(user_id=user.id)
        db.add(pref)
        db.commit()
        db.refresh(pref)
    return NotificationPreferenceResponse.model_validate(pref)


def update_preferences(
    db: Session, user: User, payload: NotificationPreferenceUpdateRequest
) -> NotificationPreferenceResponse:
    pref = db.scalar(select(NotificationPreference).where(NotificationPreference.user_id == user.id))
    if pref is None:
        pref = NotificationPreference(user_id=user.id)
        db.add(pref)

    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(pref, k, v)
    db.commit()
    db.refresh(pref)
    return NotificationPreferenceResponse.model_validate(pref)


def list_notifications(
    db: Session, user: User, page: int = 1, page_size: int = 20
) -> PaginatedResponse[NotificationResponse]:
    base_stmt = select(Notification).where(Notification.user_id == user.id)
    total = int(db.scalar(select(func.count()).select_from(base_stmt.subquery())) or 0)
    rows = db.scalars(
        base_stmt.order_by(Notification.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return PaginatedResponse(
        items=[NotificationResponse.model_validate(r) for r in rows],
        meta=PaginationMeta.create(page=page, page_size=page_size, total_items=total),
    )


def mark_notification_read(db: Session, user: User, notification_id: int) -> NotificationResponse:
    notif = db.scalar(
        select(Notification).where(Notification.id == notification_id, Notification.user_id == user.id)
    )
    if notif is None:
        raise NotFoundError("Notification not found.")
    notif.is_read = True
    db.commit()
    db.refresh(notif)
    return NotificationResponse.model_validate(notif)


def list_wishlist_items(db: Session, user: User) -> list[WishlistItemResponse]:
    wl = db.scalar(
        select(Wishlist)
        .options(
            selectinload(Wishlist.items).selectinload(WishlistItem.product).selectinload(Product.images),
            selectinload(Wishlist.items).selectinload(WishlistItem.variant),
        )
        .where(Wishlist.user_id == user.id)
    )
    if wl is None:
        return []
    result: list[WishlistItemResponse] = []
    for item in wl.items:
        p = item.product
        if p is None or p.deleted_at is not None:
            continue
        img_url = p.images[0].url if p.images else None
        result.append(
            WishlistItemResponse(
                id=item.id,
                product_id=p.id,
                product_name=p.name,
                product_slug=p.slug,
                product_price=p.effective_price,
                product_image=img_url,
                variant_id=item.variant_id,
                variant_name=item.variant.name if item.variant else None,
                notes=item.notes,
                created_at=item.created_at,
            )
        )
    return result


def add_wishlist_item(db: Session, user: User, payload: WishlistItemCreateRequest) -> WishlistItemResponse:
    product = db.scalar(select(Product).options(selectinload(Product.images)).where(Product.id == payload.product_id, Product.deleted_at.is_(None)))
    if product is None:
        raise NotFoundError("Product not found.")
    variant = None
    if payload.variant_id is not None:
        variant = db.scalar(
            select(ProductVariant).where(
                ProductVariant.id == payload.variant_id,
                ProductVariant.product_id == product.id,
            )
        )
        if variant is None:
            raise NotFoundError("Product variant not found.")

    wl = db.scalar(select(Wishlist).where(Wishlist.user_id == user.id))
    if wl is None:
        wl = Wishlist(user_id=user.id, name="Saved Items")
        db.add(wl)
        db.flush()

    existing = db.scalar(
        select(WishlistItem).where(
            WishlistItem.wishlist_id == wl.id,
            WishlistItem.product_id == product.id,
            WishlistItem.variant_id == payload.variant_id if payload.variant_id is not None else WishlistItem.variant_id.is_(None),
        )
    )
    if existing is not None:
        raise ConflictError("Product is already in your wishlist.")

    item = WishlistItem(
        wishlist_id=wl.id,
        product_id=product.id,
        variant_id=payload.variant_id,
        notes=payload.notes,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return WishlistItemResponse(
        id=item.id,
        product_id=product.id,
        product_name=product.name,
        product_slug=product.slug,
        product_price=product.effective_price,
        product_image=product.images[0].url if product.images else None,
        variant_id=item.variant_id,
        variant_name=variant.name if variant else None,
        notes=item.notes,
        created_at=item.created_at,
    )


def remove_wishlist_item(db: Session, user: User, item_id: int) -> None:
    wl = db.scalar(select(Wishlist).where(Wishlist.user_id == user.id))
    if wl is None:
        raise NotFoundError("Wishlist item not found.")
    item = db.scalar(select(WishlistItem).where(WishlistItem.id == item_id, WishlistItem.wishlist_id == wl.id))
    if item is None:
        raise NotFoundError("Wishlist item not found.")
    db.delete(item)
    db.commit()


def list_account_activity(db: Session, user: User, limit: int = 50) -> list[ActivityEventResponse]:
    rows = db.scalars(
        select(AuditLog)
        .where(AuditLog.actor_id == user.id)
        .order_by(AuditLog.created_at.desc())
        .limit(limit)
    ).all()
    return [ActivityEventResponse.model_validate(r) for r in rows]


def list_customer_reviews(db: Session, user: User) -> list[dict[str, object]]:
    rows = db.scalars(
        select(ProductReview)
        .options(selectinload(ProductReview.product))
        .where(ProductReview.user_id == user.id, ProductReview.deleted_at.is_(None))
        .order_by(ProductReview.created_at.desc())
    ).all()
    return [
        {
            "id": r.id,
            "product_id": r.product_id,
            "product_name": r.product.name if r.product else "Product",
            "product_slug": r.product.slug if r.product else "",
            "rating": r.rating,
            "title": r.title,
            "content": r.content,
            "moderation_status": r.moderation_status,
            "is_verified_purchase": r.is_verified_purchase,
            "created_at": r.created_at,
            "updated_at": r.updated_at,
        }
        for r in rows
    ]
