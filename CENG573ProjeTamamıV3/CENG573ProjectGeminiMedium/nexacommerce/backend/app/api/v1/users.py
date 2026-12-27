from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.deps import get_current_user, get_request_meta
from app.core.exceptions import AppError
from app.models.admin import AuditLog, Notification
from app.models.catalog import Product, ProductReview
from app.models.commerce import Order, ReturnRequest
from app.models.customer import (
    Address,
    CustomerProfile,
    NotificationPreference,
    Wishlist,
    WishlistItem,
)
from app.models.finance import Refund
from app.models.iam import User
from app.schemas.admin import AuditLogOut
from app.schemas.catalog import ReviewOut, WishlistItemOut
from app.schemas.commerce import OrderOut, RefundOut, ReturnRequestOut
from app.schemas.common import MessageResponse, PaginatedResponse, build_paginated, quantize_money
from app.schemas.customer import (
    AddressCreateRequest,
    AddressOut,
    AddressUpdateRequest,
    CustomerProfileOut,
    NotificationOut,
    NotificationPreferenceOut,
    NotificationPreferenceUpdateRequest,
    UpdateProfileRequest,
    UserMeOut,
    WishlistItemAddRequest,
)
from app.services.audit_service import record_audit_event
from app.services.auth_service import serialize_user_summary
from app.services.catalog_service import serialize_product
from app.services.order_service import serialize_order
from app.services.payment_service import serialize_return_request

router = APIRouter(prefix="/users/me", tags=["Customer Account"])


def _get_or_create_profile(db: Session, user_id: int) -> CustomerProfile:
    prof = db.query(CustomerProfile).filter(CustomerProfile.user_id == user_id).first()
    if prof is None:
        prof = CustomerProfile(user_id=user_id)
        db.add(prof)
        db.commit()
        db.refresh(prof)
    return prof


def _get_or_create_prefs(db: Session, user_id: int) -> NotificationPreference:
    pref = db.query(NotificationPreference).filter(NotificationPreference.user_id == user_id).first()
    if pref is None:
        pref = NotificationPreference(user_id=user_id)
        db.add(pref)
        db.commit()
        db.refresh(pref)
    return pref


def _get_or_create_wishlist(db: Session, user_id: int) -> Wishlist:
    wl = db.query(Wishlist).filter(Wishlist.user_id == user_id).first()
    if wl is None:
        wl = Wishlist(user_id=user_id, name="My Wishlist")
        db.add(wl)
        db.commit()
        db.refresh(wl)
    return wl


@router.get("", response_model=UserMeOut)
def get_me(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    prof = _get_or_create_profile(db, current_user.id)
    return UserMeOut(
        user=serialize_user_summary(current_user),
        profile=CustomerProfileOut.model_validate(prof),
    )


@router.patch("", response_model=UserMeOut)
def update_me(
    payload: UpdateProfileRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req_id, ip, _ = get_request_meta(request)
    prof = _get_or_create_profile(db, current_user.id)

    if payload.first_name is not None:
        current_user.first_name = payload.first_name.strip()
    if payload.last_name is not None:
        current_user.last_name = payload.last_name.strip()
    if payload.phone_number is not None:
        current_user.phone_number = payload.phone_number.strip() or None
    if payload.avatar_file_id is not None:
        current_user.avatar_file_id = payload.avatar_file_id
    if payload.company_name is not None:
        prof.company_name = payload.company_name.strip() or None
    if payload.bio is not None:
        prof.bio = payload.bio.strip()
    if payload.preferred_currency is not None:
        prof.preferred_currency = payload.preferred_currency.strip().upper()
    if payload.preferred_language is not None:
        prof.preferred_language = payload.preferred_language.strip().lower()

    record_audit_event(
        db,
        action_type="customer.profile_updated",
        resource_type="user",
        resource_id=current_user.id,
        actor=current_user,
        request_id=req_id,
        ip_address=ip,
    )
    db.commit()
    db.refresh(current_user)
    db.refresh(prof)
    return UserMeOut(
        user=serialize_user_summary(current_user),
        profile=CustomerProfileOut.model_validate(prof),
    )


@router.get("/addresses", response_model=list[AddressOut])
def list_addresses(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(Address)
        .filter(Address.user_id == current_user.id)
        .order_by(Address.is_default.desc(), Address.id.desc())
        .all()
    )
    return [AddressOut.model_validate(a) for a in rows]


@router.post("/addresses", response_model=AddressOut, status_code=status.HTTP_201_CREATED)
def create_address(
    payload: AddressCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.is_default:
        db.query(Address).filter(
            Address.user_id == current_user.id,
            Address.address_type == payload.address_type,
        ).update({"is_default": False}, synchronize_session=False)

    addr = Address(
        user_id=current_user.id,
        address_type=payload.address_type,
        label=payload.label.strip(),
        recipient_name=payload.recipient_name.strip(),
        phone_number=payload.phone_number.strip() if payload.phone_number else None,
        line1=payload.line1.strip(),
        line2=payload.line2.strip() if payload.line2 else None,
        city=payload.city.strip(),
        state=payload.state.strip(),
        postal_code=payload.postal_code.strip(),
        country=payload.country.strip(),
        is_default=payload.is_default,
    )
    db.add(addr)
    db.commit()
    db.refresh(addr)
    return AddressOut.model_validate(addr)


@router.patch("/addresses/{address_id}", response_model=AddressOut)
def update_address(
    address_id: int,
    payload: AddressUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    addr = (
        db.query(Address)
        .filter(Address.id == address_id, Address.user_id == current_user.id)
        .first()
    )
    if addr is None:
        raise AppError(404, "address_not_found", "Address not found.")

    for field in (
        "address_type",
        "label",
        "recipient_name",
        "phone_number",
        "line1",
        "line2",
        "city",
        "state",
        "postal_code",
        "country",
    ):
        val = getattr(payload, field)
        if val is not None:
            setattr(addr, field, val.strip() if isinstance(val, str) else val)

    if payload.is_default is True:
        db.query(Address).filter(
            Address.user_id == current_user.id,
            Address.address_type == addr.address_type,
            Address.id != addr.id,
        ).update({"is_default": False}, synchronize_session=False)
        addr.is_default = True
    elif payload.is_default is False:
        addr.is_default = False

    db.commit()
    db.refresh(addr)
    return AddressOut.model_validate(addr)


@router.delete("/addresses/{address_id}", response_model=MessageResponse)
def delete_address(
    address_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    addr = (
        db.query(Address)
        .filter(Address.id == address_id, Address.user_id == current_user.id)
        .first()
    )
    if addr is None:
        raise AppError(404, "address_not_found", "Address not found.")
    db.delete(addr)
    db.commit()
    return MessageResponse(message="Address deleted.")


@router.get("/orders", response_model=PaginatedResponse[OrderOut])
def list_my_orders(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=50),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Order).filter(Order.user_id == current_user.id).order_by(Order.created_at.desc(), Order.id.desc())
    total = q.count()
    rows = q.offset((page - 1) * page_size).limit(page_size).all()
    return build_paginated([serialize_order(db, o) for o in rows], total=total, page=page, page_size=page_size)


@router.get("/notifications", response_model=list[NotificationOut])
def list_my_notifications(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(Notification)
        .filter(Notification.user_id == current_user.id)
        .order_by(Notification.created_at.desc())
        .limit(50)
        .all()
    )
    return [NotificationOut.model_validate(n) for n in rows]


@router.patch("/notifications/{notification_id}/read", response_model=NotificationOut)
def mark_notification_read(
    notification_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    notif = (
        db.query(Notification)
        .filter(Notification.id == notification_id, Notification.user_id == current_user.id)
        .first()
    )
    if notif is None:
        raise AppError(404, "notification_not_found", "Notification not found.")
    notif.is_read = True
    db.commit()
    db.refresh(notif)
    return NotificationOut.model_validate(notif)


@router.get("/notification-preferences", response_model=NotificationPreferenceOut)
def get_notification_prefs(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pref = _get_or_create_prefs(db, current_user.id)
    return NotificationPreferenceOut.model_validate(pref)


@router.patch("/notification-preferences", response_model=NotificationPreferenceOut)
def update_notification_prefs(
    payload: NotificationPreferenceUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pref = _get_or_create_prefs(db, current_user.id)
    for field in payload.model_fields:
        val = getattr(payload, field)
        if val is not None:
            setattr(pref, field, val)
    db.commit()
    db.refresh(pref)
    return NotificationPreferenceOut.model_validate(pref)


@router.get("/wishlist", response_model=list[WishlistItemOut])
def get_my_wishlist(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    wl = _get_or_create_wishlist(db, current_user.id)
    result: list[WishlistItemOut] = []
    for item in wl.items:
        prod = db.query(Product).filter(Product.id == item.product_id, Product.deleted_at.is_(None)).first()
        if prod is not None:
            result.append(
                WishlistItemOut(
                    id=item.id,
                    product_id=prod.id,
                    added_at=item.added_at,
                    product=serialize_product(db, prod),
                )
            )
    return result


@router.post("/wishlist", response_model=WishlistItemOut, status_code=status.HTTP_201_CREATED)
def add_to_wishlist(
    payload: WishlistItemAddRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    prod = db.query(Product).filter(Product.id == payload.product_id, Product.deleted_at.is_(None)).first()
    if prod is None:
        raise AppError(404, "product_not_found", "Product not found.")
    wl = _get_or_create_wishlist(db, current_user.id)
    existing = (
        db.query(WishlistItem)
        .filter(WishlistItem.wishlist_id == wl.id, WishlistItem.product_id == prod.id)
        .first()
    )
    if existing is None:
        existing = WishlistItem(wishlist_id=wl.id, product_id=prod.id)
        db.add(existing)
        db.commit()
        db.refresh(existing)
    return WishlistItemOut(
        id=existing.id,
        product_id=prod.id,
        added_at=existing.added_at,
        product=serialize_product(db, prod),
    )


@router.delete("/wishlist/{product_id}", response_model=MessageResponse)
def remove_from_wishlist(
    product_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    wl = _get_or_create_wishlist(db, current_user.id)
    item = (
        db.query(WishlistItem)
        .filter(WishlistItem.wishlist_id == wl.id, WishlistItem.product_id == product_id)
        .first()
    )
    if item is not None:
        db.delete(item)
        db.commit()
    return MessageResponse(message="Removed from wishlist.")


@router.get("/reviews", response_model=list[ReviewOut])
def list_my_reviews(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(ProductReview)
        .filter(ProductReview.user_id == current_user.id)
        .order_by(ProductReview.created_at.desc())
        .all()
    )
    out: list[ReviewOut] = []
    for r in rows:
        p = db.query(Product).filter(Product.id == r.product_id).first()
        out.append(
            ReviewOut(
                id=r.id,
                product_id=r.product_id,
                product_name=p.name if p else None,
                user_id=r.user_id,
                customer_name=f"{current_user.first_name} {current_user.last_name}",
                rating=r.rating,
                title=r.title,
                content=r.content,
                moderation_status=r.moderation_status,
                is_verified_purchase=r.is_verified_purchase,
                created_at=r.created_at,
                updated_at=r.updated_at,
            )
        )
    return out


@router.get("/returns", response_model=list[ReturnRequestOut])
def list_my_returns(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(ReturnRequest)
        .filter(ReturnRequest.user_id == current_user.id)
        .order_by(ReturnRequest.created_at.desc())
        .all()
    )
    return [serialize_return_request(db, r) for r in rows]


@router.get("/refunds", response_model=list[RefundOut])
def list_my_refunds(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user_order_ids = [o.id for o in db.query(Order).filter(Order.user_id == current_user.id).all()]
    if not user_order_ids:
        return []
    rows = (
        db.query(Refund)
        .filter(Refund.order_id.in_(user_order_ids))
        .order_by(Refund.created_at.desc())
        .all()
    )
    orders_map = {
        o.id: o.order_reference
        for o in db.query(Order).filter(Order.id.in_(user_order_ids)).all()
    }
    return [
        RefundOut(
            id=rf.id,
            order_id=rf.order_id,
            order_reference=orders_map.get(rf.order_id),
            payment_id=rf.payment_id,
            return_request_id=rf.return_request_id,
            initiated_by_id=rf.initiated_by_id,
            amount=quantize_money(rf.amount),
            currency=rf.currency,
            reason=rf.reason,
            status=rf.status,
            provider_refund_id=rf.provider_refund_id,
            created_at=rf.created_at,
        )
        for rf in rows
    ]


@router.get("/activity", response_model=list[AuditLogOut])
def list_my_activity(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(AuditLog)
        .filter(AuditLog.actor_id == current_user.id)
        .order_by(AuditLog.created_at.desc())
        .limit(40)
        .all()
    )
    return [AuditLogOut.model_validate(a) for a in rows]
