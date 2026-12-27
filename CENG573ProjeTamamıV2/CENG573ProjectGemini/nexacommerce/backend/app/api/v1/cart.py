from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import RequestContext, get_db, get_optional_user, get_request_context
from app.models.iam import User
from app.schemas.shopping import (
    ApplyCouponRequest,
    CartItemAddRequest,
    CartItemUpdateRequest,
    CartResponse,
    UpdateCartShippingRequest,
)
from app.services import cart_service

router = APIRouter(prefix="/cart", tags=["Shopping Cart"])


@router.get("", response_model=CartResponse)
def get_shopping_cart(
    user: User | None = Depends(get_optional_user),
    ctx: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
) -> CartResponse:
    """Retrieve the active guest or authenticated shopping cart with authoritative totals."""
    return cart_service.get_cart(db, user, ctx.guest_cart_token)


@router.post("/items", response_model=CartResponse, status_code=status.HTTP_201_CREATED)
def add_cart_item(
    payload: CartItemAddRequest,
    user: User | None = Depends(get_optional_user),
    ctx: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
) -> CartResponse:
    """Add a product or variant to the shopping cart after validating stock availability."""
    return cart_service.add_item_to_cart(db, user, ctx.guest_cart_token, payload)


@router.patch("/items/{item_id}", response_model=CartResponse)
def update_cart_item(
    item_id: int,
    payload: CartItemUpdateRequest,
    user: User | None = Depends(get_optional_user),
    ctx: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
) -> CartResponse:
    """Update item quantity in the shopping cart (setting quantity=0 removes the item)."""
    return cart_service.update_cart_item_quantity(db, user, ctx.guest_cart_token, item_id, payload.quantity)


@router.delete("/items/{item_id}", response_model=CartResponse)
def delete_cart_item(
    item_id: int,
    user: User | None = Depends(get_optional_user),
    ctx: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
) -> CartResponse:
    """Remove an item from the shopping cart."""
    return cart_service.remove_cart_item(db, user, ctx.guest_cart_token, item_id)


@router.post("/coupon", response_model=CartResponse)
def apply_coupon(
    payload: ApplyCouponRequest,
    user: User | None = Depends(get_optional_user),
    ctx: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
) -> CartResponse:
    """Validate and apply a discount coupon code to the shopping cart."""
    return cart_service.apply_coupon_to_cart(db, user, ctx.guest_cart_token, payload.code)


@router.delete("/coupon", response_model=CartResponse)
def remove_coupon(
    user: User | None = Depends(get_optional_user),
    ctx: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
) -> CartResponse:
    """Remove any applied coupon from the shopping cart."""
    return cart_service.remove_coupon_from_cart(db, user, ctx.guest_cart_token)


@router.patch("/shipping", response_model=CartResponse)
def update_shipping_method(
    payload: UpdateCartShippingRequest,
    user: User | None = Depends(get_optional_user),
    ctx: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
) -> CartResponse:
    """Select standard or express shipping method on the cart."""
    return cart_service.set_cart_shipping_method(db, user, ctx.guest_cart_token, payload.shipping_method)
