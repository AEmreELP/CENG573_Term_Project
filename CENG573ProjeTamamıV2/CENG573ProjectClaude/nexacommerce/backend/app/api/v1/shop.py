"""Public catalog, reviews and shopping cart."""
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, Header, Query, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import Page, current_user, optional_user, paging
from app.core import redis
from app.core.db import get_db
from app.core.errors import Conflict, Forbidden, NotFound
from app.models import Category, Order, OrderItem, Product, ProductReview, User
from app.repositories.common import get_or_404, paginate
from app.schemas import common as s
from app.schemas.responses import CartOut, ProductOut
from app.services import app_settings, audit, cart as carts, catalog, pricing
from app.services.reports import PAID

router = APIRouter()
Sort = Literal["price_asc", "price_desc", "newest", "popular", "rating"]


def filters(q: str | None = Query(None, max_length=100), category: str | None = Query(None, max_length=120),
            brand: str | None = Query(None, max_length=100), min_price: Decimal | None = Query(None, ge=0, le=10**9),
            max_price: Decimal | None = Query(None, ge=0, le=10**9), in_stock: bool | None = None,
            min_rating: float | None = Query(None, ge=0, le=5), discounted: bool | None = None,
            featured: bool | None = None, sort: Sort = "newest") -> dict:
    return dict(q=q, category=category, brand=brand, min_price=min_price, max_price=max_price, in_stock=in_stock,
                min_rating=min_rating, discounted=discounted, featured=featured, sort=sort)


@router.get("/products", tags=["Products"], response_model=s.PageOut[ProductOut])
def products(page: Page = Depends(paging), f: dict = Depends(filters), db: Session = Depends(get_db),
             user: User | None = Depends(optional_user)):
    staff = bool(user and "products:manage" in user.permission_codes)
    # Staff still see only the public catalog here; /admin/products lists drafts. SKU search is staff-only.
    if staff and f["q"]:
        return catalog.list_products(db, page.page, page.size, staff=True, status="active", **f)
    return catalog.list_products(db, page.page, page.size, **f)


@router.get("/products/search", tags=["Products"], response_model=s.PageOut[ProductOut])
def search(page: Page = Depends(paging), f: dict = Depends(filters), db: Session = Depends(get_db),
           user: User | None = Depends(optional_user)):
    return products(page, f, db, user)


@router.get("/brands", tags=["Products"])
def brands(db: Session = Depends(get_db)) -> list[str]:
    return list(db.scalars(select(Product.brand).where(Product.status == "active", Product.brand != "")
                           .distinct().order_by(Product.brand)))


@router.get("/products/{product_id}", tags=["Products"], response_model=ProductOut)
def product(product_id: str, db: Session = Depends(get_db)):
    """Accepts a numeric id or a slug."""
    row = catalog.public_product(db, product_id[:220])
    promotions = pricing.active_promotions(db)
    data = catalog.serialize(db, row, promotions, detail=True)
    data["related"] = [catalog.serialize(db, p, promotions) for p in catalog.related(db, row)]
    return data


def category_out(c: Category) -> dict:
    return {"id": c.id, "name": c.name, "slug": c.slug, "description": c.description}


@router.get("/categories", tags=["Products"])
def categories(db: Session = Depends(get_db)):
    if hit := redis.cache_get("categories"):
        return hit
    data = [category_out(c) for c in db.scalars(select(Category).where(Category.is_active).order_by(Category.name))]
    redis.cache_set("categories", data, ttl=300)
    return data


@router.get("/categories/{category_id}", tags=["Products"])
def category(category_id: int, db: Session = Depends(get_db)):
    row = db.get(Category, category_id) if category_id < 2**31 else None
    if not row or not row.is_active:
        raise NotFound("Category was not found.")
    return category_out(row)


def review_out(db: Session, r: ProductReview) -> dict:
    author = db.get(User, r.user_id)
    return {"id": r.id, "product_id": r.product_id, "rating": r.rating, "title": r.title, "content": r.content,
            "status": r.status, "verified_purchase": r.verified_purchase,
            "author": f"{author.first_name} {author.last_name[:1]}.", "created_at": r.created_at.isoformat(),
            "updated_at": r.updated_at.isoformat()}


def reviews_on(db: Session) -> None:
    if not app_settings.feature_enabled(db, "reviews"):
        raise NotFound("Reviews are disabled.")


@router.get("/products/{product_id}/reviews", tags=["Reviews"])
def reviews(product_id: int, page: Page = Depends(paging), db: Session = Depends(get_db)):
    reviews_on(db)
    catalog.public_product(db, str(product_id))
    stmt = select(ProductReview).where(ProductReview.product_id == product_id,
                                       ProductReview.status == "approved").order_by(ProductReview.id.desc())
    return paginate(db, stmt, page.page, page.size, lambda r: review_out(db, r))


@router.post("/products/{product_id}/reviews", status_code=201, tags=["Reviews"])
def add_review(product_id: int, body: s.ReviewIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    reviews_on(db)
    catalog.public_product(db, str(product_id))
    if db.scalar(select(ProductReview.id).where(ProductReview.product_id == product_id,
                                                ProductReview.user_id == user.id)):
        raise Conflict("You have already reviewed this product.", code="duplicate_review")
    bought = db.scalar(select(OrderItem.id).join(Order).where(
        OrderItem.product_id == product_id, Order.user_id == user.id, Order.status.in_(PAID)).limit(1))
    row = ProductReview(product_id=product_id, user_id=user.id, verified_purchase=bool(bought), **body.model_dump())
    db.add(row)
    db.commit()
    db.refresh(row)
    return review_out(db, row)


@router.patch("/reviews/{review_id}", tags=["Reviews"])
def edit_review(review_id: int, body: s.ReviewIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    row = get_or_404(db, ProductReview, review_id)
    if row.user_id != user.id:
        raise NotFound("Review was not found.")
    for key, value in body.model_dump().items():
        setattr(row, key, value)
    row.status = "pending"  # edits are moderated again
    catalog.recalc_rating(db, row.product_id)
    db.commit()
    db.refresh(row)
    return review_out(db, row)


@router.delete("/reviews/{review_id}", status_code=204, tags=["Reviews"])
def delete_review(review_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    row = get_or_404(db, ProductReview, review_id)
    if row.user_id != user.id and "reviews:moderate" not in user.permission_codes:
        raise NotFound("Review was not found.")
    product_id = row.product_id
    db.delete(row)
    catalog.recalc_rating(db, product_id)
    audit.record(db, user, "review.delete", "review", review_id)
    db.commit()


# ---- cart -------------------------------------------------------------------------------------------------

class CartContext:
    def __init__(self, response: Response, db: Session = Depends(get_db), user: User | None = Depends(optional_user),
                 x_cart_token: str | None = Header(None)):
        self.response, self.db, self.user, self.token = response, db, user, x_cart_token

    def existing(self):
        return carts.find(self.db, self.user, self.token)

    def ensure(self):
        cart, fresh = carts.get_or_create(self.db, self.user, self.token)
        if fresh:
            self.response.headers["X-Cart-Token"] = fresh
        return cart

    def result(self, cart, method: str = "standard"):
        self.db.commit()
        if cart:
            self.db.refresh(cart)
        return carts.view(self.db, cart, self.user, method)


@router.get("/cart", tags=["Cart"], response_model=CartOut)
def get_cart(shipping_method: str = Query("standard", max_length=32), ctx: CartContext = Depends()):
    return carts.view(ctx.db, ctx.existing(), ctx.user, shipping_method)


@router.post("/cart/items", tags=["Cart"], response_model=CartOut, status_code=201)
def add_item(body: s.CartAdd, ctx: CartContext = Depends()):
    cart = ctx.ensure()
    carts.add_item(ctx.db, cart, body.product_id, body.variant_id, body.quantity)
    return ctx.result(cart)


@router.patch("/cart/items/{item_id}", tags=["Cart"], response_model=CartOut)
def update_item(item_id: int, body: s.CartUpdate, ctx: CartContext = Depends()):
    cart = ctx.existing()
    carts.update_item(ctx.db, cart, item_id, body.quantity)
    return ctx.result(cart)


@router.delete("/cart/items/{item_id}", tags=["Cart"], response_model=CartOut)
def remove_item(item_id: int, ctx: CartContext = Depends()):
    cart = ctx.existing()
    carts.remove_item(ctx.db, cart, item_id)
    return ctx.result(cart)


@router.post("/cart/coupon", tags=["Cart"], response_model=CartOut)
def apply_coupon(body: s.CouponApply, ctx: CartContext = Depends()):
    cart = ctx.ensure()
    carts.apply_coupon(ctx.db, cart, body.code, ctx.user)
    return ctx.result(cart)


@router.delete("/cart/coupon", tags=["Cart"], response_model=CartOut)
def remove_coupon(ctx: CartContext = Depends()):
    cart = ctx.existing()
    if cart:
        cart.coupon_id = None
    return ctx.result(cart)


__all__ = ["router", "Forbidden"]
