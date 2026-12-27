"""Administration endpoints. Every route declares the permission it needs."""
from datetime import date

from fastapi import APIRouter, Depends, File, Query, Response, UploadFile
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.deps import Page, paging, permission
from app.api.v1.files_support import ticket_out
from app.api.v1.orders import order_detail
from app.api.v1.shop import category_out, review_out
from app.core import redis
from app.core.db import get_db
from app.core.errors import Conflict, Forbidden, Invalid, NotFound
from app.models import (AuditLog, Category, Coupon, CouponUsage, CustomerProfile, Inventory, InventoryMovement,
                        Order, Payment, Product, ProductReview, Promotion, Refund, ReportExport, ReturnRequest, Role,
                        SupportTicket, User)
from app.repositories.common import get_or_404, like, paginate
from app.schemas import common as s
from app.services import (audit, auth, catalog, files, inventory, notifications, orders, payments, pricing, reports,
                          returns)

router = APIRouter(prefix="/admin", tags=["Administration"])


@router.get("/dashboard")
def dashboard(user: User = Depends(permission("dashboard:view")), db: Session = Depends(get_db)):
    return reports.dashboard(db)


# ---- customers ---------------------------------------------------------------------------------------------

def customer_out(u: User) -> dict:
    return {"id": u.id, "email": u.email, "first_name": u.first_name, "last_name": u.last_name, "phone": u.phone,
            "is_active": u.is_active, "email_verified": bool(u.email_verified_at),
            "locked": bool(u.locked_until and u.locked_until > reports.now()),
            "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
            "created_at": u.created_at.isoformat()}


def customer(db: Session, user_id: int) -> User:
    """Staff accounts are invisible here; only the super administrator manages them."""
    row = db.get(User, user_id) if 0 < user_id < 2**31 else None
    if not row or row.is_staff:
        raise NotFound("Customer was not found.")
    return row


@router.get("/users")
def users(q: str | None = Query(None, max_length=100), active: bool | None = None, page: Page = Depends(paging),
          actor: User = Depends(permission("users:read")), db: Session = Depends(get_db)):
    stmt = select(User).where(~User.roles.any(Role.name != "customer")).order_by(User.id.desc())
    if q:
        stmt = stmt.where(or_(User.email.ilike(like(q)), User.first_name.ilike(like(q)),
                              User.last_name.ilike(like(q))))
    if active is not None:
        stmt = stmt.where(User.is_active == active)
    return paginate(db, stmt, page.page, page.size, customer_out)


@router.get("/users/{user_id}")
def user_detail(user_id: int, actor: User = Depends(permission("users:read")), db: Session = Depends(get_db)):
    row = customer(db, user_id)
    profile = db.scalar(select(CustomerProfile).where(CustomerProfile.user_id == row.id))
    recent = db.scalars(select(Order).where(Order.user_id == row.id).order_by(Order.id.desc()).limit(10))
    return {**customer_out(row), "admin_note": profile.admin_note if profile else None,
            "orders": [orders.serialize(o, detail=False) for o in recent]}


@router.patch("/users/{user_id}")
def patch_user(user_id: int, body: s.CustomerPatch, actor: User = Depends(permission("users:write")),
               db: Session = Depends(get_db)):
    row = customer(db, user_id)
    data = body.model_dump(exclude_unset=True)
    for key in ("first_name", "last_name", "is_active"):
        if data.get(key) is not None:
            setattr(row, key, data[key])
    if "phone" in data:
        row.phone = data["phone"]
    if data.get("unlock"):
        row.locked_until, row.failed_logins = None, 0
    if "admin_note" in data:
        profile = db.scalar(select(CustomerProfile).where(CustomerProfile.user_id == row.id))
        if not profile:
            profile = CustomerProfile(user_id=row.id)
            db.add(profile)
        profile.admin_note = data["admin_note"]
    if data.get("is_active") is False:
        auth.revoke_sessions(db, row.id)
    audit.record(db, actor, "user.update", "user", row.id, fields=sorted(data))
    notifications.queue(db, row, "account_changed", change=", ".join(sorted(data)) or "details")
    db.commit()
    return customer_out(row)


# ---- products and categories --------------------------------------------------------------------------------

@router.get("/products")
def products(q: str | None = Query(None, max_length=100), status: str | None = None, page: Page = Depends(paging),
             actor: User = Depends(permission("products:manage")), db: Session = Depends(get_db)):
    return catalog.list_products(db, page.page, page.size, staff=True, q=q, status=status)


def staff_product(db: Session, product: Product) -> dict:
    return catalog.serialize(db, product, pricing.active_promotions(db), detail=True, staff=True)


def live_product(db: Session, product_id: int) -> Product:
    row = get_or_404(db, Product, product_id)
    if row.deleted_at:
        raise NotFound("Product was not found.")
    return row


@router.get("/products/{product_id}")
def product(product_id: int, actor: User = Depends(permission("products:manage")), db: Session = Depends(get_db)):
    return staff_product(db, live_product(db, product_id))


@router.post("/products", status_code=201)
def create_product(body: s.ProductCreate, actor: User = Depends(permission("products:manage")),
                   db: Session = Depends(get_db)):
    row = catalog.save_product(db, actor, body.model_dump(exclude_unset=True))
    db.commit()
    redis.invalidate_catalog()
    return staff_product(db, row)


@router.patch("/products/{product_id}")
def edit_product(product_id: int, body: s.ProductFields, actor: User = Depends(permission("products:manage")),
                 db: Session = Depends(get_db)):
    row = catalog.save_product(db, actor, body.model_dump(exclude_unset=True), live_product(db, product_id))
    db.commit()
    redis.invalidate_catalog()
    return staff_product(db, row)


@router.delete("/products/{product_id}", status_code=204)
def delete_product(product_id: int, actor: User = Depends(permission("products:manage")),
                   db: Session = Depends(get_db)):
    catalog.deactivate(db, actor, live_product(db, product_id))
    db.commit()
    redis.invalidate_catalog()


@router.get("/categories")
def categories(actor: User = Depends(permission("products:manage")), db: Session = Depends(get_db)):
    return [{**category_out(c), "is_active": c.is_active}
            for c in db.scalars(select(Category).order_by(Category.name))]


def save_category(db: Session, actor: User, row: Category, body: s.CategoryIn) -> dict:
    row.name, row.description, row.is_active = body.name, body.description, body.is_active
    row.slug = row.slug or catalog.slugify(body.name)
    db.add(row)
    db.flush()
    audit.record(db, actor, "category.save", "category", row.id)
    db.commit()
    redis.invalidate_catalog()
    return {**category_out(row), "is_active": row.is_active}


@router.post("/categories", status_code=201)
def create_category(body: s.CategoryIn, actor: User = Depends(permission("products:manage")),
                    db: Session = Depends(get_db)):
    return save_category(db, actor, Category(), body)


@router.patch("/categories/{category_id}")
def edit_category(category_id: int, body: s.CategoryIn, actor: User = Depends(permission("products:manage")),
                  db: Session = Depends(get_db)):
    return save_category(db, actor, get_or_404(db, Category, category_id), body)


# ---- inventory ---------------------------------------------------------------------------------------------

def inventory_out(db: Session, r: Inventory) -> dict:
    product = db.get(Product, r.product_id)
    variant = next((v for v in product.variants if v.id == r.variant_id), None)
    return {"id": r.id, "product_id": r.product_id, "name": product.name + (f" - {variant.name}" if variant else ""),
            "sku": variant.sku if variant else product.sku, "on_hand": r.on_hand, "reserved": r.reserved,
            "available": r.available, "sold": r.sold, "low_stock_threshold": r.low_stock_threshold,
            "low": r.available <= r.low_stock_threshold}


@router.get("/inventory")
def list_inventory(q: str | None = Query(None, max_length=100), low_stock: bool | None = None,
                   page: Page = Depends(paging), actor: User = Depends(permission("inventory:manage")),
                   db: Session = Depends(get_db)):
    stmt = select(Inventory).join(Product, Product.id == Inventory.product_id).where(
        Product.deleted_at.is_(None), inventory.sellable()).order_by(Inventory.id)
    if q:
        stmt = stmt.where(or_(Product.name.ilike(like(q)), Product.sku.ilike(like(q))))
    if low_stock:
        stmt = stmt.where(Inventory.on_hand - Inventory.reserved <= Inventory.low_stock_threshold)
    return paginate(db, stmt, page.page, page.size, lambda r: inventory_out(db, r))


@router.patch("/inventory/{inventory_id}")
def patch_inventory(inventory_id: int, body: s.InventoryPatch, actor: User = Depends(permission("inventory:manage")),
                    db: Session = Depends(get_db)):
    row = get_or_404(db, Inventory, inventory_id)
    if body.low_stock_threshold is not None:
        row.low_stock_threshold = body.low_stock_threshold
        db.flush()
    if body.delta:
        row = inventory.adjust(db, actor, row.id, body.delta, body.note)
    db.commit()
    redis.invalidate_catalog()
    db.refresh(row)
    return inventory_out(db, row)


@router.get("/inventory/{inventory_id}/movements")
def movements(inventory_id: int, page: Page = Depends(paging), actor: User = Depends(permission("inventory:manage")),
              db: Session = Depends(get_db)):
    stmt = select(InventoryMovement).where(InventoryMovement.inventory_id == inventory_id).order_by(
        InventoryMovement.id.desc())
    return paginate(db, stmt, page.page, page.size, lambda m: {
        "id": m.id, "kind": m.kind, "quantity": m.quantity, "order_id": m.order_id, "actor_id": m.actor_id,
        "note": m.note, "created_at": m.created_at.isoformat()})


# ---- orders, payments, refunds, returns ---------------------------------------------------------------------

@router.get("/orders")
def list_orders(q: str | None = Query(None, max_length=100), status: str | None = None, start: date | None = None,
                end: date | None = None, page: Page = Depends(paging),
                actor: User = Depends(permission("orders:read")), db: Session = Depends(get_db)):
    stmt = select(Order).join(User, User.id == Order.user_id).order_by(Order.id.desc())
    if q:
        stmt = stmt.where(or_(Order.reference.ilike(like(q)), User.email.ilike(like(q))))
    if status:
        stmt = stmt.where(Order.status == status)
    stmt = reports._range(stmt, Order.created_at, start, end)
    return paginate(db, stmt, page.page, page.size, lambda o: orders.serialize(o, detail=False))


@router.get("/orders/{order_id}")
def get_order(order_id: int, actor: User = Depends(permission("orders:read")), db: Session = Depends(get_db)):
    return order_detail(db, get_or_404(db, Order, order_id))


@router.patch("/orders/{order_id}/status")
def order_status(order_id: int, body: s.OrderStatusIn, actor: User = Depends(permission("orders:manage")),
                 db: Session = Depends(get_db)):
    if body.status == "canceled":
        order = orders.lock(db, order_id)
        # Canceling a paid order refunds it, which needs the refund permission too.
        if order.status != "pending_payment" and "refunds:manage" not in actor.permission_codes:
            raise Forbidden("Refund permission is required to cancel a paid order.")
        order = payments.cancel_order(db, actor, order_id, body.note or "Canceled by staff")
    else:
        order = orders.lock(db, order_id)
        orders.fulfil(db, order, body.status, actor, body.note)
    db.commit()
    redis.wake_worker()
    return order_detail(db, order)


@router.get("/payments")
def list_payments(status: str | None = None, order_id: int | None = None, page: Page = Depends(paging),
                  actor: User = Depends(permission("payments:read")), db: Session = Depends(get_db)):
    stmt = select(Payment).order_by(Payment.id.desc())
    if status:
        stmt = stmt.where(Payment.status == status)
    if order_id:
        stmt = stmt.where(Payment.order_id == order_id)
    return paginate(db, stmt, page.page, page.size, payments.serialize)


@router.get("/refunds")
def list_refunds(status: str | None = None, page: Page = Depends(paging),
                 actor: User = Depends(permission("payments:read")), db: Session = Depends(get_db)):
    stmt = select(Refund).order_by(Refund.id.desc())
    if status:
        stmt = stmt.where(Refund.status == status)
    return paginate(db, stmt, page.page, page.size, payments.serialize_refund)


@router.post("/refunds", status_code=201)
def refund(body: s.RefundIn, actor: User = Depends(permission("refunds:manage")), db: Session = Depends(get_db)):
    row = payments.create_refund(db, actor, body.order_id, body.amount, body.reason)
    db.commit()
    db.refresh(row)
    return payments.serialize_refund(row)


@router.get("/returns")
def list_returns(status: str | None = None, page: Page = Depends(paging),
                 actor: User = Depends(permission("returns:manage")), db: Session = Depends(get_db)):
    stmt = select(ReturnRequest).order_by(ReturnRequest.id.desc())
    if status:
        stmt = stmt.where(ReturnRequest.status == status)
    return paginate(db, stmt, page.page, page.size, lambda r: returns.serialize(db, r))


@router.post("/returns/{return_id}/actions")
def return_action(return_id: int, body: s.ReturnAction, actor: User = Depends(permission("returns:manage")),
                  db: Session = Depends(get_db)):
    if body.action == "refund" and "refunds:manage" not in actor.permission_codes:
        raise Forbidden("Refund permission is required.")
    row = returns.act(db, actor, return_id, body.action, body.notes, body.restock)
    db.commit()
    redis.invalidate_catalog()
    db.refresh(row)
    return returns.serialize(db, row)


# ---- coupons and promotions ---------------------------------------------------------------------------------

def coupon_out(db: Session, c: Coupon) -> dict:
    used = db.query(CouponUsage).filter_by(coupon_id=c.id, released=False).count()
    iso = lambda d: d.isoformat() if d else None  # noqa: E731
    return {"id": c.id, "code": c.code, "kind": c.kind, "value": str(c.value),
            "min_order_amount": str(c.min_order_amount),
            "max_discount_amount": str(c.max_discount_amount) if c.max_discount_amount is not None else None,
            "starts_at": iso(c.starts_at), "expires_at": iso(c.expires_at), "usage_limit": c.usage_limit,
            "per_customer_limit": c.per_customer_limit, "product_ids": c.product_ids,
            "category_ids": c.category_ids, "is_active": c.is_active, "used": used}


def save_coupon(db: Session, actor: User, row: Coupon, data: dict) -> dict:
    for key, value in data.items():
        if value is None and key in ("kind", "value", "min_order_amount", "product_ids", "category_ids", "is_active"):
            continue
        setattr(row, key, value)
    if row.value is None or row.value <= 0 or (row.kind == "percent" and row.value > 100):
        raise Invalid("The coupon value is out of range.")
    db.add(row)
    db.flush()
    audit.record(db, actor, "coupon.save", "coupon", row.id)
    db.commit()
    db.refresh(row)
    return coupon_out(db, row)


@router.get("/coupons")
def coupons(page: Page = Depends(paging), actor: User = Depends(permission("coupons:manage")),
            db: Session = Depends(get_db)):
    return paginate(db, select(Coupon).order_by(Coupon.id.desc()), page.page, page.size, lambda c: coupon_out(db, c))


@router.post("/coupons", status_code=201)
def create_coupon(body: s.CouponCreate, actor: User = Depends(permission("coupons:manage")),
                  db: Session = Depends(get_db)):
    code = body.code.upper()
    if db.scalar(select(Coupon.id).where(Coupon.code == code)):
        raise Conflict("This coupon code already exists.", code="duplicate_code")
    return save_coupon(db, actor, Coupon(code=code, product_ids=[], category_ids=[]),
                       body.model_dump(exclude_unset=True, exclude={"code"}))


@router.patch("/coupons/{coupon_id}")
def edit_coupon(coupon_id: int, body: s.CouponFields, actor: User = Depends(permission("coupons:manage")),
                db: Session = Depends(get_db)):
    return save_coupon(db, actor, get_or_404(db, Coupon, coupon_id), body.model_dump(exclude_unset=True))


@router.get("/coupons/{coupon_id}/usage")
def coupon_usage(coupon_id: int, actor: User = Depends(permission("coupons:manage")), db: Session = Depends(get_db)):
    rows = db.scalars(select(CouponUsage).where(CouponUsage.coupon_id == coupon_id).order_by(CouponUsage.id.desc()))
    return [{"order_id": u.order_id, "customer_id": u.user_id, "discount": str(u.discount_amount),
             "released": u.released, "created_at": u.created_at.isoformat()} for u in rows]


def promotion_out(p: Promotion) -> dict:
    return {"id": p.id, "name": p.name, "percent": str(p.percent), "category_id": p.category_id,
            "starts_at": p.starts_at.isoformat() if p.starts_at else None,
            "ends_at": p.ends_at.isoformat() if p.ends_at else None, "is_active": p.is_active}


def save_promotion(db: Session, actor: User, row: Promotion, body: s.PromotionIn) -> dict:
    for key, value in body.model_dump().items():
        setattr(row, key, value)
    db.add(row)
    db.flush()
    audit.record(db, actor, "promotion.save", "promotion", row.id)
    db.commit()
    redis.invalidate_catalog()
    return promotion_out(row)


@router.get("/promotions")
def promotions(actor: User = Depends(permission("coupons:manage")), db: Session = Depends(get_db)):
    return [promotion_out(p) for p in db.scalars(select(Promotion).order_by(Promotion.id.desc()))]


@router.post("/promotions", status_code=201)
def create_promotion(body: s.PromotionIn, actor: User = Depends(permission("coupons:manage")),
                     db: Session = Depends(get_db)):
    return save_promotion(db, actor, Promotion(), body)


@router.patch("/promotions/{promotion_id}")
def edit_promotion(promotion_id: int, body: s.PromotionIn, actor: User = Depends(permission("coupons:manage")),
                   db: Session = Depends(get_db)):
    return save_promotion(db, actor, get_or_404(db, Promotion, promotion_id), body)


# ---- reviews and support ------------------------------------------------------------------------------------

@router.get("/reviews")
def list_reviews(status: str | None = None, page: Page = Depends(paging),
                 actor: User = Depends(permission("reviews:moderate")), db: Session = Depends(get_db)):
    stmt = select(ProductReview).order_by(ProductReview.id.desc())
    if status:
        stmt = stmt.where(ProductReview.status == status)
    return paginate(db, stmt, page.page, page.size, lambda r: review_out(db, r))


@router.patch("/reviews/{review_id}")
def moderate(review_id: int, body: s.Moderation, actor: User = Depends(permission("reviews:moderate")),
             db: Session = Depends(get_db)):
    row = get_or_404(db, ProductReview, review_id)
    row.status = body.status
    catalog.recalc_rating(db, row.product_id)
    audit.record(db, actor, "review.moderate", "review", row.id, status=body.status)
    db.commit()
    db.refresh(row)
    return review_out(db, row)


@router.get("/tickets")
def list_tickets(status: str | None = None, category: str | None = None, page: Page = Depends(paging),
                 actor: User = Depends(permission("support:manage")), db: Session = Depends(get_db)):
    stmt = select(SupportTicket).order_by(SupportTicket.id.desc())
    if status:
        stmt = stmt.where(SupportTicket.status == status)
    if category:
        stmt = stmt.where(SupportTicket.category == category)
    return paginate(db, stmt, page.page, page.size, lambda t: ticket_out(db, t))


@router.patch("/tickets/{ticket_id}")
def edit_ticket(ticket_id: int, body: s.TicketUpdate, actor: User = Depends(permission("support:manage")),
                db: Session = Depends(get_db)):
    row = get_or_404(db, SupportTicket, ticket_id)
    data = body.model_dump(exclude_unset=True)
    if data.get("assignee_id"):
        assignee = db.get(User, data["assignee_id"])
        if not assignee or "support:manage" not in assignee.permission_codes:
            raise Invalid("The assignee must be a support staff member.")
    for key, value in data.items():
        if value is not None or key == "assignee_id":
            setattr(row, key, value)
    audit.record(db, actor, "ticket.update", "ticket", row.id, **data)
    db.commit()
    db.refresh(row)
    return ticket_out(db, row, True)


# ---- import, export, reports, logs --------------------------------------------------------------------------

def run_import(kind: str, file: UploadFile, actor: User, db: Session) -> dict:
    data, _, _ = files.inspect(files.read_limited(file.file), file.filename or "", {"csv"})
    result = reports.import_csv(db, actor, data, kind)
    db.commit()
    redis.invalidate_catalog()
    return result


@router.post("/import/products")
def import_products(file: UploadFile = File(...), actor: User = Depends(permission("data:import")),
                    db: Session = Depends(get_db)):
    return run_import("products", file, actor, db)


@router.post("/import/inventory")
def import_inventory(file: UploadFile = File(...), actor: User = Depends(permission("data:import")),
                     db: Session = Depends(get_db)):
    return run_import("inventory", file, actor, db)


def export_out(e: ReportExport) -> dict:
    return {"id": e.id, "kind": e.kind, "format": e.format, "status": e.status, "row_count": e.row_count,
            "filters": e.filters, "requested_by": e.requested_by, "created_at": e.created_at.isoformat()}


def download_response(export: ReportExport) -> Response:
    media = "text/csv" if export.format == "csv" else "application/json"
    return Response(export.content, media_type=media, headers={
        "Content-Disposition": f'attachment; filename="{export.kind}-{export.id}.{export.format}"'})


def check_export_permission(actor: User, kind: str) -> None:
    if reports.EXPORT_PERMISSION[kind] not in actor.permission_codes:
        raise Forbidden("You do not have permission for this export.")


@router.post("/exports", status_code=202)
def request_export(body: s.ExportIn, actor: User = Depends(permission("dashboard:view")),
                   db: Session = Depends(get_db)):
    """Queued export, generated by the worker."""
    check_export_permission(actor, body.kind)
    export = reports.create_export(db, actor, body.kind, body.format,
                                   body.model_dump(include={"status", "start", "end"}, exclude_none=True), True)
    db.commit()
    db.refresh(export)
    redis.wake_worker()
    return export_out(export)


@router.get("/exports")
def export_history(page: Page = Depends(paging), actor: User = Depends(permission("dashboard:view")),
                   db: Session = Depends(get_db)):
    stmt = select(ReportExport).where(ReportExport.requested_by == actor.id).order_by(ReportExport.id.desc())
    return paginate(db, stmt, page.page, page.size, export_out)


@router.get("/exports/{export_id}/download")
def export_download(export_id: int, actor: User = Depends(permission("dashboard:view")),
                    db: Session = Depends(get_db)):
    export = get_or_404(db, ReportExport, export_id)
    if export.requested_by != actor.id or export.status != "ready":
        raise NotFound("Export is not available.")
    check_export_permission(actor, export.kind)
    return download_response(export)


@router.get("/export/{kind}")
def export_now(kind: str, format: str = "csv", status: str | None = None, start: date | None = None,
               end: date | None = None, actor: User = Depends(permission("dashboard:view")),
               db: Session = Depends(get_db)):
    if kind not in reports.EXPORT_PERMISSION:
        raise NotFound("Unknown export.")
    check_export_permission(actor, kind)
    wanted = {"status": status, "start": start and start.isoformat(), "end": end and end.isoformat()}
    export = reports.create_export(db, actor, kind, format, {k: v for k, v in wanted.items() if v}, False)
    db.commit()
    return download_response(export)


@router.get("/reports/sales")
def sales_report(start: date | None = None, end: date | None = None,
                 actor: User = Depends(permission("reports:export")), db: Session = Depends(get_db)):
    return reports.sales(db, start, end)


def audit_out(a: AuditLog) -> dict:
    return {"id": a.id, "actor_id": a.actor_id, "actor_role": a.actor_role, "action": a.action,
            "resource_type": a.resource_type, "resource_id": a.resource_id, "request_id": a.request_id,
            "outcome": a.outcome, "details": a.details, "created_at": a.created_at.isoformat()}


# Administrators see operational events only; identity and configuration events stay with the super administrator.
OPERATIONAL = ["product", "category", "inventory", "order", "payment", "refund", "return", "coupon", "promotion",
               "review", "ticket", "report", "products", "file"]


@router.get("/logs")
def logs(action: str | None = Query(None, max_length=64), resource_type: str | None = None,
         page: Page = Depends(paging), actor: User = Depends(permission("logs:view")),
         db: Session = Depends(get_db)):
    stmt = select(AuditLog).where(AuditLog.resource_type.in_(OPERATIONAL)).order_by(AuditLog.id.desc())
    if action:
        stmt = stmt.where(AuditLog.action.ilike(like(action)))
    if resource_type:
        stmt = stmt.where(AuditLog.resource_type == resource_type)
    return paginate(db, stmt, page.page, page.size, audit_out)
