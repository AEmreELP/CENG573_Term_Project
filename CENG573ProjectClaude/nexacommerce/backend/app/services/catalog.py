"""Product search and management."""
import re
from decimal import Decimal

from sqlalchemy import Select, exists, func, or_, select
from sqlalchemy.orm import Session

from app.core import redis
from app.core.errors import Conflict, Invalid, NotFound
from app.core.security import now
from app.models import (Category, Inventory, Product, ProductAttribute, ProductImage, ProductReview, ProductVariant,
                        User, product_categories)
from app.repositories.common import like, paginate
from app.services import audit, pricing

PRICE = func.coalesce(Product.discount_price, Product.price)


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:200] or "item"


def unique_slug(db: Session, name: str) -> str:
    base, slug, n = slugify(name), slugify(name), 2
    while db.scalar(select(Product.id).where(Product.slug == slug)):
        slug, n = f"{base}-{n}", n + 1
    return slug


def search_statement(*, q=None, category=None, brand=None, min_price: Decimal | None = None,
                     max_price: Decimal | None = None, in_stock=None, min_rating=None, discounted=None,
                     featured=None, sort="newest", staff=False, status=None) -> Select:
    stmt = select(Product).where(Product.deleted_at.is_(None))
    if not staff:
        stmt = stmt.where(Product.status == "active")
    elif status:
        stmt = stmt.where(Product.status == status)
    if q:
        fields = [Product.name.ilike(like(q)), Product.description.ilike(like(q)),
                  Product.short_description.ilike(like(q))]
        if staff:
            fields.append(Product.sku.ilike(like(q)))
        stmt = stmt.where(or_(*fields))
    if category:
        stmt = stmt.where(exists(select(1).select_from(product_categories.join(Category)).where(
            product_categories.c.product_id == Product.id, Category.slug == category)))
    if brand:
        stmt = stmt.where(Product.brand == brand)
    if min_price is not None:
        stmt = stmt.where(PRICE >= min_price)
    if max_price is not None:
        stmt = stmt.where(PRICE <= max_price)
    if in_stock is not None:
        has = exists().where(Inventory.product_id == Product.id, Inventory.on_hand - Inventory.reserved > 0)
        stmt = stmt.where(has if in_stock else ~has)
    if min_rating is not None:
        stmt = stmt.where(Product.rating_avg >= min_rating)
    if discounted:
        stmt = stmt.where(Product.discount_price.is_not(None))
    if featured:
        stmt = stmt.where(Product.is_featured)
    order = {"price_asc": PRICE.asc(), "price_desc": PRICE.desc(), "newest": Product.created_at.desc(),
             "popular": Product.sales_count.desc(), "rating": Product.rating_avg.desc()}[sort]
    return stmt.order_by(order, Product.id.desc())


def serialize(db: Session, p: Product, promotions, detail: bool = False, staff: bool = False) -> dict:
    rows = db.scalars(select(Inventory).where(Inventory.product_id == p.id)).all()
    stock = {r.variant_id: r.available for r in rows}
    active = [v for v in p.variants if v.is_active]
    total = sum(stock.get(v.id, 0) for v in active) if active else stock.get(None, 0)
    price = pricing.unit_price(p, None, promotions)
    data = {"id": p.id, "sku": p.sku, "name": p.name, "slug": p.slug, "short_description": p.short_description,
            "brand": p.brand, "regular_price": str(p.price), "price": str(price),
            "discount_price": str(p.discount_price) if p.discount_price is not None else None,
            "currency": p.currency, "status": p.status, "is_featured": p.is_featured,
            "rating_avg": float(p.rating_avg), "review_count": p.review_count, "stock": total,
            "has_variants": bool(active), "image_url": p.images[0].url if p.images else None,
            "categories": [{"id": c.id, "name": c.name, "slug": c.slug} for c in p.categories],
            "created_at": p.created_at.isoformat(), "updated_at": p.updated_at.isoformat()}
    if detail:
        data.update(
            description=p.description,
            # Staff edit the stored override (empty = default); shoppers see the effective rate.
            tax_rate=(None if p.tax_rate is None else str(p.tax_rate)) if staff else str(pricing.tax_rate(db, p)),
            images=[{"id": i.id, "url": i.url, "alt": i.alt_text, "position": i.position} for i in p.images],
            variants=[{"id": v.id, "sku": v.sku, "name": v.name, "price_delta": str(v.price_delta),
                       "price": str(pricing.unit_price(p, v, promotions)), "stock": stock.get(v.id, 0),
                       "is_active": v.is_active} for v in (p.variants if staff else active)],
            attributes={a.name: a.value for a in p.attributes})
    return data


def list_products(db: Session, page: int, page_size: int, staff: bool = False, **filters) -> dict:
    cacheable = not staff and not filters.get("q")
    key = f"products:{page}:{page_size}:{sorted((k, str(v)) for k, v in filters.items() if v is not None)}"
    if cacheable and (hit := redis.cache_get(key)):
        return hit
    promotions = pricing.active_promotions(db)
    result = paginate(db, search_statement(staff=staff, **filters), page, page_size,
                      lambda p: serialize(db, p, promotions, staff=staff))
    if cacheable:
        redis.cache_set(key, result, ttl=30)
    return result


def public_product(db: Session, ident: str) -> Product:
    column = Product.id if ident.isdigit() else Product.slug
    value = int(ident) if ident.isdigit() else ident
    if isinstance(value, int) and value > 2**31 - 1:
        raise NotFound("Product was not found.")
    product = db.scalar(select(Product).where(column == value, Product.status == "active", Product.deleted_at.is_(None)))
    if not product:
        raise NotFound("Product was not found.")
    return product


def related(db: Session, product: Product, limit: int = 4) -> list[Product]:
    ids = [c.id for c in product.categories]
    return list(db.scalars(
        search_statement(sort="popular").where(Product.id != product.id, exists().where(
            product_categories.c.product_id == Product.id, product_categories.c.category_id.in_(ids))).limit(limit)))


def recalc_rating(db: Session, product_id: int) -> None:
    db.flush()
    avg, count = db.execute(select(func.coalesce(func.avg(ProductReview.rating), 0), func.count())
                            .where(ProductReview.product_id == product_id, ProductReview.status == "approved")).one()
    product = db.get(Product, product_id)
    product.rating_avg, product.review_count = round(Decimal(avg), 2), count
    redis.invalidate_catalog()


def save_product(db: Session, actor: User, data: dict, product: Product | None = None) -> Product:
    created = product is None
    category_ids = data.pop("category_ids", None)
    attributes = data.pop("attributes", None)
    variants = data.pop("variants", None)
    images = data.pop("images", None)
    stock = data.pop("initial_stock", None)
    if created:
        if db.scalar(select(Product.id).where(Product.sku == data["sku"])):
            raise Conflict("A product with this SKU already exists.", code="duplicate_sku")
        product = Product(slug=unique_slug(db, data["name"]), categories=[], images=[], variants=[], attributes=[])
        db.add(product)
    for key, value in data.items():
        setattr(product, key, value)
    if product.discount_price is not None and product.discount_price >= product.price:
        raise Invalid("The discount price must be below the regular price.")
    if category_ids is not None:
        found = db.scalars(select(Category).where(Category.id.in_(category_ids))).all()
        if len(found) != len(set(category_ids)):
            raise Invalid("Unknown category.")
        product.categories = list(found)
    if attributes is not None:
        product.attributes.clear()
        db.flush()
        product.attributes.extend(ProductAttribute(name=k[:80], value=v[:200]) for k, v in attributes.items())
    if images is not None:
        product.images = [ProductImage(url=i["url"], file_id=i.get("file_id"), alt_text=i.get("alt_text", ""),
                                       position=n) for n, i in enumerate(images)]
    db.flush()
    if created:
        db.add(Inventory(product_id=product.id, on_hand=stock or 0, reserved=0, sold=0))
    if variants is not None:
        existing = {v.sku: v for v in product.variants}
        for spec in variants:
            stock_value = spec.pop("initial_stock", 0)
            variant = existing.get(spec["sku"])
            if variant:
                for key, value in spec.items():
                    setattr(variant, key, value)
            else:
                variant = ProductVariant(**spec)
                product.variants.append(variant)
                db.flush()
                db.add(Inventory(product_id=product.id, variant_id=variant.id, on_hand=stock_value, reserved=0, sold=0))
        kept = {s["sku"] for s in variants}
        for sku, variant in existing.items():
            if sku not in kept:
                variant.is_active = False
    db.flush()
    db.refresh(product)
    audit.record(db, actor, "product.create" if created else "product.update", "product", product.id)
    return product


def deactivate(db: Session, actor: User, product: Product) -> None:
    """Soft delete: order history keeps referring to the row."""
    product.status, product.deleted_at = "inactive", now()
    audit.record(db, actor, "product.delete", "product", product.id)
