"""Customer account: profile, addresses, preferences, activity, wishlist, returns, refunds, reviews."""
from fastapi import APIRouter, Depends
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.api.deps import Page, current_user, paging
from app.api.v1.auth import user_out
from app.core.db import get_db
from app.core.errors import Invalid, NotFound
from app.core.security import now
from app.models import (Address, AuditLog, CustomerProfile, Notification, NotificationPreference, Order, Product,
                        ProductReview, Refund, ReturnRequest, UploadedFile, User, Wishlist, WishlistItem)
from app.repositories.common import paginate
from app.schemas import common as s
from app.services import app_settings, catalog, orders, payments, pricing, returns

router = APIRouter(prefix="/users/me", tags=["Customer"])
ADDRESS_FIELDS = ("id", "kind", "full_name", "line1", "line2", "city", "state", "postal_code", "country", "phone",
                  "is_default")


def profile_of(db: Session, user: User) -> CustomerProfile:
    profile = db.scalar(select(CustomerProfile).where(CustomerProfile.user_id == user.id))
    if not profile:
        profile = CustomerProfile(user_id=user.id)
        db.add(profile)
        db.flush()
    return profile


def me_out(db: Session, user: User) -> dict:
    profile = profile_of(db, user)
    return {**user_out(user), "bio": profile.bio, "avatar_file_id": profile.avatar_file_id}


@router.get("")
def get_me(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return me_out(db, user)


@router.patch("")
def patch_me(body: s.ProfileUpdate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    data = body.model_dump(exclude_unset=True)
    profile = profile_of(db, user)
    for key in ("first_name", "last_name"):
        if data.get(key):
            setattr(user, key, data[key])
    if "phone" in data:
        user.phone = data["phone"]
    if "bio" in data:
        profile.bio = data["bio"]
    if "avatar_file_id" in data:
        file = db.get(UploadedFile, data["avatar_file_id"]) if data["avatar_file_id"] else None
        if data["avatar_file_id"] and (not file or file.owner_id != user.id or file.purpose != "avatar"):
            raise Invalid("Invalid avatar file.")
        profile.avatar_file_id = file.id if file else None
    db.commit()
    return me_out(db, user)


def address_out(a: Address) -> dict:
    return {k: getattr(a, k) for k in ADDRESS_FIELDS}


def own_address(db: Session, user: User, address_id: int) -> Address:
    row = db.get(Address, address_id) if address_id < 2**31 else None
    if not row or row.user_id != user.id or row.deleted_at:
        raise NotFound("Address was not found.")
    return row


def clear_default(db: Session, user: User, kind: str) -> None:
    db.execute(update(Address).where(Address.user_id == user.id, Address.kind == kind).values(is_default=False))


@router.get("/addresses")
def addresses(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [address_out(a) for a in db.scalars(select(Address).where(
        Address.user_id == user.id, Address.deleted_at.is_(None)).order_by(Address.id))]


@router.post("/addresses", status_code=201)
def add_address(body: s.AddressIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if body.is_default:
        clear_default(db, user, body.kind)
    row = Address(user_id=user.id, **body.model_dump())
    db.add(row)
    db.commit()
    return address_out(row)


@router.patch("/addresses/{address_id}")
def edit_address(address_id: int, body: s.AddressIn, user: User = Depends(current_user),
                 db: Session = Depends(get_db)):
    row = own_address(db, user, address_id)
    if body.is_default:
        clear_default(db, user, body.kind)
    for key, value in body.model_dump().items():
        setattr(row, key, value)
    db.commit()
    return address_out(row)


@router.delete("/addresses/{address_id}", status_code=204)
def delete_address(address_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    own_address(db, user, address_id).deleted_at = now()
    db.commit()


@router.get("/orders")
def my_orders(page: Page = Depends(paging), user: User = Depends(current_user), db: Session = Depends(get_db)):
    stmt = select(Order).where(Order.user_id == user.id).order_by(Order.id.desc())
    return paginate(db, stmt, page.page, page.size, lambda o: orders.serialize(o, detail=False))


@router.get("/notifications")
def my_notifications(page: Page = Depends(paging), user: User = Depends(current_user), db: Session = Depends(get_db)):
    stmt = select(Notification).where(Notification.user_id == user.id).order_by(Notification.id.desc())
    return paginate(db, stmt, page.page, page.size, lambda n: {
        "id": n.id, "kind": n.kind, "subject": n.subject, "status": n.status, "created_at": n.created_at.isoformat()})


def preference_of(db: Session, user: User) -> NotificationPreference:
    row = db.scalar(select(NotificationPreference).where(NotificationPreference.user_id == user.id))
    if not row:
        row = NotificationPreference(user_id=user.id)
        db.add(row)
        db.flush()
    return row


def preference_out(row: NotificationPreference) -> dict:
    return {k: getattr(row, k) for k in ("login_alerts", "order_updates", "support_updates")}


@router.get("/notification-preferences")
def get_preferences(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return preference_out(preference_of(db, user))


@router.patch("/notification-preferences")
def set_preferences(body: s.Preferences, user: User = Depends(current_user), db: Session = Depends(get_db)):
    row = preference_of(db, user)
    for key, value in body.model_dump(exclude_none=True).items():
        setattr(row, key, value)
    db.commit()
    return preference_out(row)


@router.get("/activity")
def activity(page: Page = Depends(paging), user: User = Depends(current_user), db: Session = Depends(get_db)):
    stmt = select(AuditLog).where(AuditLog.actor_id == user.id).order_by(AuditLog.id.desc())
    return paginate(db, stmt, page.page, page.size, lambda a: {
        "id": a.id, "action": a.action, "outcome": a.outcome, "created_at": a.created_at.isoformat()})


def wishlist_of(db: Session, user: User) -> Wishlist:
    if not app_settings.feature_enabled(db, "wishlist"):
        raise NotFound("Wishlists are disabled.")
    row = db.scalar(select(Wishlist).where(Wishlist.user_id == user.id))
    if not row:
        row = Wishlist(user_id=user.id)
        db.add(row)
        db.flush()
    return row


@router.get("/wishlist")
def wishlist(user: User = Depends(current_user), db: Session = Depends(get_db)):
    wl = wishlist_of(db, user)
    promotions = pricing.active_promotions(db)
    rows = db.scalars(select(Product).join(WishlistItem, WishlistItem.product_id == Product.id)
                      .where(WishlistItem.wishlist_id == wl.id, Product.deleted_at.is_(None))).all()
    return [catalog.serialize(db, p, promotions) for p in rows]


@router.post("/wishlist/{product_id}", status_code=201, response_model=s.Message)
def wishlist_add(product_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    wl = wishlist_of(db, user)
    catalog.public_product(db, str(product_id))
    if not db.scalar(select(WishlistItem).where(WishlistItem.wishlist_id == wl.id,
                                                WishlistItem.product_id == product_id)):
        db.add(WishlistItem(wishlist_id=wl.id, product_id=product_id))
    db.commit()
    return {"message": "Added to wishlist."}


@router.delete("/wishlist/{product_id}", status_code=204)
def wishlist_remove(product_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    wl = wishlist_of(db, user)
    item = db.scalar(select(WishlistItem).where(WishlistItem.wishlist_id == wl.id,
                                                WishlistItem.product_id == product_id))
    if item:
        db.delete(item)
    db.commit()


@router.get("/reviews")
def my_reviews(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(ProductReview).where(ProductReview.user_id == user.id).order_by(ProductReview.id.desc()))
    return [{"id": r.id, "product_id": r.product_id, "product": db.get(Product, r.product_id).name, "rating": r.rating,
             "title": r.title, "content": r.content, "status": r.status} for r in rows]


@router.get("/returns")
def my_returns(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(ReturnRequest).where(ReturnRequest.user_id == user.id).order_by(ReturnRequest.id.desc()))
    return [returns.serialize(db, r) for r in rows]


@router.get("/refunds")
def my_refunds(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Refund).join(Order, Order.id == Refund.order_id)
                      .where(Order.user_id == user.id).order_by(Refund.id.desc()))
    return [payments.serialize_refund(r) for r in rows]
