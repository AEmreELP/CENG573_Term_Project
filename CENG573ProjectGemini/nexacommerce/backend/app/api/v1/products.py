from __future__ import annotations

from decimal import Decimal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import get_db, get_optional_user, user_has_permission
from app.models.catalog import Product, ProductReview
from app.models.iam import User
from app.schemas.catalog import (
    CategoryResponse,
    ProductCardResponse,
    ProductDetailResponse,
    ReviewResponse,
)
from app.schemas.common import PaginatedResponse, PaginationMeta
from app.schemas.shopping import PromotionResponse
from app.services import catalog_service, discount_service

router = APIRouter(tags=["Catalog & Categories"])


@router.get("/categories", response_model=list[CategoryResponse])
def get_categories(db: Session = Depends(get_db)) -> list[CategoryResponse]:
    """List active storefront categories with product counts."""
    return catalog_service.list_categories(db, include_inactive=False)


@router.get("/categories/{category_id}", response_model=CategoryResponse)
def get_category(category_id: str, db: Session = Depends(get_db)) -> CategoryResponse:
    """Retrieve details for a category by numeric ID or slug."""
    return catalog_service.get_category(db, category_id)


@router.get("/products", response_model=PaginatedResponse[ProductCardResponse])
def list_products(
    q: str | None = Query(default=None, description="Search keyword across product name, brand, and descriptions"),
    sku: str | None = Query(default=None, description="SKU filter (enabled for authorized staff)"),
    category_id: int | None = Query(default=None),
    category_slug: str | None = Query(default=None),
    brand: str | None = Query(default=None),
    min_price: Decimal | None = Query(default=None, ge=0),
    max_price: Decimal | None = Query(default=None, ge=0),
    in_stock: bool | None = Query(default=None),
    min_rating: Decimal | None = Query(default=None, ge=0, le=5),
    discounted_only: bool = Query(default=False),
    featured_only: bool = Query(default=False),
    sort_by: str = Query(default="newest", pattern="^(newest|price_asc|price_desc|popularity|rating_desc)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=12, ge=1, le=60),
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[ProductCardResponse]:
    """List and filter catalog products with sorting and pagination."""
    allow_sku = user is not None and user_has_permission(db, user, "catalog:sku_search")
    return catalog_service.search_and_list_products(
        db,
        q=q,
        sku=sku,
        allow_sku_search=allow_sku,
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


@router.get("/products/search", response_model=PaginatedResponse[ProductCardResponse])
def search_products(
    q: str | None = Query(default=None),
    sku: str | None = Query(default=None),
    category_id: int | None = Query(default=None),
    category_slug: str | None = Query(default=None),
    brand: str | None = Query(default=None),
    min_price: Decimal | None = Query(default=None, ge=0),
    max_price: Decimal | None = Query(default=None, ge=0),
    in_stock: bool | None = Query(default=None),
    min_rating: Decimal | None = Query(default=None, ge=0, le=5),
    discounted_only: bool = Query(default=False),
    sort_by: str = Query(default="popularity", pattern="^(newest|price_asc|price_desc|popularity|rating_desc)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=12, ge=1, le=60),
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[ProductCardResponse]:
    """Dedicated database-backed product search endpoint supporting combined filters and staff SKU lookup."""
    allow_sku = user is not None and user_has_permission(db, user, "catalog:sku_search")
    return catalog_service.search_and_list_products(
        db,
        q=q,
        sku=sku,
        allow_sku_search=allow_sku,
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


@router.get("/products/promotions", response_model=list[PromotionResponse])
def get_active_promotions(db: Session = Depends(get_db)) -> list[PromotionResponse]:
    """List active promotional campaigns for the storefront."""
    return discount_service.list_promotions(db, active_only=True)


@router.get("/products/brands", response_model=list[str])
def get_catalog_brands(db: Session = Depends(get_db)) -> list[str]:
    """Return distinct active product brands for filter sidebars."""
    rows = db.scalars(
        select(Product.brand)
        .where(Product.deleted_at.is_(None), Product.status == "active")
        .distinct()
        .order_by(Product.brand.asc())
    ).all()
    return list(rows)


@router.get("/products/{product_id}", response_model=ProductDetailResponse)
def get_product(
    product_id: str,
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> ProductDetailResponse:
    """Retrieve complete product details, variants, images, attributes, and related recommendations."""
    is_staff = user is not None and user_has_permission(db, user, "products:write")
    return catalog_service.get_product_detail(db, product_id, include_inactive=is_staff)


@router.get("/products/{product_id}/reviews", response_model=PaginatedResponse[ReviewResponse])
def get_product_reviews(
    product_id: int,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=50),
    db: Session = Depends(get_db),
) -> PaginatedResponse[ReviewResponse]:
    """List public approved reviews for a product."""
    base_stmt = (
        select(ProductReview)
        .options(selectinload(ProductReview.user))
        .where(
            ProductReview.product_id == product_id,
            ProductReview.moderation_status == "approved",
            ProductReview.deleted_at.is_(None),
        )
    )
    total = int(db.scalar(select(func.count()).select_from(base_stmt.subquery())) or 0)
    rows = db.scalars(
        base_stmt.order_by(ProductReview.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    items = [
        ReviewResponse(
            id=r.id,
            product_id=r.product_id,
            user_id=r.user_id,
            author_name=f"{r.user.first_name} {r.user.last_name[:1]}." if r.user else "Customer",
            rating=r.rating,
            title=r.title,
            content=r.content,
            moderation_status=r.moderation_status,
            is_verified_purchase=r.is_verified_purchase,
            created_at=r.created_at,
            updated_at=r.updated_at,
        )
        for r in rows
    ]
    return PaginatedResponse(
        items=items,
        meta=PaginationMeta.create(page=page, page_size=page_size, total_items=total),
    )
