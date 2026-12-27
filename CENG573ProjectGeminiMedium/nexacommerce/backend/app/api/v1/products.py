from decimal import Decimal
from typing import Optional
from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.deps import get_current_user, get_current_user_optional, get_request_meta
from app.core.exceptions import AppError
from app.models.catalog import Category, Product, ProductReview
from app.models.commerce import Order, OrderItem
from app.models.iam import User
from app.schemas.catalog import (
    CategoryOut,
    ProductOut,
    ReviewCreateRequest,
    ReviewOut,
    ReviewUpdateRequest,
)
from app.schemas.common import MessageResponse, PaginatedResponse, build_paginated
from app.services.audit_service import record_audit_event
from app.services.catalog_service import (
    list_products,
    recalculate_product_rating,
    serialize_category,
    serialize_product,
)

router = APIRouter(tags=["Product Catalog & Reviews"])


@router.get("/products", response_model=PaginatedResponse[ProductOut])
def get_products_endpoint(
    q: Optional[str] = Query(default=None),
    sku: Optional[str] = Query(default=None),
    category_id: Optional[int] = Query(default=None),
    category_slug: Optional[str] = Query(default=None),
    brand: Optional[str] = Query(default=None),
    min_price: Optional[Decimal] = Query(default=None, ge=Decimal("0.00")),
    max_price: Optional[Decimal] = Query(default=None, ge=Decimal("0.00")),
    in_stock: Optional[bool] = Query(default=None),
    min_rating: Optional[Decimal] = Query(default=None, ge=Decimal("0.00"), le=Decimal("5.00")),
    discounted_only: bool = Query(default=False),
    featured_only: bool = Query(default=False),
    sort_by: str = Query(default="newest", pattern="^(newest|price_asc|price_desc|popularity)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=12, ge=1, le=60),
    current_user: Optional[User] = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
):
    is_staff = bool(current_user and {"admin", "super_admin"}.intersection(current_user.role_names))
    return list_products(
        db,
        q=q,
        sku=sku,
        allow_sku_search=is_staff,
        category_id=category_id,
        category_slug=category_slug,
        brand=brand,
        min_price=min_price,
        max_price=max_price,
        in_stock=in_stock,
        min_rating=min_rating,
        discounted_only=discounted_only,
        featured_only=featured_only,
        sort_by=sort_by,
        page=page,
        page_size=page_size,
    )


@router.get("/products/search", response_model=PaginatedResponse[ProductOut])
def search_products_endpoint(
    q: Optional[str] = Query(default=None),
    sku: Optional[str] = Query(default=None),
    category_id: Optional[int] = Query(default=None),
    category_slug: Optional[str] = Query(default=None),
    brand: Optional[str] = Query(default=None),
    min_price: Optional[Decimal] = Query(default=None, ge=Decimal("0.00")),
    max_price: Optional[Decimal] = Query(default=None, ge=Decimal("0.00")),
    in_stock: Optional[bool] = Query(default=None),
    min_rating: Optional[Decimal] = Query(default=None, ge=Decimal("0.00"), le=Decimal("5.00")),
    discounted_only: bool = Query(default=False),
    sort_by: str = Query(default="newest", pattern="^(newest|price_asc|price_desc|popularity)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=12, ge=1, le=60),
    current_user: Optional[User] = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
):
    is_staff = bool(current_user and {"admin", "super_admin"}.intersection(current_user.role_names))
    return list_products(
        db,
        q=q,
        sku=sku,
        allow_sku_search=is_staff,
        category_id=category_id,
        category_slug=category_slug,
        brand=brand,
        min_price=min_price,
        max_price=max_price,
        in_stock=in_stock,
        min_rating=min_rating,
        discounted_only=discounted_only,
        sort_by=sort_by,
        page=page,
        page_size=page_size,
    )


@router.get("/products/brands", response_model=list[str])
def list_brands_endpoint(db: Session = Depends(get_db)):
    rows = (
        db.query(Product.brand)
        .filter(Product.deleted_at.is_(None), Product.status == "active")
        .distinct()
        .order_by(Product.brand.asc())
        .all()
    )
    return [r[0] for r in rows if r[0]]


@router.get("/products/{product_id}", response_model=ProductOut)
def get_product_detail_endpoint(
    product_id: str,
    current_user: Optional[User] = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
):
    is_staff = bool(current_user and {"admin", "super_admin"}.intersection(current_user.role_names))
    q = db.query(Product).filter(Product.deleted_at.is_(None))
    if product_id.isdigit():
        prod = q.filter(Product.id == int(product_id)).first()
    else:
        prod = q.filter(Product.slug == product_id).first()

    if prod is None or (prod.status != "active" and not is_staff):
        raise AppError(404, "product_not_found", "Product not found.")
    return serialize_product(db, prod)


@router.get("/products/{product_id}/related", response_model=list[ProductOut])
def get_related_products_endpoint(
    product_id: int,
    db: Session = Depends(get_db),
):
    prod = db.query(Product).filter(Product.id == product_id, Product.deleted_at.is_(None)).first()
    if prod is None:
        raise AppError(404, "product_not_found", "Product not found.")
    q = db.query(Product).filter(
        Product.deleted_at.is_(None),
        Product.status == "active",
        Product.id != prod.id,
    )
    if prod.primary_category_id:
        q = q.filter(Product.primary_category_id == prod.primary_category_id)
    related = q.order_by(Product.popularity_score.desc()).limit(4).all()
    return [serialize_product(db, r) for r in related]


@router.get("/categories", response_model=list[CategoryOut])
def list_categories_endpoint(db: Session = Depends(get_db)):
    cats = db.query(Category).filter(Category.is_active.is_(True)).order_by(Category.name.asc()).all()
    return [serialize_category(db, c) for c in cats]


@router.get("/categories/{category_id}", response_model=CategoryOut)
def get_category_endpoint(
    category_id: str,
    db: Session = Depends(get_db),
):
    if category_id.isdigit():
        cat = db.query(Category).filter(Category.id == int(category_id)).first()
    else:
        cat = db.query(Category).filter(Category.slug == category_id).first()
    if cat is None:
        raise AppError(404, "category_not_found", "Category not found.")
    return serialize_category(db, cat)


@router.get("/products/{product_id}/reviews", response_model=PaginatedResponse[ReviewOut])
def list_product_reviews_endpoint(
    product_id: int,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=50),
    db: Session = Depends(get_db),
):
    prod = db.query(Product).filter(Product.id == product_id, Product.deleted_at.is_(None)).first()
    if prod is None:
        raise AppError(404, "product_not_found", "Product not found.")

    q = (
        db.query(ProductReview)
        .filter(
            ProductReview.product_id == product_id,
            ProductReview.moderation_status == "approved",
        )
        .order_by(ProductReview.created_at.desc())
    )
    total = q.count()
    rows = q.offset((page - 1) * page_size).limit(page_size).all()
    out: list[ReviewOut] = []
    for r in rows:
        u = db.query(User).filter(User.id == r.user_id).first()
        out.append(
            ReviewOut(
                id=r.id,
                product_id=r.product_id,
                product_name=prod.name,
                user_id=r.user_id,
                customer_name=f"{u.first_name} {u.last_name[0]}." if u and u.last_name else "Customer",
                rating=r.rating,
                title=r.title,
                content=r.content,
                moderation_status=r.moderation_status,
                is_verified_purchase=r.is_verified_purchase,
                created_at=r.created_at,
                updated_at=r.updated_at,
            )
        )
    return build_paginated(out, total=total, page=page, page_size=page_size)


@router.post("/products/{product_id}/reviews", response_model=ReviewOut, status_code=status.HTTP_201_CREATED)
def create_review_endpoint(
    product_id: int,
    payload: ReviewCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req_id, ip, _ = get_request_meta(request)
    prod = db.query(Product).filter(Product.id == product_id, Product.deleted_at.is_(None)).first()
    if prod is None or prod.status != "active":
        raise AppError(404, "product_not_found", "Product not found.")

    dup = (
        db.query(ProductReview)
        .filter(ProductReview.product_id == product_id, ProductReview.user_id == current_user.id)
        .first()
    )
    if dup is not None:
        raise AppError(409, "duplicate_review", "You have already submitted a review for this product.")

    has_purchased = (
        db.query(OrderItem.id)
        .join(Order, OrderItem.order_id == Order.id)
        .filter(
            Order.user_id == current_user.id,
            OrderItem.product_id == product_id,
            Order.status.in_(["paid", "processing", "shipped", "delivered", "partially_refunded"]),
        )
        .first()
        is not None
    )

    rev = ProductReview(
        product_id=product_id,
        user_id=current_user.id,
        rating=payload.rating,
        title=payload.title.strip(),
        content=payload.content.strip(),
        moderation_status="approved",
        is_verified_purchase=has_purchased,
    )
    db.add(rev)
    db.flush()
    recalculate_product_rating(db, product_id)

    record_audit_event(
        db,
        action_type="review.created",
        resource_type="review",
        resource_id=rev.id,
        actor=current_user,
        request_id=req_id,
        ip_address=ip,
        metadata={"product_id": product_id, "rating": rev.rating},
    )
    db.commit()
    db.refresh(rev)
    return ReviewOut(
        id=rev.id,
        product_id=rev.product_id,
        product_name=prod.name,
        user_id=rev.user_id,
        customer_name=f"{current_user.first_name} {current_user.last_name}",
        rating=rev.rating,
        title=rev.title,
        content=rev.content,
        moderation_status=rev.moderation_status,
        is_verified_purchase=rev.is_verified_purchase,
        created_at=rev.created_at,
        updated_at=rev.updated_at,
    )


@router.patch("/reviews/{review_id}", response_model=ReviewOut)
def update_review_endpoint(
    review_id: int,
    payload: ReviewUpdateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req_id, ip, _ = get_request_meta(request)
    rev = db.query(ProductReview).filter(ProductReview.id == review_id).first()
    if rev is None:
        raise AppError(404, "review_not_found", "Review not found.")
    if rev.user_id != current_user.id:
        raise AppError(403, "forbidden_review_edit", "You can only edit your own reviews.")

    if payload.rating is not None:
        rev.rating = payload.rating
    if payload.title is not None:
        rev.title = payload.title.strip()
    if payload.content is not None:
        rev.content = payload.content.strip()

    db.flush()
    recalculate_product_rating(db, rev.product_id)

    record_audit_event(
        db,
        action_type="review.updated",
        resource_type="review",
        resource_id=rev.id,
        actor=current_user,
        request_id=req_id,
        ip_address=ip,
    )
    db.commit()
    db.refresh(rev)
    prod = db.query(Product).filter(Product.id == rev.product_id).first()
    return ReviewOut(
        id=rev.id,
        product_id=rev.product_id,
        product_name=prod.name if prod else None,
        user_id=rev.user_id,
        customer_name=f"{current_user.first_name} {current_user.last_name}",
        rating=rev.rating,
        title=rev.title,
        content=rev.content,
        moderation_status=rev.moderation_status,
        is_verified_purchase=rev.is_verified_purchase,
        created_at=rev.created_at,
        updated_at=rev.updated_at,
    )


@router.delete("/reviews/{review_id}", response_model=MessageResponse)
def delete_review_endpoint(
    review_id: int,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req_id, ip, _ = get_request_meta(request)
    rev = db.query(ProductReview).filter(ProductReview.id == review_id).first()
    if rev is None:
        raise AppError(404, "review_not_found", "Review not found.")

    is_staff = bool({"admin", "super_admin"}.intersection(current_user.role_names))
    if not is_staff and rev.user_id != current_user.id:
        raise AppError(403, "forbidden_review_delete", "You can only delete your own reviews.")

    pid = rev.product_id
    db.delete(rev)
    db.flush()
    recalculate_product_rating(db, pid)

    record_audit_event(
        db,
        action_type="review.deleted",
        resource_type="review",
        resource_id=review_id,
        actor=current_user,
        request_id=req_id,
        ip_address=ip,
    )
    db.commit()
    return MessageResponse(message="Review deleted successfully.")
