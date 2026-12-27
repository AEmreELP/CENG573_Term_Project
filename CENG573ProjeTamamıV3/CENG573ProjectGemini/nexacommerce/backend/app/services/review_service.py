from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import assert_owner_or_staff
from app.core.exceptions import ConflictError, NotFoundError
from app.models.catalog import Product, ProductReview
from app.models.iam import User
from app.models.orders import Order, OrderItem
from app.schemas.catalog import (
    ReviewCreateRequest,
    ReviewModerateRequest,
    ReviewResponse,
    ReviewUpdateRequest,
)
from app.services.audit_service import record_audit_event
from app.services.catalog_service import recalculate_product_rating


def _format_review(review: ProductReview) -> ReviewResponse:
    u = review.user
    author = f"{u.first_name} {u.last_name[:1]}." if u else "Customer"
    return ReviewResponse(
        id=review.id,
        product_id=review.product_id,
        product_name=review.product.name if review.product else None,
        user_id=review.user_id,
        author_name=author,
        rating=review.rating,
        title=review.title,
        content=review.content,
        moderation_status=review.moderation_status,
        moderation_notes=review.moderation_notes,
        is_verified_purchase=review.is_verified_purchase,
        created_at=review.created_at,
        updated_at=review.updated_at,
    )


def create_review(
    db: Session,
    product_id: int,
    user: User,
    payload: ReviewCreateRequest,
    ip_address: str | None = None,
) -> ReviewResponse:
    product = db.scalar(select(Product).where(Product.id == product_id, Product.deleted_at.is_(None)))
    if product is None:
        raise NotFoundError("Product not found.")

    existing = db.scalar(
        select(ProductReview).where(
            ProductReview.product_id == product_id,
            ProductReview.user_id == user.id,
            ProductReview.deleted_at.is_(None),
        )
    )
    if existing is not None:
        raise ConflictError("You have already reviewed this product. You can edit your existing review.")

    purchased_order_id = db.scalar(
        select(Order.id)
        .join(OrderItem, OrderItem.order_id == Order.id)
        .where(
            Order.user_id == user.id,
            OrderItem.product_id == product_id,
            Order.status.in_(("paid", "processing", "shipped", "delivered", "return_requested", "partially_refunded")),
        )
        .limit(1)
    )

    review = ProductReview(
        product_id=product_id,
        user_id=user.id,
        order_id=purchased_order_id,
        rating=payload.rating,
        title=payload.title.strip(),
        content=payload.content.strip(),
        moderation_status="approved",
        is_verified_purchase=purchased_order_id is not None,
    )
    db.add(review)
    db.flush()
    recalculate_product_rating(db, product_id)

    record_audit_event(
        db,
        action_type="review.created",
        resource_type="review",
        resource_id=review.id,
        actor=user,
        ip_address=ip_address,
        metadata={"product_id": product_id, "rating": payload.rating},
    )
    db.commit()

    reloaded = db.scalar(
        select(ProductReview)
        .options(selectinload(ProductReview.user), selectinload(ProductReview.product))
        .where(ProductReview.id == review.id)
    )
    if reloaded is None:
        raise NotFoundError("Review not found.")
    return _format_review(reloaded)


def update_review(
    db: Session,
    review_id: int,
    user: User,
    payload: ReviewUpdateRequest,
    ip_address: str | None = None,
) -> ReviewResponse:
    review = db.scalar(
        select(ProductReview)
        .options(selectinload(ProductReview.user), selectinload(ProductReview.product))
        .where(ProductReview.id == review_id, ProductReview.deleted_at.is_(None))
    )
    if review is None:
        raise NotFoundError("Review not found.")
    assert_owner_or_staff(user, review.user_id)

    if payload.rating is not None:
        review.rating = payload.rating
    if payload.title is not None:
        review.title = payload.title.strip()
    if payload.content is not None:
        review.content = payload.content.strip()

    db.flush()
    recalculate_product_rating(db, review.product_id)
    record_audit_event(
        db,
        action_type="review.updated",
        resource_type="review",
        resource_id=review.id,
        actor=user,
        ip_address=ip_address,
    )
    db.commit()
    db.refresh(review)
    return _format_review(review)


def delete_review(db: Session, review_id: int, user: User, ip_address: str | None = None) -> None:
    review = db.scalar(
        select(ProductReview).where(ProductReview.id == review_id, ProductReview.deleted_at.is_(None))
    )
    if review is None:
        raise NotFoundError("Review not found.")
    assert_owner_or_staff(user, review.user_id)

    review.deleted_at = datetime.now(timezone.utc)
    db.flush()
    recalculate_product_rating(db, review.product_id)
    record_audit_event(
        db,
        action_type="review.deleted",
        resource_type="review",
        resource_id=review.id,
        actor=user,
        ip_address=ip_address,
    )
    db.commit()


def moderate_review(
    db: Session,
    review_id: int,
    payload: ReviewModerateRequest,
    actor: User,
    ip_address: str | None = None,
) -> ReviewResponse:
    review = db.scalar(
        select(ProductReview)
        .options(selectinload(ProductReview.user), selectinload(ProductReview.product))
        .where(ProductReview.id == review_id, ProductReview.deleted_at.is_(None))
    )
    if review is None:
        raise NotFoundError("Review not found.")

    review.moderation_status = payload.moderation_status
    review.moderation_notes = payload.moderation_notes
    review.moderated_by = actor.id
    db.flush()
    recalculate_product_rating(db, review.product_id)

    record_audit_event(
        db,
        action_type=f"review.{payload.moderation_status}",
        resource_type="review",
        resource_id=review.id,
        actor=actor,
        ip_address=ip_address,
    )
    db.commit()
    db.refresh(review)
    return _format_review(review)
