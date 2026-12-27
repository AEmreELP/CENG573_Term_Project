from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import RequestContext, get_current_user, get_db, get_request_context
from app.models.iam import User
from app.schemas.common import MessageResponse, PaginatedResponse
from app.schemas.customer import (
    ActivityEventResponse,
    AddressCreateRequest,
    AddressResponse,
    AddressUpdateRequest,
    NotificationPreferenceResponse,
    NotificationPreferenceUpdateRequest,
    NotificationResponse,
    UpdateUserMeRequest,
    UserMeResponse,
    WishlistItemCreateRequest,
    WishlistItemResponse,
)
from app.schemas.orders import OrderResponse, RefundResponse, ReturnRequestResponse
from app.services import customer_service, order_service, return_service

router = APIRouter(prefix="/users", tags=["Customer Account"])


@router.get("/me/orders", response_model=PaginatedResponse[OrderResponse])
def get_my_orders(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=15, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[OrderResponse]:
    """List order history for the authenticated customer."""
    return order_service.list_orders_for_user(db, user.id, page=page, page_size=page_size)


@router.get("/me/returns", response_model=list[ReturnRequestResponse])
def get_my_returns(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ReturnRequestResponse]:
    """List product return requests submitted by the authenticated customer."""
    return return_service.list_user_returns(db, user.id)


@router.get("/me/refunds", response_model=list[RefundResponse])
def get_my_refunds(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[RefundResponse]:
    """List processed refunds associated with the authenticated customer's orders."""
    return return_service.list_user_refunds(db, user.id)


@router.get("/me", response_model=UserMeResponse)
def get_me(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserMeResponse:
    """Retrieve the authenticated user's profile, roles, and permissions."""
    return customer_service.get_user_me(db, user)


@router.patch("/me", response_model=UserMeResponse)
def patch_me(
    payload: UpdateUserMeRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    ctx: RequestContext = Depends(get_request_context),
) -> UserMeResponse:
    """Update the authenticated user's profile and personal details."""
    return customer_service.update_user_me(db, user, payload, ctx)


@router.get("/me/addresses", response_model=list[AddressResponse])
def get_my_addresses(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[AddressResponse]:
    """List shipping and billing addresses for the authenticated customer."""
    return customer_service.list_addresses(db, user)


@router.post("/me/addresses", response_model=AddressResponse, status_code=status.HTTP_201_CREATED)
def create_my_address(
    payload: AddressCreateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AddressResponse:
    """Add a new shipping or billing address."""
    return customer_service.create_address(db, user, payload)


@router.patch("/me/addresses/{address_id}", response_model=AddressResponse)
def update_my_address(
    address_id: int,
    payload: AddressUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AddressResponse:
    """Update an existing customer address."""
    return customer_service.update_address(db, user, address_id, payload)


@router.delete("/me/addresses/{address_id}", response_model=MessageResponse)
def delete_my_address(
    address_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    """Soft-delete a customer address so historical order snapshots remain unaffected."""
    customer_service.delete_address(db, user, address_id)
    return MessageResponse(message="Address deleted.")


@router.get("/me/notifications", response_model=PaginatedResponse[NotificationResponse])
def get_my_notifications(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[NotificationResponse]:
    """List notifications delivered to the authenticated user."""
    return customer_service.list_notifications(db, user, page=page, page_size=page_size)


@router.patch("/me/notifications/{notification_id}/read", response_model=NotificationResponse)
def mark_my_notification_read(
    notification_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NotificationResponse:
    """Mark a notification as read."""
    return customer_service.mark_notification_read(db, user, notification_id)


@router.get("/me/preferences", response_model=NotificationPreferenceResponse)
def get_my_preferences(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NotificationPreferenceResponse:
    """Retrieve notification delivery preferences."""
    return customer_service.get_preferences(db, user)


@router.patch("/me/preferences", response_model=NotificationPreferenceResponse)
def update_my_preferences(
    payload: NotificationPreferenceUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NotificationPreferenceResponse:
    """Update notification delivery preferences."""
    return customer_service.update_preferences(db, user, payload)


@router.get("/me/wishlist", response_model=list[WishlistItemResponse])
def get_my_wishlist(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[WishlistItemResponse]:
    """Retrieve saved wishlist items."""
    return customer_service.list_wishlist_items(db, user)


@router.post("/me/wishlist", response_model=WishlistItemResponse, status_code=status.HTTP_201_CREATED)
def add_to_my_wishlist(
    payload: WishlistItemCreateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WishlistItemResponse:
    """Add a product or variant to the customer's wishlist."""
    return customer_service.add_wishlist_item(db, user, payload)


@router.delete("/me/wishlist/{item_id}", response_model=MessageResponse)
def remove_from_my_wishlist(
    item_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    """Remove an item from the customer's wishlist."""
    customer_service.remove_wishlist_item(db, user, item_id)
    return MessageResponse(message="Item removed from wishlist.")


@router.get("/me/activity", response_model=list[ActivityEventResponse])
def get_my_activity(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ActivityEventResponse]:
    """View personal account security and shopping activity history."""
    return customer_service.list_account_activity(db, user)


@router.get("/me/reviews")
def get_my_reviews(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, object]]:
    """List product reviews submitted by the authenticated customer."""
    return customer_service.list_customer_reviews(db, user)
