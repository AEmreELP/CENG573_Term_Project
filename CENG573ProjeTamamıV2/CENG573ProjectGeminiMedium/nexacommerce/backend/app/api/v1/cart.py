from typing import Optional
from fastapi import APIRouter, Depends, Header
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.deps import get_current_user, get_current_user_optional
from app.models.iam import User
from app.schemas.commerce import (
    ApplyCouponRequest,
    CartItemAddRequest,
    CartItemUpdateRequest,
    CartMergeRequest,
    CartOut,
    CartShippingMethodRequest,
)
from app.services.cart_service import (
    add_item_to_cart,
    apply_coupon_to_cart,
    get_or_create_cart,
    merge_guest_cart_into_user,
    remove_cart_item,
    remove_coupon_from_cart,
    serialize_cart,
    update_cart_item_quantity,
)

router = APIRouter(prefix="/cart", tags=["Shopping Cart"])


@router.get("", response_model=CartOut)
def get_cart_endpoint(
    x_guest_token: Optional[str] = Header(default=None, alias="X-Guest-Token"),
    current_user: Optional[User] = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
):
    cart = get_or_create_cart(db, user=current_user, guest_token=x_guest_token)
    return serialize_cart(db, cart)


@router.post("/items", response_model=CartOut)
def add_cart_item_endpoint(
    payload: CartItemAddRequest,
    x_guest_token: Optional[str] = Header(default=None, alias="X-Guest-Token"),
    current_user: Optional[User] = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
):
    cart = get_or_create_cart(db, user=current_user, guest_token=x_guest_token)
    return add_item_to_cart(db, cart, payload)


@router.patch("/items/{item_id}", response_model=CartOut)
def update_cart_item_endpoint(
    item_id: int,
    payload: CartItemUpdateRequest,
    x_guest_token: Optional[str] = Header(default=None, alias="X-Guest-Token"),
    current_user: Optional[User] = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
):
    cart = get_or_create_cart(db, user=current_user, guest_token=x_guest_token)
    return update_cart_item_quantity(db, cart, item_id, payload.quantity)


@router.delete("/items/{item_id}", response_model=CartOut)
def delete_cart_item_endpoint(
    item_id: int,
    x_guest_token: Optional[str] = Header(default=None, alias="X-Guest-Token"),
    current_user: Optional[User] = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
):
    cart = get_or_create_cart(db, user=current_user, guest_token=x_guest_token)
    return remove_cart_item(db, cart, item_id)


@router.post("/coupon", response_model=CartOut)
def apply_cart_coupon_endpoint(
    payload: ApplyCouponRequest,
    x_guest_token: Optional[str] = Header(default=None, alias="X-Guest-Token"),
    current_user: Optional[User] = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
):
    cart = get_or_create_cart(db, user=current_user, guest_token=x_guest_token)
    return apply_coupon_to_cart(db, cart, payload.code)


@router.delete("/coupon", response_model=CartOut)
def remove_cart_coupon_endpoint(
    x_guest_token: Optional[str] = Header(default=None, alias="X-Guest-Token"),
    current_user: Optional[User] = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
):
    cart = get_or_create_cart(db, user=current_user, guest_token=x_guest_token)
    return remove_coupon_from_cart(db, cart)


@router.patch("/shipping-method", response_model=CartOut)
def update_cart_shipping_method_endpoint(
    payload: CartShippingMethodRequest,
    x_guest_token: Optional[str] = Header(default=None, alias="X-Guest-Token"),
    current_user: Optional[User] = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
):
    cart = get_or_create_cart(db, user=current_user, guest_token=x_guest_token)
    cart.shipping_method = payload.shipping_method
    db.commit()
    db.refresh(cart)
    return serialize_cart(db, cart)


@router.post("/merge", response_model=CartOut)
def merge_guest_cart_endpoint(
    payload: CartMergeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cart = merge_guest_cart_into_user(db, user=current_user, guest_token=payload.guest_token)
    db.commit()
    db.refresh(cart)
    return serialize_cart(db, cart)
