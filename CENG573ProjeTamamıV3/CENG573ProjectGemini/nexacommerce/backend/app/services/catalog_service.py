from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.exceptions import ConflictError, NotFoundError
from app.core.redis_client import cache_manager
from app.models.catalog import (
    Category,
    Inventory,
    InventoryMovement,
    Product,
    ProductAttribute,
    ProductCategory,
    ProductImage,
    ProductReview,
    ProductVariant,
)
from app.models.iam import User
from app.schemas.catalog import (
    CategoryCreateRequest,
    CategoryResponse,
    CategoryUpdateRequest,
    ProductAttributeSchema,
    ProductCardResponse,
    ProductCreateRequest,
    ProductDetailResponse,
    ProductImageSchema,
    ProductUpdateRequest,
    ProductVariantSchema,
)
from app.schemas.common import PaginatedResponse, PaginationMeta
from app.services.audit_service import record_audit_event
from app.services.inventory_service import get_product_total_available_stock


def slugify(text: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9\s-]", "", text.strip().lower())
    return re.sub(r"[\s_-]+", "-", cleaned).strip("-")


def _variant_effective_price(product: Product, variant: ProductVariant) -> Decimal:
    if variant.regular_price_override is not None:
        return Decimal(variant.regular_price_override)
    return (product.effective_price + Decimal(variant.price_adjustment)).quantize(Decimal("0.01"))


def _build_product_card(db: Session, product: Product) -> ProductCardResponse:
    avail = get_product_total_available_stock(db, product)
    primary_img = None
    if product.images:
        prim = next((img for img in product.images if img.is_primary), product.images[0])
        primary_img = prim.url
    cat = product.primary_category
    return ProductCardResponse(
        id=product.id,
        sku=product.sku,
        name=product.name,
        slug=product.slug,
        short_description=product.short_description,
        brand=product.brand,
        category_id=cat.id if cat else product.primary_category_id,
        category_name=cat.name if cat else None,
        category_slug=cat.slug if cat else None,
        regular_price=Decimal(product.regular_price),
        discount_price=Decimal(product.discount_price) if product.discount_price is not None else None,
        effective_price=product.effective_price,
        currency=product.currency,
        tax_rate=Decimal(product.tax_rate),
        status=product.status,
        is_featured=product.is_featured,
        available_stock=avail,
        in_stock=avail > 0 and product.status == "active",
        average_rating=Decimal(product.average_rating),
        review_count=product.review_count,
        sold_count=product.sold_count,
        primary_image=primary_img,
        created_at=product.created_at,
    )


def list_categories(db: Session, include_inactive: bool = False) -> list[CategoryResponse]:
    cache_key = f"catalog:categories:{include_inactive}"
    cached = cache_manager.get_json(cache_key)
    if cached is not None:
        return [CategoryResponse.model_validate(item) for item in cached]

    stmt = select(Category).order_by(Category.sort_order.asc(), Category.name.asc())
    if not include_inactive:
        stmt = stmt.where(Category.is_active.is_(True))
    cats = db.scalars(stmt).all()

    counts_rows = db.execute(
        select(Product.primary_category_id, func.count(Product.id))
        .where(Product.deleted_at.is_(None), Product.status == "active")
        .group_by(Product.primary_category_id)
    ).all()
    counts_map = {cid: int(cnt) for cid, cnt in counts_rows if cid is not None}

    result = [
        CategoryResponse(
            id=c.id,
            parent_id=c.parent_id,
            name=c.name,
            slug=c.slug,
            description=c.description,
            image_url=c.image_url,
            is_active=c.is_active,
            sort_order=c.sort_order,
            product_count=counts_map.get(c.id, 0),
        )
        for c in cats
    ]
    cache_manager.set_json(cache_key, [r.model_dump() for r in result], ttl_seconds=300)
    return result


def get_category(db: Session, category_ref: str) -> CategoryResponse:
    if category_ref.isdigit():
        cat = db.get(Category, int(category_ref))
    else:
        cat = db.scalar(select(Category).where(Category.slug == category_ref))
    if cat is None:
        raise NotFoundError("Category not found.")
    cnt = int(
        db.scalar(
            select(func.count(Product.id)).where(
                Product.primary_category_id == cat.id,
                Product.deleted_at.is_(None),
                Product.status == "active",
            )
        )
        or 0
    )
    return CategoryResponse(
        id=cat.id,
        parent_id=cat.parent_id,
        name=cat.name,
        slug=cat.slug,
        description=cat.description,
        image_url=cat.image_url,
        is_active=cat.is_active,
        sort_order=cat.sort_order,
        product_count=cnt,
    )


def create_category(db: Session, payload: CategoryCreateRequest, actor: User, ip: str | None = None) -> CategoryResponse:
    slug = slugify(payload.slug or payload.name)
    if db.scalar(select(Category).where(Category.slug == slug)) is not None:
        raise ConflictError("A category with this slug already exists.")
    cat = Category(
        parent_id=payload.parent_id,
        name=payload.name.strip(),
        slug=slug,
        description=payload.description,
        image_url=payload.image_url,
        is_active=payload.is_active,
        sort_order=payload.sort_order,
    )
    db.add(cat)
    db.flush()
    record_audit_event(
        db,
        action_type="category.created",
        resource_type="category",
        resource_id=cat.id,
        actor=actor,
        ip_address=ip,
        metadata={"name": cat.name, "slug": cat.slug},
    )
    db.commit()
    db.refresh(cat)
    cache_manager.invalidate_prefix("catalog:")
    return get_category(db, str(cat.id))


def update_category(
    db: Session, category_id: int, payload: CategoryUpdateRequest, actor: User, ip: str | None = None
) -> CategoryResponse:
    cat = db.get(Category, category_id)
    if cat is None:
        raise NotFoundError("Category not found.")
    updates = payload.model_dump(exclude_unset=True)
    if "slug" in updates and updates["slug"]:
        new_slug = slugify(str(updates["slug"]))
        clash = db.scalar(select(Category).where(Category.slug == new_slug, Category.id != category_id))
        if clash is not None:
            raise ConflictError("Another category already uses this slug.")
        updates["slug"] = new_slug
    for k, v in updates.items():
        setattr(cat, k, v)

    record_audit_event(
        db,
        action_type="category.updated",
        resource_type="category",
        resource_id=cat.id,
        actor=actor,
        ip_address=ip,
    )
    db.commit()
    cache_manager.invalidate_prefix("catalog:")
    return get_category(db, str(cat.id))


def search_and_list_products(
    db: Session,
    *,
    q: str | None = None,
    sku: str | None = None,
    allow_sku_search: bool = False,
    category_id: int | None = None,
    category_slug: str | None = None,
    brand: str | None = None,
    min_price: Decimal | None = None,
    max_price: Decimal | None = None,
    in_stock: bool | None = None,
    min_rating: Decimal | None = None,
    discounted_only: bool = False,
    featured_only: bool = False,
    include_inactive: bool = False,
    status_filter: str | None = None,
    sort_by: str = "newest",
    page: int = 1,
    page_size: int = 12,
) -> PaginatedResponse[ProductCardResponse]:
    cache_raw = f"{q}|{sku}|{allow_sku_search}|{category_id}|{category_slug}|{brand}|{min_price}|{max_price}|{in_stock}|{min_rating}|{discounted_only}|{featured_only}|{include_inactive}|{status_filter}|{sort_by}|{page}|{page_size}"
    cache_key = "catalog:list:" + hashlib.sha256(cache_raw.encode("utf-8")).hexdigest()[:24]
    if not include_inactive:
        cached = cache_manager.get_json(cache_key)
        if cached is not None:
            return PaginatedResponse[ProductCardResponse].model_validate(cached)

    price_expr = func.coalesce(Product.discount_price, Product.regular_price)
    stmt = (
        select(Product)
        .options(
            selectinload(Product.images),
            selectinload(Product.primary_category),
            selectinload(Product.inventory_records),
        )
        .where(Product.deleted_at.is_(None))
    )

    if status_filter:
        stmt = stmt.where(Product.status == status_filter)
    elif not include_inactive:
        stmt = stmt.where(Product.status == "active")

    if q and q.strip():
        pattern = f"%{q.strip()}%"
        clauses = [
            Product.name.ilike(pattern),
            Product.short_description.ilike(pattern),
            Product.detailed_description.ilike(pattern),
            Product.brand.ilike(pattern),
        ]
        if allow_sku_search:
            clauses.append(Product.sku.ilike(pattern))
        stmt = stmt.where(or_(*clauses))

    if sku and sku.strip() and allow_sku_search:
        stmt = stmt.where(Product.sku.ilike(f"%{sku.strip()}%"))

    resolved_cat_id = category_id
    if resolved_cat_id is None and category_slug:
        cat_obj = db.scalar(select(Category).where(Category.slug == category_slug))
        if cat_obj is not None:
            resolved_cat_id = cat_obj.id
        else:
            return PaginatedResponse(
                items=[],
                meta=PaginationMeta.create(page=page, page_size=page_size, total_items=0),
            )

    if resolved_cat_id is not None:
        sub_links = select(ProductCategory.product_id).where(ProductCategory.category_id == resolved_cat_id)
        stmt = stmt.where(
            or_(Product.primary_category_id == resolved_cat_id, Product.id.in_(sub_links))
        )

    if brand and brand.strip():
        stmt = stmt.where(Product.brand.ilike(brand.strip()))

    if min_price is not None:
        stmt = stmt.where(price_expr >= min_price)
    if max_price is not None:
        stmt = stmt.where(price_expr <= max_price)
    if min_rating is not None:
        stmt = stmt.where(Product.average_rating >= min_rating)
    if discounted_only:
        stmt = stmt.where(Product.discount_price.is_not(None), Product.discount_price < Product.regular_price)
    if featured_only:
        stmt = stmt.where(Product.is_featured.is_(True))

    if in_stock is True:
        stock_sub = (
            select(Inventory.product_id)
            .group_by(Inventory.product_id)
            .having(func.sum(Inventory.available_stock) > 0)
        )
        stmt = stmt.where(Product.id.in_(stock_sub))
    elif in_stock is False:
        stock_sub = (
            select(Inventory.product_id)
            .group_by(Inventory.product_id)
            .having(func.sum(Inventory.available_stock) > 0)
        )
        stmt = stmt.where(~Product.id.in_(stock_sub))

    if sort_by == "price_asc":
        stmt = stmt.order_by(price_expr.asc(), Product.id.asc())
    elif sort_by == "price_desc":
        stmt = stmt.order_by(price_expr.desc(), Product.id.asc())
    elif sort_by == "popularity":
        stmt = stmt.order_by(Product.sold_count.desc(), Product.review_count.desc(), Product.id.desc())
    elif sort_by == "rating_desc":
        stmt = stmt.order_by(Product.average_rating.desc(), Product.review_count.desc())
    else:
        stmt = stmt.order_by(Product.created_at.desc(), Product.id.desc())

    count_stmt = select(func.count()).select_from(stmt.order_by(None).subquery())
    total_items = int(db.scalar(count_stmt) or 0)

    products = db.scalars(stmt.offset((page - 1) * page_size).limit(page_size)).all()
    cards = [_build_product_card(db, p) for p in products]

    resp = PaginatedResponse(
        items=cards,
        meta=PaginationMeta.create(page=page, page_size=page_size, total_items=total_items),
    )
    if not include_inactive:
        cache_manager.set_json(cache_key, resp.model_dump(mode="json"), ttl_seconds=180)
    return resp


def get_product_detail(db: Session, product_ref: str, include_inactive: bool = False) -> ProductDetailResponse:
    stmt = (
        select(Product)
        .options(
            selectinload(Product.images),
            selectinload(Product.variants).selectinload(ProductVariant.inventory_record),
            selectinload(Product.attributes),
            selectinload(Product.primary_category),
            selectinload(Product.category_links).selectinload(ProductCategory.category),
            selectinload(Product.inventory_records),
        )
        .where(Product.deleted_at.is_(None))
    )
    if product_ref.isdigit():
        stmt = stmt.where(Product.id == int(product_ref))
    else:
        stmt = stmt.where(Product.slug == product_ref)

    product = db.scalar(stmt)
    if product is None or (not include_inactive and product.status != "active"):
        raise NotFoundError("Product not found.")

    card = _build_product_card(db, product)
    variants_out: list[ProductVariantSchema] = []
    for v in product.variants:
        v_stock = v.inventory_record.available_stock if v.inventory_record else card.available_stock
        variants_out.append(
            ProductVariantSchema(
                id=v.id,
                sku=v.sku,
                name=v.name,
                option_name=v.option_name,
                option_value=v.option_value,
                price_adjustment=Decimal(v.price_adjustment),
                regular_price_override=Decimal(v.regular_price_override) if v.regular_price_override is not None else None,
                effective_price=_variant_effective_price(product, v),
                available_stock=v_stock,
                is_active=v.is_active,
            )
        )

    categories_out = [
        CategoryResponse(
            id=link.category.id,
            parent_id=link.category.parent_id,
            name=link.category.name,
            slug=link.category.slug,
            description=link.category.description,
            image_url=link.category.image_url,
            is_active=link.category.is_active,
            sort_order=link.category.sort_order,
        )
        for link in product.category_links
        if link.category
    ]

    related_stmt = (
        select(Product)
        .options(
            selectinload(Product.images),
            selectinload(Product.primary_category),
            selectinload(Product.inventory_records),
        )
        .where(
            Product.deleted_at.is_(None),
            Product.status == "active",
            Product.id != product.id,
        )
    )
    if product.primary_category_id is not None:
        related_stmt = related_stmt.where(Product.primary_category_id == product.primary_category_id)
    related_rows = db.scalars(related_stmt.order_by(Product.sold_count.desc()).limit(4)).all()

    return ProductDetailResponse(
        **card.model_dump(),
        detailed_description=product.detailed_description,
        images=[ProductImageSchema.model_validate(img) for img in product.images],
        variants=variants_out,
        attributes=[ProductAttributeSchema.model_validate(attr) for attr in product.attributes],
        categories=categories_out,
        related_products=[_build_product_card(db, rp) for rp in related_rows],
        updated_at=product.updated_at,
    )


def create_product(db: Session, payload: ProductCreateRequest, actor: User, ip: str | None = None) -> ProductDetailResponse:
    sku_norm = payload.sku.strip().upper()
    if db.scalar(select(Product).where(Product.sku == sku_norm)) is not None:
        raise ConflictError(f"Product SKU '{sku_norm}' already exists.")

    base_slug = slugify(payload.slug or payload.name)
    slug = base_slug
    idx = 2
    while db.scalar(select(Product).where(Product.slug == slug)) is not None:
        slug = f"{base_slug}-{idx}"
        idx += 1

    product = Product(
        sku=sku_norm,
        name=payload.name.strip(),
        slug=slug,
        short_description=payload.short_description.strip(),
        detailed_description=payload.detailed_description.strip(),
        primary_category_id=payload.primary_category_id,
        brand=payload.brand.strip(),
        regular_price=payload.regular_price,
        discount_price=payload.discount_price,
        tax_rate=payload.tax_rate,
        currency=payload.currency.upper(),
        status=payload.status,
        is_featured=payload.is_featured,
    )
    db.add(product)
    db.flush()

    cat_ids = set(payload.category_ids)
    if payload.primary_category_id is not None:
        cat_ids.add(payload.primary_category_id)
    for cid in cat_ids:
        if db.get(Category, cid) is not None:
            db.add(
                ProductCategory(
                    product_id=product.id,
                    category_id=cid,
                    is_primary=(cid == payload.primary_category_id),
                )
            )

    for idx_img, img in enumerate(payload.images):
        db.add(
            ProductImage(
                product_id=product.id,
                file_id=img.file_id,
                url=img.url,
                alt_text=img.alt_text or product.name,
                is_primary=img.is_primary or (idx_img == 0),
                sort_order=img.sort_order if img.sort_order else idx_img,
            )
        )

    for idx_attr, attr in enumerate(payload.attributes):
        db.add(
            ProductAttribute(
                product_id=product.id,
                attribute_name=attr.attribute_name,
                attribute_value=attr.attribute_value,
                sort_order=attr.sort_order or idx_attr,
            )
        )

    if payload.variants:
        for v in payload.variants:
            v_sku = v.sku.strip().upper()
            if db.scalar(select(ProductVariant).where(ProductVariant.sku == v_sku)) is not None:
                raise ConflictError(f"Variant SKU '{v_sku}' already exists.")
            variant = ProductVariant(
                product_id=product.id,
                sku=v_sku,
                name=v.name.strip(),
                option_name=v.option_name.strip(),
                option_value=v.option_value.strip(),
                price_adjustment=v.price_adjustment,
                regular_price_override=v.regular_price_override,
                is_active=v.is_active,
            )
            db.add(variant)
            db.flush()
            inv = Inventory(
                product_id=product.id,
                variant_id=variant.id,
                available_stock=v.initial_stock,
                low_stock_threshold=payload.low_stock_threshold,
            )
            db.add(inv)
            db.flush()
            db.add(
                InventoryMovement(
                    inventory_id=inv.id,
                    movement_type="replenishment",
                    quantity_delta=v.initial_stock,
                    available_after=v.initial_stock,
                    reserved_after=0,
                    sold_after=0,
                    reference_type="product_create",
                    reference_id=str(product.id),
                    reason="Initial variant stock",
                    actor_id=actor.id,
                )
            )
    else:
        inv = Inventory(
            product_id=product.id,
            variant_id=None,
            available_stock=payload.initial_stock,
            low_stock_threshold=payload.low_stock_threshold,
        )
        db.add(inv)
        db.flush()
        db.add(
            InventoryMovement(
                inventory_id=inv.id,
                movement_type="replenishment",
                quantity_delta=payload.initial_stock,
                available_after=payload.initial_stock,
                reserved_after=0,
                sold_after=0,
                reference_type="product_create",
                reference_id=str(product.id),
                reason="Initial product stock",
                actor_id=actor.id,
            )
        )

    record_audit_event(
        db,
        action_type="product.created",
        resource_type="product",
        resource_id=product.id,
        actor=actor,
        ip_address=ip,
        metadata={"sku": product.sku, "name": product.name},
    )
    db.commit()
    cache_manager.invalidate_prefix("catalog:")
    return get_product_detail(db, str(product.id), include_inactive=True)


def update_product(
    db: Session,
    product_id: int,
    payload: ProductUpdateRequest,
    actor: User,
    ip: str | None = None,
) -> ProductDetailResponse:
    product = db.scalar(select(Product).where(Product.id == product_id, Product.deleted_at.is_(None)))
    if product is None:
        raise NotFoundError("Product not found.")

    data = payload.model_dump(exclude_unset=True)
    if "sku" in data and data["sku"]:
        new_sku = str(data["sku"]).strip().upper()
        if db.scalar(select(Product).where(Product.sku == new_sku, Product.id != product_id)) is not None:
            raise ConflictError(f"SKU '{new_sku}' is already in use.")
        product.sku = new_sku

    if "slug" in data and data["slug"]:
        new_slug = slugify(str(data["slug"]))
        if db.scalar(select(Product).where(Product.slug == new_slug, Product.id != product_id)) is not None:
            raise ConflictError("Slug is already in use.")
        product.slug = new_slug

    for field in (
        "name",
        "short_description",
        "detailed_description",
        "primary_category_id",
        "brand",
        "regular_price",
        "tax_rate",
        "status",
        "is_featured",
    ):
        if field in data and data[field] is not None:
            setattr(product, field, data[field])

    if payload.clear_discount_price:
        product.discount_price = None
    elif "discount_price" in data:
        if data["discount_price"] is not None and Decimal(data["discount_price"]) >= Decimal(product.regular_price):
            raise ConflictError("Discount price must be lower than regular price.")
        product.discount_price = data["discount_price"]

    if payload.category_ids is not None:
        db.query(ProductCategory).where(ProductCategory.product_id == product.id).delete()
        cat_set = set(payload.category_ids)
        if product.primary_category_id:
            cat_set.add(product.primary_category_id)
        for cid in cat_set:
            if db.get(Category, cid) is not None:
                db.add(
                    ProductCategory(
                        product_id=product.id,
                        category_id=cid,
                        is_primary=(cid == product.primary_category_id),
                    )
                )

    if payload.images is not None:
        db.query(ProductImage).where(ProductImage.product_id == product.id).delete()
        for idx_img, img in enumerate(payload.images):
            db.add(
                ProductImage(
                    product_id=product.id,
                    file_id=img.file_id,
                    url=img.url,
                    alt_text=img.alt_text or product.name,
                    is_primary=img.is_primary or (idx_img == 0),
                    sort_order=img.sort_order or idx_img,
                )
            )

    if payload.attributes is not None:
        db.query(ProductAttribute).where(ProductAttribute.product_id == product.id).delete()
        for idx_attr, attr in enumerate(payload.attributes):
            db.add(
                ProductAttribute(
                    product_id=product.id,
                    attribute_name=attr.attribute_name,
                    attribute_value=attr.attribute_value,
                    sort_order=attr.sort_order or idx_attr,
                )
            )

    record_audit_event(
        db,
        action_type="product.updated",
        resource_type="product",
        resource_id=product.id,
        actor=actor,
        ip_address=ip,
        metadata={"sku": product.sku},
    )
    db.commit()
    cache_manager.invalidate_prefix("catalog:")
    return get_product_detail(db, str(product.id), include_inactive=True)


def deactivate_or_delete_product(
    db: Session, product_id: int, actor: User, soft_delete: bool = False, ip: str | None = None
) -> None:
    product = db.scalar(select(Product).where(Product.id == product_id, Product.deleted_at.is_(None)))
    if product is None:
        raise NotFoundError("Product not found.")
    product.status = "inactive"
    if soft_delete:
        product.deleted_at = datetime.now(timezone.utc)

    record_audit_event(
        db,
        action_type="product.deactivated",
        resource_type="product",
        resource_id=product.id,
        actor=actor,
        ip_address=ip,
        metadata={"sku": product.sku, "soft_delete": soft_delete},
    )
    db.commit()
    cache_manager.invalidate_prefix("catalog:")


def recalculate_product_rating(db: Session, product_id: int) -> None:
    avg_val, count_val = db.execute(
        select(func.coalesce(func.avg(ProductReview.rating), 0), func.count(ProductReview.id)).where(
            ProductReview.product_id == product_id,
            ProductReview.moderation_status == "approved",
            ProductReview.deleted_at.is_(None),
        )
    ).one()
    product = db.get(Product, product_id)
    if product is not None:
        product.average_rating = Decimal(str(round(float(avg_val or 0), 2)))
        product.review_count = int(count_val or 0)
        db.flush()
    cache_manager.invalidate_prefix("catalog:")
