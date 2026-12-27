from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import RequestContext, get_db, get_request_context, require_permission
from app.core.exceptions import AuthorizationError, NotFoundError
from app.core.rbac import ROLE_ADMIN, ROLE_SUPERADMIN
from app.models.admin import AuditLog, ReportExport
from app.models.catalog import Inventory, Product, ProductReview, ProductVariant
from app.models.customer import CustomerProfile
from app.models.finance import Payment, Refund
from app.models.iam import User, UserRole
from app.models.orders import Order
from app.schemas.auth import UserSummaryResponse
from app.schemas.catalog import (
    CategoryCreateRequest,
    CategoryResponse,
    CategoryUpdateRequest,
    InventoryAdjustRequest,
    InventoryMovementResponse,
    InventoryRecordResponse,
    ProductCardResponse,
    ProductCreateRequest,
    ProductDetailResponse,
    ProductUpdateRequest,
    ReviewModerateRequest,
    ReviewResponse,
)
from app.schemas.common import MessageResponse, PaginatedResponse, PaginationMeta
from app.schemas.orders import (
    AdminOrderStatusUpdateRequest,
    AdminRefundCreateRequest,
    AdminReturnUpdateRequest,
    OrderResponse,
    PaymentResponse,
    RefundResponse,
    ReturnRequestResponse,
)
from app.schemas.shopping import (
    CouponCreateRequest,
    CouponResponse,
    CouponUpdateRequest,
    PromotionCreateRequest,
    PromotionResponse,
)
from app.services import (
    catalog_service,
    discount_service,
    import_export_service,
    inventory_service,
    order_service,
    payment_service,
    reporting_service,
    return_service,
    review_service,
)
from app.services.audit_service import record_audit_event
from app.services.auth_service import build_user_summary
from app.services.notification_service import create_and_dispatch_notification

router = APIRouter(prefix="/admin", tags=["Administration"])


class AdminCustomerUpdateRequest(BaseModel):
    first_name: str | None = Field(default=None, min_length=1, max_length=100)
    last_name: str | None = Field(default=None, min_length=1, max_length=100)
    phone: str | None = Field(default=None, max_length=32)
    is_active: bool | None = None
    is_verified: bool | None = None
    loyalty_points: int | None = Field(default=None, ge=0)
    notes: str | None = Field(default=None, max_length=1000)


@router.get("/dashboard")
def get_admin_dashboard(
    _actor: User = Depends(require_permission("reports:sales")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Retrieve operational KPIs, sales charts, low-stock alerts, and recent store transactions."""
    return reporting_service.generate_admin_dashboard_summary(db)


@router.get("/users", response_model=PaginatedResponse[UserSummaryResponse])
def list_customers(
    q: str | None = Query(default=None),
    is_active: bool | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _actor: User = Depends(require_permission("customers:read")),
    db: Session = Depends(get_db),
) -> PaginatedResponse[UserSummaryResponse]:
    """Search and filter customer accounts."""
    stmt = (
        select(User)
        .options(selectinload(User.user_roles).selectinload(UserRole.role))
        .where(User.deleted_at.is_(None))
    )
    if q and q.strip():
        pat = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(User.email.ilike(pat), User.first_name.ilike(pat), User.last_name.ilike(pat))
        )
    if is_active is not None:
        stmt = stmt.where(User.is_active.is_(is_active))

    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    rows = db.scalars(stmt.order_by(User.created_at.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return PaginatedResponse(
        items=[build_user_summary(db, u) for u in rows],
        meta=PaginationMeta.create(page=page, page_size=page_size, total_items=total),
    )


@router.get("/users/{user_id}")
def get_customer_detail(
    user_id: int,
    _actor: User = Depends(require_permission("customers:read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Retrieve detailed customer account properties and order metrics."""
    target = db.scalar(
        select(User)
        .options(selectinload(User.user_roles).selectinload(UserRole.role), selectinload(User.profile))
        .where(User.id == user_id, User.deleted_at.is_(None))
    )
    if target is None:
        raise NotFoundError("User not found.")
    order_count = int(db.scalar(select(func.count(Order.id)).where(Order.user_id == target.id)) or 0)
    summary = build_user_summary(db, target)
    return {
        **summary.model_dump(),
        "order_count": order_count,
        "loyalty_points": target.profile.loyalty_points if target.profile else 0,
        "notes": target.profile.notes if target.profile else None,
    }


@router.patch("/users/{user_id}")
def update_customer_account(
    user_id: int,
    payload: AdminCustomerUpdateRequest,
    actor: User = Depends(require_permission("customers:manage")),
    ctx: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Update permitted customer account properties (administrators cannot alter admin/superadmin accounts)."""
    target = db.scalar(
        select(User)
        .options(selectinload(User.user_roles).selectinload(UserRole.role), selectinload(User.profile))
        .where(User.id == user_id, User.deleted_at.is_(None))
    )
    if target is None:
        raise NotFoundError("User not found.")

    target_roles = set(target.role_names)
    actor_roles = set(actor.role_names)
    if ({ROLE_ADMIN, ROLE_SUPERADMIN} & target_roles) and ROLE_SUPERADMIN not in actor_roles:
        raise AuthorizationError("Administrators cannot modify administrator or super administrator accounts.")

    if payload.first_name is not None:
        target.first_name = payload.first_name.strip()
    if payload.last_name is not None:
        target.last_name = payload.last_name.strip()
    if payload.phone is not None:
        target.phone = payload.phone.strip() or None
    if payload.is_active is not None:
        target.is_active = payload.is_active
    if payload.is_verified is not None:
        target.is_verified = payload.is_verified

    profile = target.profile
    if profile is None:
        profile = CustomerProfile(user_id=target.id)
        db.add(profile)
    if payload.loyalty_points is not None:
        profile.loyalty_points = payload.loyalty_points
    if payload.notes is not None:
        profile.notes = payload.notes

    create_and_dispatch_notification(
        db,
        notification_type="admin_account_change",
        user=target,
        context={"change_summary": "Account profile properties updated by store support"},
        deliver_immediately=False,
    )
    record_audit_event(
        db,
        action_type="admin.customer_updated",
        resource_type="user",
        resource_id=target.id,
        actor=actor,
        ip_address=ctx.ip_address,
    )
    db.commit()
    return get_customer_detail(user_id, actor, db)


@router.get("/products", response_model=PaginatedResponse[ProductCardResponse])
def admin_list_products(
    q: str | None = Query(default=None),
    sku: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    category_id: int | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _actor: User = Depends(require_permission("products:write")),
    db: Session = Depends(get_db),
) -> PaginatedResponse[ProductCardResponse]:
    """List all catalog products including draft and inactive items with SKU search."""
    return catalog_service.search_and_list_products(
        db,
        q=q,
        sku=sku,
        allow_sku_search=True,
        category_id=category_id,
        include_inactive=True,
        status_filter=status_filter,
        page=page,
        page_size=page_size,
    )


@router.post("/products", response_model=ProductDetailResponse, status_code=status.HTTP_201_CREATED)
def admin_create_product(
    payload: ProductCreateRequest,
    actor: User = Depends(require_permission("products:write")),
    ctx: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
) -> ProductDetailResponse:
    """Create a new product, variants, attributes, images, and initial inventory."""
    return catalog_service.create_product(db, payload, actor, ctx.ip_address)


@router.patch("/products/{product_id}", response_model=ProductDetailResponse)
def admin_update_product(
    product_id: int,
    payload: ProductUpdateRequest,
    actor: User = Depends(require_permission("products:write")),
    ctx: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
) -> ProductDetailResponse:
    """Update product fields, pricing, status, categories, or images."""
    return catalog_service.update_product(db, product_id, payload, actor, ctx.ip_address)


@router.delete("/products/{product_id}", response_model=MessageResponse)
def admin_delete_product(
    product_id: int,
    soft_delete: bool = Query(default=False),
    actor: User = Depends(require_permission("products:write")),
    ctx: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
) -> MessageResponse:
    """Deactivate (or soft-delete) a product while preserving historical orders."""
    catalog_service.deactivate_or_delete_product(db, product_id, actor, soft_delete=soft_delete, ip=ctx.ip_address)
    return MessageResponse(message="Product deactivated.")


@router.get("/categories", response_model=list[CategoryResponse])
def admin_list_categories(
    _actor: User = Depends(require_permission("categories:write")),
    db: Session = Depends(get_db),
) -> list[CategoryResponse]:
    """List all categories including inactive ones."""
    return catalog_service.list_categories(db, include_inactive=True)


@router.post("/categories", response_model=CategoryResponse, status_code=status.HTTP_201_CREATED)
def admin_create_category(
    payload: CategoryCreateRequest,
    actor: User = Depends(require_permission("categories:write")),
    ctx: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
) -> CategoryResponse:
    """Create a product category."""
    return catalog_service.create_category(db, payload, actor, ctx.ip_address)


@router.patch("/categories/{category_id}", response_model=CategoryResponse)
def admin_update_category(
    category_id: int,
    payload: CategoryUpdateRequest,
    actor: User = Depends(require_permission("categories:write")),
    ctx: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
) -> CategoryResponse:
    """Update a product category."""
    return catalog_service.update_category(db, category_id, payload, actor, ctx.ip_address)


@router.get("/orders", response_model=PaginatedResponse[OrderResponse])
def admin_list_orders(
    q: str | None = Query(default=None, description="Search by order reference or customer email"),
    status_filter: str | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _actor: User = Depends(require_permission("orders:read_all")),
    db: Session = Depends(get_db),
) -> PaginatedResponse[OrderResponse]:
    """Search, filter, and paginate customer orders across the store."""
    stmt = select(Order).join(User, User.id == Order.user_id)
    if q and q.strip():
        pat = f"%{q.strip()}%"
        stmt = stmt.where(or_(Order.order_reference.ilike(pat), User.email.ilike(pat)))
    if status_filter:
        stmt = stmt.where(Order.status == status_filter)

    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    rows = db.scalars(
        stmt.options(*order_service._order_load_options())
        .order_by(Order.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return PaginatedResponse(
        items=[order_service.format_order_response(o) for o in rows],
        meta=PaginationMeta.create(page=page, page_size=page_size, total_items=total),
    )


@router.patch("/orders/{order_id}/status", response_model=OrderResponse)
def admin_patch_order_status(
    order_id: int,
    payload: AdminOrderStatusUpdateRequest,
    actor: User = Depends(require_permission("orders:manage")),
    ctx: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
) -> OrderResponse:
    """Transition an order status and generate carrier shipment tracking when shipped."""
    return order_service.admin_update_order_status(
        db, order_id, payload.status, payload.note, actor, ctx.ip_address
    )


@router.get("/payments", response_model=PaginatedResponse[PaymentResponse])
def admin_list_payments(
    q: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _actor: User = Depends(require_permission("payments:read_all")),
    db: Session = Depends(get_db),
) -> PaginatedResponse[PaymentResponse]:
    """List and filter payment records."""
    stmt = select(Payment).join(Order, Order.id == Payment.order_id)
    if q and q.strip():
        pat = f"%{q.strip()}%"
        stmt = stmt.where(or_(Payment.payment_reference.ilike(pat), Order.order_reference.ilike(pat)))
    if status_filter:
        stmt = stmt.where(Payment.status == status_filter)

    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    rows = db.scalars(
        stmt.options(selectinload(Payment.transactions), selectinload(Payment.order))
        .order_by(Payment.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return PaginatedResponse(
        items=[payment_service.format_payment_response(p) for p in rows],
        meta=PaginationMeta.create(page=page, page_size=page_size, total_items=total),
    )


@router.get("/refunds", response_model=list[RefundResponse])
def admin_list_refunds(
    _actor: User = Depends(require_permission("refunds:process")),
    db: Session = Depends(get_db),
) -> list[RefundResponse]:
    """List processed and historical refunds."""
    rows = db.scalars(select(Refund).order_by(Refund.created_at.desc()).limit(100)).all()
    return [RefundResponse.model_validate(r) for r in rows]


@router.post("/refunds", response_model=RefundResponse, status_code=status.HTTP_201_CREATED)
def admin_create_refund(
    payload: AdminRefundCreateRequest,
    actor: User = Depends(require_permission("refunds:process")),
    ctx: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
) -> RefundResponse:
    """Process an authorized full or partial refund."""
    return payment_service.create_refund(db, payload, actor, ctx.ip_address)


@router.get("/returns", response_model=PaginatedResponse[ReturnRequestResponse])
def admin_list_returns(
    status_filter: str | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _actor: User = Depends(require_permission("returns:manage")),
    db: Session = Depends(get_db),
) -> PaginatedResponse[ReturnRequestResponse]:
    """List customer return requests."""
    return return_service.list_all_returns(db, status_filter=status_filter, page=page, page_size=page_size)


@router.patch("/returns/{return_id}", response_model=ReturnRequestResponse)
def admin_patch_return(
    return_id: int,
    payload: AdminReturnUpdateRequest,
    actor: User = Depends(require_permission("returns:manage")),
    ctx: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
) -> ReturnRequestResponse:
    """Approve, reject, inspect, restock, and refund a return request."""
    return return_service.admin_update_return_request(db, return_id, payload, actor, ctx.ip_address)


@router.get("/inventory", response_model=PaginatedResponse[InventoryRecordResponse])
def admin_list_inventory(
    q: str | None = Query(default=None),
    low_stock_only: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    _actor: User = Depends(require_permission("inventory:read")),
    db: Session = Depends(get_db),
) -> PaginatedResponse[InventoryRecordResponse]:
    """Search and filter warehouse inventory records."""
    stmt = select(Inventory).join(Product, Product.id == Inventory.product_id).outerjoin(
        ProductVariant, ProductVariant.id == Inventory.variant_id
    )
    if q and q.strip():
        pat = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(Product.name.ilike(pat), Product.sku.ilike(pat), ProductVariant.sku.ilike(pat))
        )
    if low_stock_only:
        stmt = stmt.where(Inventory.available_stock <= Inventory.low_stock_threshold)

    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    rows = db.scalars(
        stmt.options(selectinload(Inventory.product), selectinload(Inventory.variant))
        .order_by(Inventory.available_stock.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return PaginatedResponse(
        items=[inventory_service.format_inventory_record(r) for r in rows],
        meta=PaginationMeta.create(page=page, page_size=page_size, total_items=total),
    )


@router.patch("/inventory/{inventory_id}", response_model=InventoryRecordResponse)
def admin_adjust_inventory(
    inventory_id: int,
    payload: InventoryAdjustRequest,
    actor: User = Depends(require_permission("inventory:write")),
    ctx: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
) -> InventoryRecordResponse:
    """Replenish or manually adjust stock levels with movement audit history."""
    return inventory_service.adjust_inventory_manual(db, inventory_id, payload, actor, ctx.ip_address)


@router.get("/inventory/{inventory_id}/movements", response_model=list[InventoryMovementResponse])
def admin_get_inventory_movements(
    inventory_id: int,
    _actor: User = Depends(require_permission("inventory:read")),
    db: Session = Depends(get_db),
) -> list[InventoryMovementResponse]:
    """View historical stock movements for an inventory record."""
    return inventory_service.list_inventory_movements(db, inventory_id)


@router.get("/coupons", response_model=list[CouponResponse])
def admin_get_coupons(
    _actor: User = Depends(require_permission("coupons:manage")),
    db: Session = Depends(get_db),
) -> list[CouponResponse]:
    """List configured discount coupons."""
    return discount_service.list_coupons(db)


@router.post("/coupons", response_model=CouponResponse, status_code=status.HTTP_201_CREATED)
def admin_post_coupon(
    payload: CouponCreateRequest,
    actor: User = Depends(require_permission("coupons:manage")),
    ctx: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
) -> CouponResponse:
    """Create a new discount coupon."""
    return discount_service.create_coupon(db, payload, actor, ctx.ip_address)


@router.patch("/coupons/{coupon_id}", response_model=CouponResponse)
def admin_patch_coupon(
    coupon_id: int,
    payload: CouponUpdateRequest,
    actor: User = Depends(require_permission("coupons:manage")),
    ctx: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
) -> CouponResponse:
    """Update or activate/deactivate a discount coupon."""
    return discount_service.update_coupon(db, coupon_id, payload, actor, ctx.ip_address)


@router.get("/promotions", response_model=list[PromotionResponse])
def admin_get_promotions(
    _actor: User = Depends(require_permission("coupons:manage")),
    db: Session = Depends(get_db),
) -> list[PromotionResponse]:
    """List promotional campaigns."""
    return discount_service.list_promotions(db, active_only=False)


@router.post("/promotions", response_model=PromotionResponse, status_code=status.HTTP_201_CREATED)
def admin_post_promotion(
    payload: PromotionCreateRequest,
    actor: User = Depends(require_permission("coupons:manage")),
    ctx: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
) -> PromotionResponse:
    """Create a promotional campaign."""
    return discount_service.create_promotion(db, payload, actor, ctx.ip_address)


@router.get("/reviews", response_model=PaginatedResponse[ReviewResponse])
def admin_list_reviews(
    status_filter: str | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _actor: User = Depends(require_permission("reviews:moderate")),
    db: Session = Depends(get_db),
) -> PaginatedResponse[ReviewResponse]:
    """List customer product reviews for moderation."""
    stmt = select(ProductReview).where(ProductReview.deleted_at.is_(None))
    if status_filter:
        stmt = stmt.where(ProductReview.moderation_status == status_filter)
    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    rows = db.scalars(
        stmt.options(selectinload(ProductReview.user), selectinload(ProductReview.product))
        .order_by(ProductReview.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return PaginatedResponse(
        items=[review_service._format_review(r) for r in rows],
        meta=PaginationMeta.create(page=page, page_size=page_size, total_items=total),
    )


@router.patch("/reviews/{review_id}/moderate", response_model=ReviewResponse)
def admin_moderate_review(
    review_id: int,
    payload: ReviewModerateRequest,
    actor: User = Depends(require_permission("reviews:moderate")),
    ctx: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
) -> ReviewResponse:
    """Approve or reject a customer product review."""
    return review_service.moderate_review(db, review_id, payload, actor, ctx.ip_address)


@router.post("/import/products")
async def admin_import_products(
    file: UploadFile = File(...),
    update_duplicates: bool = Query(default=True),
    actor: User = Depends(require_permission("products:write")),
    ctx: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Import products in bulk from a UTF-8 CSV file with row-level error reporting."""
    raw = await file.read()
    return import_export_service.import_products_csv(
        db, raw, actor, update_duplicates=update_duplicates, ip_address=ctx.ip_address
    )


@router.post("/import/inventory")
async def admin_import_inventory(
    file: UploadFile = File(...),
    actor: User = Depends(require_permission("inventory:write")),
    ctx: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Import SKU stock adjustments from a UTF-8 CSV file."""
    raw = await file.read()
    return import_export_service.import_inventory_csv(db, raw, actor, ip_address=ctx.ip_address)


@router.get("/export/orders")
def admin_export_orders(
    status_filter: str | None = Query(default=None, alias="status"),
    actor: User = Depends(require_permission("reports:sales")),
    ctx: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
) -> FileResponse:
    """Export orders to CSV and record export history."""
    path = import_export_service.export_orders_csv(db, actor, status_filter=status_filter, ip_address=ctx.ip_address)
    return FileResponse(path=str(path), media_type="text/csv", filename="nexacommerce_orders_export.csv")


@router.get("/export/products")
def admin_export_products(
    actor: User = Depends(require_permission("products:write")),
    ctx: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
) -> FileResponse:
    """Export catalog products to CSV."""
    path = import_export_service.export_products_csv(db, actor, ip_address=ctx.ip_address)
    return FileResponse(path=str(path), media_type="text/csv", filename="nexacommerce_products_export.csv")


@router.get("/export/customers")
def admin_export_customers(
    actor: User = Depends(require_permission("customers:read")),
    ctx: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
) -> FileResponse:
    """Export customer accounts to CSV."""
    path = import_export_service.export_customers_csv(db, actor, ip_address=ctx.ip_address)
    return FileResponse(path=str(path), media_type="text/csv", filename="nexacommerce_customers_export.csv")


@router.get("/export/financial")
def admin_export_financial(
    actor: User = Depends(require_permission("reports:sales")),
    ctx: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
) -> FileResponse:
    """Export financial transactions to CSV."""
    path = import_export_service.export_financial_csv(db, actor, ip_address=ctx.ip_address)
    return FileResponse(path=str(path), media_type="text/csv", filename="nexacommerce_financial_report.csv")


@router.get("/export/sales-json")
def admin_export_sales_json(
    actor: User = Depends(require_permission("reports:sales")),
    ctx: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
) -> FileResponse:
    """Export aggregated sales report in JSON format."""
    report = reporting_service.generate_sales_report(db)
    path = import_export_service.export_sales_report_json(db, report, actor, ip_address=ctx.ip_address)
    return FileResponse(path=str(path), media_type="application/json", filename="nexacommerce_sales_report.json")


@router.get("/exports")
def admin_list_export_history(
    _actor: User = Depends(require_permission("reports:sales")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """List historical report exports."""
    rows = db.scalars(select(ReportExport).order_by(ReportExport.created_at.desc()).limit(50)).all()
    return [
        {
            "id": r.id,
            "export_type": r.export_type,
            "format": r.format,
            "status": r.status,
            "row_count": r.row_count,
            "file_id": r.file_id,
            "requested_by": r.requested_by,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.get("/reports/sales")
def admin_sales_report(
    _actor: User = Depends(require_permission("reports:sales")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Generate aggregated store sales report."""
    return reporting_service.generate_sales_report(db)


@router.get("/logs")
def admin_operational_logs(
    action_type: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=30, ge=1, le=100),
    _actor: User = Depends(require_permission("logs:operational")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """View operational activity logs (excluding superadmin security settings events)."""
    stmt = select(AuditLog).where(~AuditLog.action_type.like("superadmin.%"))
    if action_type:
        stmt = stmt.where(AuditLog.action_type.ilike(f"%{action_type}%"))
    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    rows = db.scalars(
        stmt.order_by(AuditLog.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return {
        "items": [
            {
                "id": r.id,
                "event_uuid": r.event_uuid,
                "actor_email": r.actor_email,
                "actor_role": r.actor_role,
                "action_type": r.action_type,
                "resource_type": r.resource_type,
                "resource_id": r.resource_id,
                "outcome": r.outcome,
                "metadata": r.metadata_json,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ],
        "meta": PaginationMeta.create(page=page, page_size=page_size, total_items=total).model_dump(),
    }
