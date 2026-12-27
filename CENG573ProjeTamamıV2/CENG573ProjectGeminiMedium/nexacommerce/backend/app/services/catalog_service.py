from decimal import Decimal
import hashlib
import json
import re
from typing import Optional
from sqlalchemy import func, or_
from sqlalchemy.orm import Session
from app.core.exceptions import AppError
from app.core.security import utc_now
from app.integrations.redis_client import cache_client
from app.models.catalog import (
    Category,
    Inventory,
    InventoryMovement,
    Product,
    ProductAttribute,
    ProductImage,
    ProductReview,
    ProductVariant,
    product_categories,
)
from app.models.iam import User
from app.schemas.catalog import (
    CategoryCreateRequest,
    CategoryOut,
    CategoryUpdateRequest,
    ProductAttributeOut,
    ProductCreateRequest,
    ProductImageOut,
    ProductOut,
    ProductUpdateRequest,
    ProductVariantOut,
)
from app.schemas.common import PaginatedResponse, build_paginated, quantize_money
from app.services.audit_service import record_audit_event


def slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.strip().lower()).strip("-")
    return slug or "item"


def invalidate_catalog_cache() -> None:
    cache_client.invalidate_prefix("catalog:")


def serialize_category(db: Session, category: Category) -> CategoryOut:
    prod_count = (
        db.query(func.count(Product.id))
        .filter(
            Product.deleted_at.is_(None),
            Product.status == "active",
            or_(
                Product.primary_category_id == category.id,
                Product.categories.any(Category.id == category.id),
            ),
        )
        .scalar()
        or 0
    )
    return CategoryOut(
        id=category.id,
        name=category.name,
        slug=category.slug,
        description=category.description,
        parent_id=category.parent_id,
        is_active=category.is_active,
        product_count=int(prod_count),
        created_at=category.created_at,
    )


def get_product_available_stock(db: Session, product_id: int, variant_id: Optional[int] = None) -> int:
    if variant_id is not None:
        v_inv = (
            db.query(Inventory)
            .filter(Inventory.product_id == product_id, Inventory.variant_id == variant_id)
            .first()
        )
        if v_inv is not None:
            return max(0, v_inv.available_stock)
    base_inv = (
        db.query(Inventory)
        .filter(Inventory.product_id == product_id, Inventory.variant_id.is_(None))
        .first()
    )
    return max(0, base_inv.available_stock) if base_inv is not None else 0


def serialize_product(db: Session, product: Product) -> ProductOut:
    stock_qty = get_product_available_stock(db, product.id, None)
    variant_stocks = {
        inv.variant_id: inv.available_stock
        for inv in db.query(Inventory)
        .filter(Inventory.product_id == product.id, Inventory.variant_id.is_not(None))
        .all()
    }
    if variant_stocks and stock_qty == 0:
        stock_qty = sum(max(0, qty) for qty in variant_stocks.values())

    sorted_images = sorted(product.images, key=lambda im: (not im.is_primary, im.sort_order, im.id))
    primary_img = sorted_images[0].url if sorted_images else None

    cat_outs = [
        CategoryOut(
            id=c.id,
            name=c.name,
            slug=c.slug,
            description=c.description,
            parent_id=c.parent_id,
            is_active=c.is_active,
            product_count=0,
            created_at=c.created_at,
        )
        for c in product.categories
    ]

    variant_outs = [
        ProductVariantOut(
            id=v.id,
            product_id=v.product_id,
            sku=v.sku,
            name=v.name,
            option_name=v.option_name,
            option_value=v.option_value,
            price_override=v.price_override,
            available_stock=max(0, variant_stocks.get(v.id, stock_qty)),
            is_active=v.is_active,
        )
        for v in product.variants
    ]

    return ProductOut(
        id=product.id,
        sku=product.sku,
        name=product.name,
        slug=product.slug,
        short_description=product.short_description,
        detailed_description=product.detailed_description,
        primary_category_id=product.primary_category_id,
        category_name=product.primary_category.name if product.primary_category else None,
        categories=cat_outs,
        brand=product.brand,
        regular_price=quantize_money(product.regular_price),
        discount_price=quantize_money(product.discount_price) if product.discount_price is not None else None,
        effective_price=quantize_money(product.effective_price),
        tax_rate=product.tax_rate,
        currency=product.currency,
        stock_quantity=stock_qty,
        in_stock=stock_qty > 0 and product.status == "active",
        status=product.status,
        is_featured=product.is_featured,
        average_rating=product.average_rating,
        review_count=product.review_count,
        popularity_score=product.popularity_score,
        primary_image_url=primary_img,
        images=[
            ProductImageOut(
                id=img.id,
                url=img.url,
                alt_text=img.alt_text,
                is_primary=img.is_primary,
                sort_order=img.sort_order,
                file_id=img.file_id,
            )
            for img in sorted_images
        ],
        variants=variant_outs,
        attributes=[
            ProductAttributeOut(
                id=attr.id,
                attribute_name=attr.attribute_name,
                attribute_value=attr.attribute_value,
            )
            for attr in product.attributes
        ],
        created_at=product.created_at,
        updated_at=product.updated_at,
    )


def list_products(
    db: Session,
    *,
    q: Optional[str] = None,
    sku: Optional[str] = None,
    allow_sku_search: bool = False,
    category_id: Optional[int] = None,
    category_slug: Optional[str] = None,
    brand: Optional[str] = None,
    min_price: Optional[Decimal] = None,
    max_price: Optional[Decimal] = None,
    in_stock: Optional[bool] = None,
    min_rating: Optional[Decimal] = None,
    discounted_only: bool = False,
    featured_only: bool = False,
    include_inactive: bool = False,
    sort_by: str = "newest",
    page: int = 1,
    page_size: int = 12,
) -> PaginatedResponse[ProductOut]:
    cache_params = {
        "q": q,
        "sku": sku if allow_sku_search else None,
        "allow_sku": allow_sku_search,
        "cid": category_id,
        "cslug": category_slug,
        "brand": brand,
        "min_p": str(min_price) if min_price is not None else None,
        "max_p": str(max_price) if max_price is not None else None,
        "stock": in_stock,
        "rating": str(min_rating) if min_rating is not None else None,
        "disc": discounted_only,
        "feat": featured_only,
        "inact": include_inactive,
        "sort": sort_by,
        "page": page,
        "ps": page_size,
    }
    cache_key = "catalog:list:" + hashlib.sha256(
        json.dumps(cache_params, sort_keys=True).encode("utf-8")
    ).hexdigest()[:24]

    cached = cache_client.get_json(cache_key)
    if cached is not None:
        return PaginatedResponse[ProductOut].model_validate(cached)

    query = db.query(Product).filter(Product.deleted_at.is_(None))
    if not include_inactive:
        query = query.filter(Product.status == "active")

    if q and q.strip():
        term = f"%{q.strip()}%"
        conditions = [
            Product.name.ilike(term),
            Product.short_description.ilike(term),
            Product.detailed_description.ilike(term),
            Product.brand.ilike(term),
        ]
        if allow_sku_search:
            conditions.append(Product.sku.ilike(term))
        query = query.filter(or_(*conditions))

    if sku and sku.strip() and allow_sku_search:
        query = query.filter(Product.sku.ilike(f"%{sku.strip()}%"))

    if category_slug and not category_id:
        cat_obj = db.query(Category).filter(Category.slug == category_slug.strip()).first()
        if cat_obj is not None:
            category_id = cat_obj.id
        else:
            return build_paginated([], 0, page, page_size)

    if category_id is not None:
        sub_p = db.query(product_categories.c.product_id).filter(
            product_categories.c.category_id == category_id
        )
        query = query.filter(
            or_(Product.primary_category_id == category_id, Product.id.in_(sub_p))
        )

    if brand and brand.strip():
        query = query.filter(Product.brand.ilike(brand.strip()))

    effective_col = func.coalesce(Product.discount_price, Product.regular_price)
    if min_price is not None:
        query = query.filter(effective_col >= min_price)
    if max_price is not None:
        query = query.filter(effective_col <= max_price)

    if min_rating is not None:
        query = query.filter(Product.average_rating >= min_rating)

    if discounted_only:
        query = query.filter(
            Product.discount_price.is_not(None),
            Product.discount_price < Product.regular_price,
        )

    if featured_only:
        query = query.filter(Product.is_featured.is_(True))

    if in_stock is True:
        in_stock_ids = (
            db.query(Inventory.product_id)
            .filter(Inventory.available_stock > 0)
            .distinct()
        )
        query = query.filter(Product.id.in_(in_stock_ids))
    elif in_stock is False:
        in_stock_ids = (
            db.query(Inventory.product_id)
            .filter(Inventory.available_stock > 0)
            .distinct()
        )
        query = query.filter(~Product.id.in_(in_stock_ids))

    if sort_by == "price_asc":
        query = query.order_by(effective_col.asc(), Product.id.asc())
    elif sort_by == "price_desc":
        query = query.order_by(effective_col.desc(), Product.id.desc())
    elif sort_by == "popularity":
        query = query.order_by(Product.popularity_score.desc(), Product.review_count.desc(), Product.id.desc())
    else:
        query = query.order_by(Product.created_at.desc(), Product.id.desc())

    total = query.count()
    rows = query.offset((page - 1) * page_size).limit(page_size).all()
    serialized = [serialize_product(db, p) for p in rows]
    result = build_paginated(serialized, total=total, page=page, page_size=page_size)
    cache_client.set_json(cache_key, result.model_dump(mode="json"), ttl_seconds=90)
    return result


def create_category(
    db: Session,
    payload: CategoryCreateRequest,
    *,
    actor: User,
    request_id: str,
    ip_address: str,
) -> CategoryOut:
    slug = slugify(payload.slug or payload.name)
    if db.query(Category).filter(or_(Category.name == payload.name, Category.slug == slug)).first():
        raise AppError(409, "duplicate_category", "A category with this name or slug already exists.")

    cat = Category(
        name=payload.name.strip(),
        slug=slug,
        description=payload.description.strip(),
        parent_id=payload.parent_id,
        is_active=payload.is_active,
    )
    db.add(cat)
    db.flush()

    record_audit_event(
        db,
        action_type="catalog.category_created",
        resource_type="category",
        resource_id=cat.id,
        actor=actor,
        request_id=request_id,
        ip_address=ip_address,
        metadata={"name": cat.name, "slug": cat.slug},
    )
    db.commit()
    invalidate_catalog_cache()
    return serialize_category(db, cat)


def update_category(
    db: Session,
    category_id: int,
    payload: CategoryUpdateRequest,
    *,
    actor: User,
    request_id: str,
    ip_address: str,
) -> CategoryOut:
    cat = db.query(Category).filter(Category.id == category_id).first()
    if cat is None:
        raise AppError(404, "category_not_found", "Category not found.")

    if payload.name is not None:
        cat.name = payload.name.strip()
    if payload.slug is not None:
        cat.slug = slugify(payload.slug)
    if payload.description is not None:
        cat.description = payload.description.strip()
    if payload.parent_id is not None:
        cat.parent_id = payload.parent_id
    if payload.is_active is not None:
        cat.is_active = payload.is_active

    record_audit_event(
        db,
        action_type="catalog.category_updated",
        resource_type="category",
        resource_id=cat.id,
        actor=actor,
        request_id=request_id,
        ip_address=ip_address,
    )
    db.commit()
    invalidate_catalog_cache()
    return serialize_category(db, cat)


def create_product(
    db: Session,
    payload: ProductCreateRequest,
    *,
    actor: User,
    request_id: str,
    ip_address: str,
) -> ProductOut:
    sku_clean = payload.sku.strip().upper()
    if db.query(Product).filter(Product.sku == sku_clean).first():
        raise AppError(409, "duplicate_sku", f"A product with SKU '{sku_clean}' already exists.")

    base_slug = slugify(payload.slug or payload.name)
    slug = base_slug
    suffix = 1
    while db.query(Product).filter(Product.slug == slug).first() is not None:
        suffix += 1
        slug = f"{base_slug}-{suffix}"

    product = Product(
        sku=sku_clean,
        name=payload.name.strip(),
        slug=slug,
        short_description=payload.short_description.strip(),
        detailed_description=payload.detailed_description.strip(),
        primary_category_id=payload.primary_category_id,
        brand=payload.brand.strip(),
        regular_price=quantize_money(payload.regular_price),
        discount_price=quantize_money(payload.discount_price) if payload.discount_price is not None else None,
        tax_rate=payload.tax_rate,
        currency=payload.currency.upper(),
        status=payload.status,
        is_featured=payload.is_featured,
    )
    cat_ids = set(payload.category_ids)
    if payload.primary_category_id is not None:
        cat_ids.add(payload.primary_category_id)
    if cat_ids:
        cats = db.query(Category).filter(Category.id.in_(cat_ids)).all()
        product.categories = cats

    db.add(product)
    db.flush()

    base_inv = Inventory(
        product_id=product.id,
        variant_id=None,
        available_stock=payload.stock_quantity,
        reserved_stock=0,
        sold_stock=0,
        low_stock_threshold=payload.low_stock_threshold,
    )
    db.add(base_inv)
    db.flush()

    if payload.stock_quantity > 0:
        db.add(
            InventoryMovement(
                inventory_id=base_inv.id,
                product_id=product.id,
                variant_id=None,
                movement_type="initial_stock",
                quantity_change=payload.stock_quantity,
                reason="Initial product stock creation",
                actor_id=actor.id,
            )
        )

    for idx, img in enumerate(payload.images):
        db.add(
            ProductImage(
                product_id=product.id,
                file_id=img.file_id,
                url=img.url,
                alt_text=img.alt_text or product.name,
                is_primary=img.is_primary or idx == 0,
                sort_order=img.sort_order if img.sort_order else idx,
            )
        )

    for var_in in payload.variants:
        v_obj = ProductVariant(
            product_id=product.id,
            sku=var_in.sku.strip().upper(),
            name=var_in.name.strip(),
            option_name=var_in.option_name.strip(),
            option_value=var_in.option_value.strip(),
            price_override=quantize_money(var_in.price_override) if var_in.price_override else None,
            is_active=var_in.is_active,
        )
        db.add(v_obj)
        db.flush()
        v_inv = Inventory(
            product_id=product.id,
            variant_id=v_obj.id,
            available_stock=var_in.stock_quantity,
            reserved_stock=0,
            sold_stock=0,
            low_stock_threshold=payload.low_stock_threshold,
        )
        db.add(v_inv)

    for attr_in in payload.attributes:
        db.add(
            ProductAttribute(
                product_id=product.id,
                attribute_name=attr_in.attribute_name.strip(),
                attribute_value=attr_in.attribute_value.strip(),
            )
        )

    record_audit_event(
        db,
        action_type="catalog.product_created",
        resource_type="product",
        resource_id=product.id,
        actor=actor,
        request_id=request_id,
        ip_address=ip_address,
        metadata={"sku": product.sku, "name": product.name},
    )
    db.commit()
    db.refresh(product)
    invalidate_catalog_cache()
    return serialize_product(db, product)


def update_product(
    db: Session,
    product_id: int,
    payload: ProductUpdateRequest,
    *,
    actor: User,
    request_id: str,
    ip_address: str,
) -> ProductOut:
    product = db.query(Product).filter(Product.id == product_id, Product.deleted_at.is_(None)).first()
    if product is None:
        raise AppError(404, "product_not_found", "Product not found.")

    if payload.sku is not None:
        new_sku = payload.sku.strip().upper()
        conflict = db.query(Product).filter(Product.sku == new_sku, Product.id != product.id).first()
        if conflict:
            raise AppError(409, "duplicate_sku", f"SKU '{new_sku}' is already in use.")
        product.sku = new_sku

    if payload.name is not None:
        product.name = payload.name.strip()
    if payload.slug is not None:
        product.slug = slugify(payload.slug)
    if payload.short_description is not None:
        product.short_description = payload.short_description.strip()
    if payload.detailed_description is not None:
        product.detailed_description = payload.detailed_description.strip()
    if payload.primary_category_id is not None:
        product.primary_category_id = payload.primary_category_id
    if payload.brand is not None:
        product.brand = payload.brand.strip()
    if payload.regular_price is not None:
        product.regular_price = quantize_money(payload.regular_price)
    if payload.clear_discount_price:
        product.discount_price = None
    elif payload.discount_price is not None:
        if payload.discount_price <= Decimal("0.00"):
            product.discount_price = None
        else:
            if payload.discount_price >= product.regular_price:
                raise AppError(400, "invalid_discount_price", "Discount price must be lower than regular price.")
            product.discount_price = quantize_money(payload.discount_price)
    if payload.tax_rate is not None:
        product.tax_rate = payload.tax_rate
    if payload.currency is not None:
        product.currency = payload.currency.upper()
    if payload.status is not None:
        product.status = payload.status
    if payload.is_featured is not None:
        product.is_featured = payload.is_featured

    if payload.category_ids is not None:
        cids = set(payload.category_ids)
        if product.primary_category_id:
            cids.add(product.primary_category_id)
        product.categories = db.query(Category).filter(Category.id.in_(cids)).all() if cids else []

    if payload.stock_quantity is not None:
        inv = (
            db.query(Inventory)
            .filter(Inventory.product_id == product.id, Inventory.variant_id.is_(None))
            .first()
        )
        if inv is None:
            inv = Inventory(product_id=product.id, variant_id=None, available_stock=payload.stock_quantity)
            db.add(inv)
            db.flush()
        delta = payload.stock_quantity - inv.available_stock
        inv.available_stock = payload.stock_quantity
        if delta != 0:
            db.add(
                InventoryMovement(
                    inventory_id=inv.id,
                    product_id=product.id,
                    movement_type="manual_adjustment",
                    quantity_change=delta,
                    reason="Product edit stock update",
                    actor_id=actor.id,
                )
            )

    if payload.images is not None:
        db.query(ProductImage).filter(ProductImage.product_id == product.id).delete()
        for idx, img in enumerate(payload.images):
            db.add(
                ProductImage(
                    product_id=product.id,
                    file_id=img.file_id,
                    url=img.url,
                    alt_text=img.alt_text or product.name,
                    is_primary=img.is_primary or idx == 0,
                    sort_order=img.sort_order if img.sort_order else idx,
                )
            )

    if payload.attributes is not None:
        db.query(ProductAttribute).filter(ProductAttribute.product_id == product.id).delete()
        for attr in payload.attributes:
            db.add(
                ProductAttribute(
                    product_id=product.id,
                    attribute_name=attr.attribute_name.strip(),
                    attribute_value=attr.attribute_value.strip(),
                )
            )

    record_audit_event(
        db,
        action_type="catalog.product_updated",
        resource_type="product",
        resource_id=product.id,
        actor=actor,
        request_id=request_id,
        ip_address=ip_address,
        metadata={"sku": product.sku, "status": product.status},
    )
    db.commit()
    db.refresh(product)
    invalidate_catalog_cache()
    return serialize_product(db, product)


def deactivate_or_delete_product(
    db: Session,
    product_id: int,
    *,
    actor: User,
    request_id: str,
    ip_address: str,
) -> None:
    product = db.query(Product).filter(Product.id == product_id, Product.deleted_at.is_(None)).first()
    if product is None:
        raise AppError(404, "product_not_found", "Product not found.")
    product.status = "inactive"
    product.deleted_at = utc_now()

    record_audit_event(
        db,
        action_type="catalog.product_deactivated",
        resource_type="product",
        resource_id=product.id,
        actor=actor,
        request_id=request_id,
        ip_address=ip_address,
        metadata={"sku": product.sku},
    )
    db.commit()
    invalidate_catalog_cache()


def recalculate_product_rating(db: Session, product_id: int) -> None:
    stats = (
        db.query(func.count(ProductReview.id), func.avg(ProductReview.rating))
        .filter(
            ProductReview.product_id == product_id,
            ProductReview.moderation_status == "approved",
        )
        .first()
    )
    count = int(stats[0] or 0)
    avg_val = Decimal(str(stats[1] or 0)).quantize(Decimal("0.01"))
    product = db.query(Product).filter(Product.id == product_id).first()
    if product is not None:
        product.review_count = count
        product.average_rating = avg_val
        db.flush()
        invalidate_catalog_cache()
