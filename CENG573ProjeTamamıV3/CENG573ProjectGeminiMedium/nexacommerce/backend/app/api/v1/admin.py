from decimal import Decimal
from typing import Optional
from fastapi import APIRouter, Depends, File, Query, Request, Response, UploadFile, status
from sqlalchemy import func, or_
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.deps import get_request_meta, require_roles
from app.core.exceptions import AppError
from app.integrations.email_service import send_templated_notification
from app.models.admin import AuditLog
from app.models.catalog import (
    Category,
    Inventory,
    InventoryMovement,
    Product,
    ProductReview,
    ProductVariant,
)
from app.models.commerce import Coupon, Order, Promotion, ReturnRequest
from app.models.finance import Payment, Refund
from app.models.iam import Role, User
from app.schemas.admin import (
    AdminUserUpdateRequest,
    AuditLogOut,
    CouponCreateRequest,
    CouponOut,
    CouponUpdateRequest,
    ImportSummaryOut,
    InventoryMovementOut,
    InventoryOut,
    InventoryUpdateRequest,
    PromotionCreateRequest,
    PromotionOut,
)
from app.schemas.auth import UserSummaryOut
from app.schemas.catalog import (
    CategoryCreateRequest,
    CategoryOut,
    CategoryUpdateRequest,
    ProductCreateRequest,
    ProductOut,
    ProductUpdateRequest,
    ReviewModerationRequest,
    ReviewOut,
)
from app.schemas.commerce import (
    OrderOut,
    OrderStatusUpdateRequest,
    PaymentOut,
    RefundCreateRequest,
    RefundOut,
    ReturnRequestOut,
    ReturnReviewUpdateRequest,
)
from app.schemas.common import MessageResponse, PaginatedResponse, build_paginated, quantize_money
from app.services.audit_service import record_audit_event
from app.services.auth_service import serialize_user_summary
from app.services.catalog_service import (
    create_category,
    create_product,
    deactivate_or_delete_product,
    invalidate_catalog_cache,
    list_products,
    recalculate_product_rating,
    serialize_category,
    update_category,
    update_product,
)
from app.services.file_service import (
    generate_admin_export,
    import_inventory_from_csv,
    import_products_from_csv,
)
from app.services.order_service import serialize_order, transition_order_status
from app.services.payment_service import (
    process_refund,
    review_return_request,
    serialize_payment,
    serialize_return_request,
)

router = APIRouter(
    prefix="/admin",
    tags=["Administration"],
    dependencies=[Depends(require_roles("admin", "super_admin"))],
)


@router.get("/dashboard")
def get_admin_dashboard(db: Session = Depends(get_db)):
    settled_statuses = ["paid", "processing", "shipped", "delivered", "partially_refunded"]
    total_sales_raw = (
        db.query(func.coalesce(func.sum(Order.total_amount), 0))
        .filter(Order.status.in_(settled_statuses))
        .scalar()
    )
    total_refunded_raw = (
        db.query(func.coalesce(func.sum(Refund.amount), 0))
        .filter(Refund.status == "succeeded")
        .scalar()
    )
    total_sales = quantize_money(Decimal(str(total_sales_raw)) - Decimal(str(total_refunded_raw)))
    total_orders = db.query(func.count(Order.id)).scalar() or 0
    total_customers = (
        db.query(func.count(User.id))
        .filter(User.deleted_at.is_(None), User.roles.any(Role.name == "customer"))
        .scalar()
        or 0
    )
    total_products = (
        db.query(func.count(Product.id)).filter(Product.deleted_at.is_(None)).scalar() or 0
    )
    pending_orders = (
        db.query(func.count(Order.id))
        .filter(Order.status.in_(["pending_payment", "paid", "processing"]))
        .scalar()
        or 0
    )
    pending_returns = (
        db.query(func.count(ReturnRequest.id))
        .filter(ReturnRequest.status == "requested")
        .scalar()
        or 0
    )

    low_stock_rows = (
        db.query(Inventory)
        .filter(Inventory.available_stock <= Inventory.low_stock_threshold)
        .order_by(Inventory.available_stock.asc())
        .limit(10)
        .all()
    )
    low_stock_items = []
    for inv in low_stock_rows:
        p = db.query(Product).filter(Product.id == inv.product_id).first()
        if p and p.deleted_at is None:
            low_stock_items.append(
                {
                    "inventory_id": inv.id,
                    "product_id": p.id,
                    "sku": p.sku,
                    "name": p.name,
                    "available_stock": inv.available_stock,
                    "threshold": inv.low_stock_threshold,
                }
            )

    status_counts = (
        db.query(Order.status, func.count(Order.id))
        .group_by(Order.status)
        .all()
    )
    status_distribution = [{"status": st, "count": int(cnt)} for st, cnt in status_counts]

    recent_payments = [
        serialize_payment(db, p)
        for p in db.query(Payment).order_by(Payment.created_at.desc()).limit(6).all()
    ]
    recent_activity = [
        AuditLogOut.model_validate(a)
        for a in db.query(AuditLog)
        .filter(AuditLog.actor_role != "guest")
        .order_by(AuditLog.created_at.desc())
        .limit(8)
        .all()
    ]

    # Daily revenue series from recent orders
    recent_orders_for_chart = (
        db.query(Order)
        .filter(Order.status.in_(settled_statuses))
        .order_by(Order.created_at.asc())
        .all()
    )
    daily_buckets: dict[str, Decimal] = {}
    for o in recent_orders_for_chart:
        day_key = o.created_at.strftime("%Y-%m-%d")
        daily_buckets[day_key] = daily_buckets.get(day_key, Decimal("0.00")) + Decimal(str(o.total_amount))
    sales_chart = [
        {"date": d, "revenue": float(quantize_money(val))}
        for d, val in sorted(daily_buckets.items())[-14:]
    ]

    return {
        "kpis": {
            "total_sales": str(total_sales),
            "gross_sales": str(quantize_money(total_sales_raw)),
            "total_refunded": str(quantize_money(total_refunded_raw)),
            "total_orders": int(total_orders),
            "total_customers": int(total_customers),
            "total_products": int(total_products),
            "pending_orders": int(pending_orders),
            "pending_refunds": int(pending_returns),
            "low_stock_count": len(low_stock_items),
        },
        "low_stock_products": low_stock_items,
        "order_status_distribution": status_distribution,
        "sales_chart": sales_chart,
        "recent_transactions": recent_payments,
        "recent_activity": recent_activity,
    }


@router.get("/users", response_model=PaginatedResponse[UserSummaryOut])
def admin_list_users(
    q: Optional[str] = Query(default=None),
    role: Optional[str] = Query(default=None),
    is_active: Optional[bool] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=15, ge=1, le=50),
    db: Session = Depends(get_db),
):
    query = db.query(User).filter(User.deleted_at.is_(None))
    if q and q.strip():
        term = f"%{q.strip()}%"
        query = query.filter(
            or_(
                User.email.ilike(term),
                User.first_name.ilike(term),
                User.last_name.ilike(term),
            )
        )
    if role:
        query = query.filter(User.roles.any(Role.name == role))
    if is_active is not None:
        query = query.filter(User.is_active == is_active)

    query = query.order_by(User.created_at.desc(), User.id.desc())
    total = query.count()
    rows = query.offset((page - 1) * page_size).limit(page_size).all()
    return build_paginated([serialize_user_summary(u) for u in rows], total=total, page=page, page_size=page_size)


@router.get("/users/{user_id}", response_model=UserSummaryOut)
def admin_get_user(user_id: int, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.id == user_id, User.deleted_at.is_(None)).first()
    if user is None:
        raise AppError(404, "user_not_found", "User not found.")
    return serialize_user_summary(user)


@router.patch("/users/{user_id}", response_model=UserSummaryOut)
def admin_update_user(
    user_id: int,
    payload: AdminUserUpdateRequest,
    request: Request,
    actor: User = Depends(require_roles("admin", "super_admin")),
    db: Session = Depends(get_db),
):
    req_id, ip, _ = get_request_meta(request)
    target = db.query(User).filter(User.id == user_id, User.deleted_at.is_(None)).first()
    if target is None:
        raise AppError(404, "user_not_found", "User not found.")

    # Administrators must NOT modify super_admin or admin accounts unless actor is super_admin
    if "super_admin" not in actor.role_names and {"admin", "super_admin"}.intersection(target.role_names):
        raise AppError(
            403,
            "forbidden_target_role",
            "Administrators can only modify customer accounts. Super Administrator privilege is required.",
        )

    if payload.first_name is not None:
        target.first_name = payload.first_name.strip()
    if payload.last_name is not None:
        target.last_name = payload.last_name.strip()
    if payload.phone_number is not None:
        target.phone_number = payload.phone_number.strip() or None
    if payload.is_active is not None:
        target.is_active = payload.is_active
        send_templated_notification(
            db,
            user_id=target.id,
            recipient_email=target.email,
            notification_type="account_status_change",
            context={
                "first_name": target.first_name,
                "detail": "activated" if target.is_active else "deactivated",
            },
        )
    if payload.is_verified is not None:
        target.is_verified = payload.is_verified
    if payload.is_locked is not None:
        target.is_locked = payload.is_locked
        if not payload.is_locked:
            target.locked_until = None
            target.failed_login_count = 0

    record_audit_event(
        db,
        action_type="admin.user_updated",
        resource_type="user",
        resource_id=target.id,
        actor=actor,
        request_id=req_id,
        ip_address=ip,
        metadata={"is_active": target.is_active, "is_locked": target.is_locked},
    )
    db.commit()
    db.refresh(target)
    return serialize_user_summary(target)


@router.get("/products", response_model=PaginatedResponse[ProductOut])
def admin_list_products(
    q: Optional[str] = Query(default=None),
    sku: Optional[str] = Query(default=None),
    category_id: Optional[int] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=15, ge=1, le=60),
    db: Session = Depends(get_db),
):
    return list_products(
        db,
        q=q,
        sku=sku,
        allow_sku_search=True,
        category_id=category_id,
        include_inactive=True,
        page=page,
        page_size=page_size,
    )


@router.post("/products", response_model=ProductOut, status_code=status.HTTP_201_CREATED)
def admin_create_product(
    payload: ProductCreateRequest,
    request: Request,
    actor: User = Depends(require_roles("admin", "super_admin")),
    db: Session = Depends(get_db),
):
    req_id, ip, _ = get_request_meta(request)
    return create_product(db, payload, actor=actor, request_id=req_id, ip_address=ip)


@router.patch("/products/{product_id}", response_model=ProductOut)
def admin_update_product(
    product_id: int,
    payload: ProductUpdateRequest,
    request: Request,
    actor: User = Depends(require_roles("admin", "super_admin")),
    db: Session = Depends(get_db),
):
    req_id, ip, _ = get_request_meta(request)
    return update_product(db, product_id, payload, actor=actor, request_id=req_id, ip_address=ip)


@router.delete("/products/{product_id}", response_model=MessageResponse)
def admin_delete_product(
    product_id: int,
    request: Request,
    actor: User = Depends(require_roles("admin", "super_admin")),
    db: Session = Depends(get_db),
):
    req_id, ip, _ = get_request_meta(request)
    deactivate_or_delete_product(db, product_id, actor=actor, request_id=req_id, ip_address=ip)
    return MessageResponse(message="Product deactivated successfully.")


@router.get("/categories", response_model=list[CategoryOut])
def admin_list_categories(db: Session = Depends(get_db)):
    cats = db.query(Category).order_by(Category.name.asc()).all()
    return [serialize_category(db, c) for c in cats]


@router.post("/categories", response_model=CategoryOut, status_code=status.HTTP_201_CREATED)
def admin_create_category(
    payload: CategoryCreateRequest,
    request: Request,
    actor: User = Depends(require_roles("admin", "super_admin")),
    db: Session = Depends(get_db),
):
    req_id, ip, _ = get_request_meta(request)
    return create_category(db, payload, actor=actor, request_id=req_id, ip_address=ip)


@router.patch("/categories/{category_id}", response_model=CategoryOut)
def admin_update_category(
    category_id: int,
    payload: CategoryUpdateRequest,
    request: Request,
    actor: User = Depends(require_roles("admin", "super_admin")),
    db: Session = Depends(get_db),
):
    req_id, ip, _ = get_request_meta(request)
    return update_category(db, category_id, payload, actor=actor, request_id=req_id, ip_address=ip)


@router.get("/orders", response_model=PaginatedResponse[OrderOut])
def admin_list_orders(
    q: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=15, ge=1, le=50),
    db: Session = Depends(get_db),
):
    query = db.query(Order)
    if q and q.strip():
        query = query.filter(Order.order_reference.ilike(f"%{q.strip()}%"))
    if status_filter:
        query = query.filter(Order.status == status_filter)
    query = query.order_by(Order.created_at.desc(), Order.id.desc())
    total = query.count()
    rows = query.offset((page - 1) * page_size).limit(page_size).all()
    return build_paginated([serialize_order(db, o) for o in rows], total=total, page=page, page_size=page_size)


@router.patch("/orders/{order_id}/status", response_model=OrderOut)
def admin_update_order_status(
    order_id: int,
    payload: OrderStatusUpdateRequest,
    request: Request,
    actor: User = Depends(require_roles("admin", "super_admin")),
    db: Session = Depends(get_db),
):
    req_id, ip, _ = get_request_meta(request)
    order = db.query(Order).filter(Order.id == order_id).first()
    if order is None:
        raise AppError(404, "order_not_found", "Order not found.")
    return transition_order_status(
        db,
        order=order,
        new_status=payload.status,
        actor=actor,
        note=payload.note,
        request_id=req_id,
        ip_address=ip,
    )


@router.get("/returns", response_model=PaginatedResponse[ReturnRequestOut])
def admin_list_returns(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=15, ge=1, le=50),
    db: Session = Depends(get_db),
):
    q = db.query(ReturnRequest)
    if status_filter:
        q = q.filter(ReturnRequest.status == status_filter)
    q = q.order_by(ReturnRequest.created_at.desc())
    total = q.count()
    rows = q.offset((page - 1) * page_size).limit(page_size).all()
    return build_paginated(
        [serialize_return_request(db, r) for r in rows], total=total, page=page, page_size=page_size
    )


@router.patch("/returns/{return_id}", response_model=ReturnRequestOut)
def admin_review_return(
    return_id: int,
    payload: ReturnReviewUpdateRequest,
    request: Request,
    actor: User = Depends(require_roles("admin", "super_admin")),
    db: Session = Depends(get_db),
):
    req_id, ip, _ = get_request_meta(request)
    return review_return_request(
        db,
        admin=actor,
        return_id=return_id,
        payload=payload,
        request_id=req_id,
        ip_address=ip,
    )


@router.get("/payments", response_model=PaginatedResponse[PaymentOut])
def admin_list_payments(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=15, ge=1, le=50),
    db: Session = Depends(get_db),
):
    q = db.query(Payment)
    if status_filter:
        q = q.filter(Payment.status == status_filter)
    q = q.order_by(Payment.created_at.desc(), Payment.id.desc())
    total = q.count()
    rows = q.offset((page - 1) * page_size).limit(page_size).all()
    return build_paginated([serialize_payment(db, p) for p in rows], total=total, page=page, page_size=page_size)


@router.get("/refunds", response_model=PaginatedResponse[RefundOut])
def admin_list_refunds(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=15, ge=1, le=50),
    db: Session = Depends(get_db),
):
    q = db.query(Refund).order_by(Refund.created_at.desc(), Refund.id.desc())
    total = q.count()
    rows = q.offset((page - 1) * page_size).limit(page_size).all()
    out: list[RefundOut] = []
    for rf in rows:
        ord_obj = db.query(Order).filter(Order.id == rf.order_id).first()
        out.append(
            RefundOut(
                id=rf.id,
                order_id=rf.order_id,
                order_reference=ord_obj.order_reference if ord_obj else None,
                payment_id=rf.payment_id,
                return_request_id=rf.return_request_id,
                initiated_by_id=rf.initiated_by_id,
                amount=quantize_money(rf.amount),
                currency=rf.currency,
                reason=rf.reason,
                status=rf.status,
                provider_refund_id=rf.provider_refund_id,
                created_at=rf.created_at,
            )
        )
    return build_paginated(out, total=total, page=page, page_size=page_size)


@router.post("/refunds", response_model=RefundOut, status_code=status.HTTP_201_CREATED)
def admin_create_refund(
    payload: RefundCreateRequest,
    request: Request,
    actor: User = Depends(require_roles("admin", "super_admin")),
    db: Session = Depends(get_db),
):
    req_id, ip, _ = get_request_meta(request)
    return process_refund(db, admin=actor, payload=payload, request_id=req_id, ip_address=ip)


@router.get("/inventory", response_model=PaginatedResponse[InventoryOut])
def admin_list_inventory(
    q: Optional[str] = Query(default=None),
    low_stock_only: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    query = db.query(Inventory).join(Product, Inventory.product_id == Product.id).filter(Product.deleted_at.is_(None))
    if q and q.strip():
        term = f"%{q.strip()}%"
        query = query.filter(or_(Product.name.ilike(term), Product.sku.ilike(term)))
    if low_stock_only:
        query = query.filter(Inventory.available_stock <= Inventory.low_stock_threshold)

    query = query.order_by(Inventory.available_stock.asc(), Inventory.id.asc())
    total = query.count()
    rows = query.offset((page - 1) * page_size).limit(page_size).all()
    items: list[InventoryOut] = []
    for inv in rows:
        p = db.query(Product).filter(Product.id == inv.product_id).first()
        v = db.query(ProductVariant).filter(ProductVariant.id == inv.variant_id).first() if inv.variant_id else None
        items.append(
            InventoryOut(
                id=inv.id,
                product_id=inv.product_id,
                product_name=p.name if p else "",
                sku=v.sku if v else (p.sku if p else ""),
                variant_id=inv.variant_id,
                variant_name=f"{v.option_name}: {v.option_value}" if v else None,
                available_stock=inv.available_stock,
                reserved_stock=inv.reserved_stock,
                sold_stock=inv.sold_stock,
                low_stock_threshold=inv.low_stock_threshold,
                is_low_stock=inv.available_stock <= inv.low_stock_threshold,
                updated_at=inv.updated_at,
            )
        )
    return build_paginated(items, total=total, page=page, page_size=page_size)


@router.patch("/inventory/{inventory_id}", response_model=InventoryOut)
def admin_update_inventory(
    inventory_id: int,
    payload: InventoryUpdateRequest,
    request: Request,
    actor: User = Depends(require_roles("admin", "super_admin")),
    db: Session = Depends(get_db),
):
    req_id, ip, _ = get_request_meta(request)
    inv = db.query(Inventory).filter(Inventory.id == inventory_id).first()
    if inv is None:
        raise AppError(404, "inventory_not_found", "Inventory record not found.")

    old_stock = inv.available_stock
    if payload.available_stock is not None:
        inv.available_stock = payload.available_stock
    elif payload.adjustment_delta is not None:
        new_val = inv.available_stock + payload.adjustment_delta
        if new_val < 0:
            raise AppError(400, "negative_inventory", "Available stock cannot become negative.")
        inv.available_stock = new_val

    if payload.low_stock_threshold is not None:
        inv.low_stock_threshold = payload.low_stock_threshold

    delta = inv.available_stock - old_stock
    if delta != 0:
        db.add(
            InventoryMovement(
                inventory_id=inv.id,
                product_id=inv.product_id,
                variant_id=inv.variant_id,
                movement_type="manual_adjustment",
                quantity_change=delta,
                reason=payload.reason.strip(),
                actor_id=actor.id,
            )
        )

    record_audit_event(
        db,
        action_type="inventory.adjusted",
        resource_type="inventory",
        resource_id=inv.id,
        actor=actor,
        request_id=req_id,
        ip_address=ip,
        metadata={"old_stock": old_stock, "new_stock": inv.available_stock, "reason": payload.reason},
    )
    db.commit()
    db.refresh(inv)
    invalidate_catalog_cache()

    p = db.query(Product).filter(Product.id == inv.product_id).first()
    v = db.query(ProductVariant).filter(ProductVariant.id == inv.variant_id).first() if inv.variant_id else None
    return InventoryOut(
        id=inv.id,
        product_id=inv.product_id,
        product_name=p.name if p else "",
        sku=v.sku if v else (p.sku if p else ""),
        variant_id=inv.variant_id,
        variant_name=f"{v.option_name}: {v.option_value}" if v else None,
        available_stock=inv.available_stock,
        reserved_stock=inv.reserved_stock,
        sold_stock=inv.sold_stock,
        low_stock_threshold=inv.low_stock_threshold,
        is_low_stock=inv.available_stock <= inv.low_stock_threshold,
        updated_at=inv.updated_at,
    )


@router.get("/inventory/movements", response_model=list[InventoryMovementOut])
def admin_list_inventory_movements(
    product_id: Optional[int] = Query(default=None),
    db: Session = Depends(get_db),
):
    q = db.query(InventoryMovement)
    if product_id is not None:
        q = q.filter(InventoryMovement.product_id == product_id)
    rows = q.order_by(InventoryMovement.created_at.desc()).limit(100).all()
    return [InventoryMovementOut.model_validate(m) for m in rows]


@router.get("/coupons", response_model=list[CouponOut])
def admin_list_coupons(db: Session = Depends(get_db)):
    rows = db.query(Coupon).order_by(Coupon.created_at.desc()).all()
    return [CouponOut.model_validate(c) for c in rows]


@router.post("/coupons", response_model=CouponOut, status_code=status.HTTP_201_CREATED)
def admin_create_coupon(
    payload: CouponCreateRequest,
    request: Request,
    actor: User = Depends(require_roles("admin", "super_admin")),
    db: Session = Depends(get_db),
):
    req_id, ip, _ = get_request_meta(request)
    code_clean = payload.code.strip().upper()
    if db.query(Coupon).filter(Coupon.code == code_clean).first():
        raise AppError(409, "duplicate_coupon_code", f"Coupon code '{code_clean}' already exists.")
    if payload.discount_type == "percentage" and payload.discount_value > Decimal("100.00"):
        raise AppError(400, "invalid_percentage", "Percentage coupon cannot exceed 100%.")

    coupon = Coupon(
        code=code_clean,
        description=payload.description.strip(),
        discount_type=payload.discount_type,
        discount_value=quantize_money(payload.discount_value),
        min_order_amount=quantize_money(payload.min_order_amount),
        max_discount_amount=quantize_money(payload.max_discount_amount) if payload.max_discount_amount else None,
        starts_at=payload.starts_at,
        expires_at=payload.expires_at,
        usage_limit=payload.usage_limit,
        per_customer_limit=payload.per_customer_limit,
        applicable_product_id=payload.applicable_product_id,
        applicable_category_id=payload.applicable_category_id,
        is_active=payload.is_active,
    )
    db.add(coupon)
    db.flush()
    record_audit_event(
        db,
        action_type="marketing.coupon_created",
        resource_type="coupon",
        resource_id=coupon.id,
        actor=actor,
        request_id=req_id,
        ip_address=ip,
        metadata={"code": coupon.code},
    )
    db.commit()
    db.refresh(coupon)
    return CouponOut.model_validate(coupon)


@router.patch("/coupons/{coupon_id}", response_model=CouponOut)
def admin_update_coupon(
    coupon_id: int,
    payload: CouponUpdateRequest,
    request: Request,
    actor: User = Depends(require_roles("admin", "super_admin")),
    db: Session = Depends(get_db),
):
    req_id, ip, _ = get_request_meta(request)
    coupon = db.query(Coupon).filter(Coupon.id == coupon_id).first()
    if coupon is None:
        raise AppError(404, "coupon_not_found", "Coupon not found.")

    for field in payload.model_fields:
        val = getattr(payload, field)
        if val is not None:
            setattr(coupon, field, val)

    record_audit_event(
        db,
        action_type="marketing.coupon_updated",
        resource_type="coupon",
        resource_id=coupon.id,
        actor=actor,
        request_id=req_id,
        ip_address=ip,
        metadata={"code": coupon.code, "is_active": coupon.is_active},
    )
    db.commit()
    db.refresh(coupon)
    return CouponOut.model_validate(coupon)


@router.get("/promotions", response_model=list[PromotionOut])
def admin_list_promotions(db: Session = Depends(get_db)):
    rows = db.query(Promotion).order_by(Promotion.created_at.desc()).all()
    return [PromotionOut.model_validate(p) for p in rows]


@router.post("/promotions", response_model=PromotionOut, status_code=status.HTTP_201_CREATED)
def admin_create_promotion(
    payload: PromotionCreateRequest,
    request: Request,
    actor: User = Depends(require_roles("admin", "super_admin")),
    db: Session = Depends(get_db),
):
    req_id, ip, _ = get_request_meta(request)
    promo = Promotion(
        name=payload.name.strip(),
        description=payload.description.strip(),
        discount_type=payload.discount_type,
        discount_value=quantize_money(payload.discount_value),
        category_id=payload.category_id,
        starts_at=payload.starts_at,
        ends_at=payload.ends_at,
        is_active=payload.is_active,
    )
    db.add(promo)
    db.flush()
    record_audit_event(
        db,
        action_type="marketing.promotion_created",
        resource_type="promotion",
        resource_id=promo.id,
        actor=actor,
        request_id=req_id,
        ip_address=ip,
        metadata={"name": promo.name},
    )
    db.commit()
    db.refresh(promo)
    return PromotionOut.model_validate(promo)


@router.get("/reviews", response_model=PaginatedResponse[ReviewOut])
def admin_list_reviews(
    moderation_status: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    db: Session = Depends(get_db),
):
    q = db.query(ProductReview)
    if moderation_status:
        q = q.filter(ProductReview.moderation_status == moderation_status)
    q = q.order_by(ProductReview.created_at.desc())
    total = q.count()
    rows = q.offset((page - 1) * page_size).limit(page_size).all()
    out: list[ReviewOut] = []
    for r in rows:
        p = db.query(Product).filter(Product.id == r.product_id).first()
        u = db.query(User).filter(User.id == r.user_id).first()
        out.append(
            ReviewOut(
                id=r.id,
                product_id=r.product_id,
                product_name=p.name if p else None,
                user_id=r.user_id,
                customer_name=f"{u.first_name} {u.last_name}" if u else "Customer",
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


@router.patch("/reviews/{review_id}", response_model=ReviewOut)
def admin_moderate_review(
    review_id: int,
    payload: ReviewModerationRequest,
    request: Request,
    actor: User = Depends(require_roles("admin", "super_admin")),
    db: Session = Depends(get_db),
):
    req_id, ip, _ = get_request_meta(request)
    rev = db.query(ProductReview).filter(ProductReview.id == review_id).first()
    if rev is None:
        raise AppError(404, "review_not_found", "Review not found.")

    rev.moderation_status = payload.moderation_status
    db.flush()
    recalculate_product_rating(db, rev.product_id)

    record_audit_event(
        db,
        action_type="review.moderated",
        resource_type="review",
        resource_id=rev.id,
        actor=actor,
        request_id=req_id,
        ip_address=ip,
        metadata={"moderation_status": rev.moderation_status},
    )
    db.commit()
    db.refresh(rev)
    p = db.query(Product).filter(Product.id == rev.product_id).first()
    u = db.query(User).filter(User.id == rev.user_id).first()
    return ReviewOut(
        id=rev.id,
        product_id=rev.product_id,
        product_name=p.name if p else None,
        user_id=rev.user_id,
        customer_name=f"{u.first_name} {u.last_name}" if u else "Customer",
        rating=rev.rating,
        title=rev.title,
        content=rev.content,
        moderation_status=rev.moderation_status,
        is_verified_purchase=rev.is_verified_purchase,
        created_at=rev.created_at,
        updated_at=rev.updated_at,
    )


@router.post("/import/products", response_model=ImportSummaryOut)
async def admin_import_products_endpoint(
    request: Request,
    file: UploadFile = File(...),
    actor: User = Depends(require_roles("admin", "super_admin")),
    db: Session = Depends(get_db),
):
    req_id, ip, _ = get_request_meta(request)
    return await import_products_from_csv(db, file=file, actor=actor, request_id=req_id, ip_address=ip)


@router.post("/import/inventory", response_model=ImportSummaryOut)
async def admin_import_inventory_endpoint(
    request: Request,
    file: UploadFile = File(...),
    actor: User = Depends(require_roles("admin", "super_admin")),
    db: Session = Depends(get_db),
):
    req_id, ip, _ = get_request_meta(request)
    return await import_inventory_from_csv(db, file=file, actor=actor, request_id=req_id, ip_address=ip)


@router.get("/export/orders")
def admin_export_orders_endpoint(
    request: Request,
    format: str = Query(default="csv", pattern="^(csv|json)$"),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    actor: User = Depends(require_roles("admin", "super_admin")),
    db: Session = Depends(get_db),
):
    req_id, ip, _ = get_request_meta(request)
    fname, mtype, data = generate_admin_export(
        db,
        report_type="orders",
        export_format=format,
        actor=actor,
        status_filter=status_filter,
        request_id=req_id,
        ip_address=ip,
    )
    return Response(
        content=data,
        media_type=mtype,
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@router.get("/export/{report_type}")
def admin_export_generic_endpoint(
    report_type: str,
    request: Request,
    format: str = Query(default="csv", pattern="^(csv|json)$"),
    actor: User = Depends(require_roles("admin", "super_admin")),
    db: Session = Depends(get_db),
):
    req_id, ip, _ = get_request_meta(request)
    fname, mtype, data = generate_admin_export(
        db,
        report_type=report_type,
        export_format=format,
        actor=actor,
        request_id=req_id,
        ip_address=ip,
    )
    return Response(
        content=data,
        media_type=mtype,
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@router.get("/reports/sales")
def admin_sales_report_endpoint(db: Session = Depends(get_db)):
    settled = ["paid", "processing", "shipped", "delivered", "partially_refunded"]
    orders = db.query(Order).filter(Order.status.in_(settled)).all()
    gross = sum((Decimal(str(o.total_amount)) for o in orders), Decimal("0.00"))
    tax_total = sum((Decimal(str(o.tax_amount)) for o in orders), Decimal("0.00"))
    shipping_total = sum((Decimal(str(o.shipping_amount)) for o in orders), Decimal("0.00"))
    discount_total = sum((Decimal(str(o.discount_amount)) for o in orders), Decimal("0.00"))
    refunds_total = (
        db.query(func.coalesce(func.sum(Refund.amount), 0))
        .filter(Refund.status == "succeeded")
        .scalar()
        or 0
    )
    net = gross - Decimal(str(refunds_total))
    avg_order = (gross / len(orders)) if orders else Decimal("0.00")

    return {
        "order_count": len(orders),
        "gross_revenue": str(quantize_money(gross)),
        "net_revenue": str(quantize_money(net)),
        "total_discounts": str(quantize_money(discount_total)),
        "total_tax_collected": str(quantize_money(tax_total)),
        "total_shipping_collected": str(quantize_money(shipping_total)),
        "total_refunds": str(quantize_money(refunds_total)),
        "average_order_value": str(quantize_money(avg_order)),
        "currency": "USD",
    }


@router.get("/logs", response_model=PaginatedResponse[AuditLogOut])
def admin_operational_logs(
    action_type: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    db: Session = Depends(get_db),
):
    q = db.query(AuditLog).filter(~AuditLog.action_type.startswith("superadmin."))
    if action_type:
        q = q.filter(AuditLog.action_type.ilike(f"%{action_type}%"))
    q = q.order_by(AuditLog.created_at.desc())
    total = q.count()
    rows = q.offset((page - 1) * page_size).limit(page_size).all()
    return build_paginated([AuditLogOut.model_validate(a) for a in rows], total=total, page=page, page_size=page_size)
