from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import RequestContext, get_current_user, get_db, get_request_context
from app.models.iam import User
from app.schemas.catalog import ReviewCreateRequest, ReviewResponse, ReviewUpdateRequest
from app.schemas.common import MessageResponse
from app.services import review_service

router = APIRouter(tags=["Product Reviews"])


@router.post("/products/{product_id}/reviews", response_model=ReviewResponse, status_code=status.HTTP_201_CREATED)
def submit_product_review(
    product_id: int,
    payload: ReviewCreateRequest,
    user: User = Depends(get_current_user),
    ctx: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
) -> ReviewResponse:
    """Create a product review with automatic verified-purchase detection."""
    return review_service.create_review(db, product_id, user, payload, ctx.ip_address)


@router.patch("/reviews/{review_id}", response_model=ReviewResponse)
def edit_product_review(
    review_id: int,
    payload: ReviewUpdateRequest,
    user: User = Depends(get_current_user),
    ctx: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
) -> ReviewResponse:
    """Edit an existing review owned by the caller."""
    return review_service.update_review(db, review_id, user, payload, ctx.ip_address)


@router.delete("/reviews/{review_id}", response_model=MessageResponse)
def remove_product_review(
    review_id: int,
    user: User = Depends(get_current_user),
    ctx: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
) -> MessageResponse:
    """Soft-delete a product review and recalculate the product's rating."""
    review_service.delete_review(db, review_id, user, ctx.ip_address)
    return MessageResponse(message="Review deleted.")
