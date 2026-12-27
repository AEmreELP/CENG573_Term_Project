from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models.admin import AuditLog
from app.models.catalog import Inventory, Product
from app.models.finance import Payment, Refund
from app.models.iam import User, UserSession
from app.models.orders import Order, OrderItem, ReturnRequest

REVENUE_STATUSES = ("paid", "processing", "shipped", "delivered", "return_requested", "partially_refunded")


def generate_admin_dashboard_summary(db: Session) -> dict[str, Any]:
    orders = db.scalars(select(Order).order_by(Order.placed_at.desc())).all()
    total_sales = sum(
        (Decimal(o.total_amount) for o in orders if o.status in REVENUE_STATUSES),
        Decimal("0.00"),
    )
    total_orders = len(orders)
    pending_orders = sum(1 for o in orders if o.status in ("pending_payment", "paid", "processing"))

    status_dist: dict[str, int] = defaultdict(int)
    daily_revenue: dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
    daily_orders: dict[str, int] = defaultdict(int)

    for o in orders:
        status_dist[o.status] += 1
        day_key = o.placed_at.strftime("%Y-%m-%d")
        daily_orders[day_key] += 1
        if o.status in REVENUE_STATUSES:
            daily_revenue[day_key] += Decimal(o.total_amount)

    total_customers = int(db.scalar(select(func.count(User.id)).where(User.deleted_at.is_(None))) or 0)
    total_products = int(db.scalar(select(func.count(Product.id)).where(Product.deleted_at.is_(None))) or 0)
    pending_returns = int(
        db.scalar(select(func.count(ReturnRequest.id)).where(ReturnRequest.status == "requested")) or 0
    )

    low_stock_rows = db.scalars(
        select(Inventory)
        .options(selectinload(Inventory.product), selectinload(Inventory.variant))
        .where(Inventory.available_stock <= Inventory.low_stock_threshold)
        .order_by(Inventory.available_stock.asc())
        .limit(10)
    ).all()

    recent_payments = db.scalars(
        select(Payment).options(selectinload(Payment.order)).order_by(Payment.created_at.desc()).limit(8)
    ).all()

    recent_activity = db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(10)).all()

    sorted_days = sorted(daily_orders.keys())[-14:]
    sales_chart = [
        {
            "date": day,
            "revenue": float(daily_revenue[day].quantize(Decimal("0.01"))),
            "orders": daily_orders[day],
        }
        for day in sorted_days
    ]

    return {
        "kpis": {
            "total_sales": str(total_sales.quantize(Decimal("0.01"))),
            "total_orders": total_orders,
            "total_customers": total_customers,
            "total_products": total_products,
            "pending_orders": pending_orders,
            "pending_refunds": pending_returns,
            "low_stock_count": len(low_stock_rows),
        },
        "order_status_distribution": dict(status_dist),
        "sales_chart": sales_chart,
        "low_stock_products": [
            {
                "inventory_id": r.id,
                "product_id": r.product_id,
                "product_name": r.product.name if r.product else "",
                "sku": r.variant.sku if r.variant else (r.product.sku if r.product else ""),
                "available_stock": r.available_stock,
                "threshold": r.low_stock_threshold,
            }
            for r in low_stock_rows
        ],
        "recent_transactions": [
            {
                "id": p.id,
                "payment_reference": p.payment_reference,
                "order_reference": p.order.order_reference if p.order else "",
                "amount": str(p.amount),
                "currency": p.currency,
                "status": p.status,
                "provider": p.provider,
                "created_at": p.created_at.isoformat(),
            }
            for p in recent_payments
        ],
        "recent_activity": [
            {
                "id": a.id,
                "actor_email": a.actor_email,
                "action_type": a.action_type,
                "resource_type": a.resource_type,
                "resource_id": a.resource_id,
                "outcome": a.outcome,
                "created_at": a.created_at.isoformat(),
            }
            for a in recent_activity
        ],
    }


def generate_sales_report(db: Session) -> dict[str, Any]:
    orders = db.scalars(
        select(Order).options(selectinload(Order.items)).order_by(Order.placed_at.asc())
    ).all()

    gross_sales = Decimal("0.00")
    total_discounts = Decimal("0.00")
    total_tax = Decimal("0.00")
    total_shipping = Decimal("0.00")
    net_revenue = Decimal("0.00")
    daily_map: dict[str, dict[str, Any]] = {}
    product_revenue: dict[str, dict[str, Any]] = {}

    for o in orders:
        if o.status not in REVENUE_STATUSES:
            continue
        gross_sales += Decimal(o.subtotal)
        total_discounts += Decimal(o.discount_amount)
        total_tax += Decimal(o.tax_amount)
        total_shipping += Decimal(o.shipping_amount)
        net_revenue += Decimal(o.total_amount)

        day = o.placed_at.strftime("%Y-%m-%d")
        bucket = daily_map.setdefault(day, {"date": day, "orders": 0, "revenue": Decimal("0.00")})
        bucket["orders"] += 1
        bucket["revenue"] += Decimal(o.total_amount)

        for item in o.items:
            p_entry = product_revenue.setdefault(
                item.sku_snapshot,
                {
                    "sku": item.sku_snapshot,
                    "product_name": item.product_name_snapshot,
                    "units_sold": 0,
                    "revenue": Decimal("0.00"),
                },
            )
            p_entry["units_sold"] += item.quantity
            p_entry["revenue"] += Decimal(item.line_total)

    top_products = sorted(product_revenue.values(), key=lambda x: x["revenue"], reverse=True)[:10]
    return {
        "summary": {
            "gross_sales": str(gross_sales.quantize(Decimal("0.01"))),
            "total_discounts": str(total_discounts.quantize(Decimal("0.01"))),
            "total_tax": str(total_tax.quantize(Decimal("0.01"))),
            "total_shipping": str(total_shipping.quantize(Decimal("0.01"))),
            "net_revenue": str(net_revenue.quantize(Decimal("0.01"))),
            "completed_order_count": sum(b["orders"] for b in daily_map.values()),
        },
        "daily_series": [
            {"date": b["date"], "orders": b["orders"], "revenue": float(b["revenue"].quantize(Decimal("0.01")))}
            for b in daily_map.values()
        ],
        "top_products": [
            {
                "sku": tp["sku"],
                "product_name": tp["product_name"],
                "units_sold": tp["units_sold"],
                "revenue": str(tp["revenue"].quantize(Decimal("0.01"))),
            }
            for tp in top_products
        ],
    }


def generate_financial_reconciliation_report(db: Session) -> dict[str, Any]:
    payments = db.scalars(select(Payment)).all()
    refunds = db.scalars(select(Refund)).all()

    gross_captured = sum(
        (Decimal(p.amount) for p in payments if p.status in ("succeeded", "partially_refunded", "refunded")),
        Decimal("0.00"),
    )
    total_refunded = sum(
        (Decimal(r.amount) for r in refunds if r.status == "succeeded"),
        Decimal("0.00"),
    )
    failed_volume = sum(
        (Decimal(p.amount) for p in payments if p.status == "failed"),
        Decimal("0.00"),
    )
    active_sessions = int(
        db.scalar(select(func.count(UserSession.id)).where(UserSession.is_active.is_(True))) or 0
    )

    by_status: dict[str, int] = defaultdict(int)
    for p in payments:
        by_status[p.status] += 1

    return {
        "gross_captured_volume": str(gross_captured.quantize(Decimal("0.01"))),
        "total_refunded_volume": str(total_refunded.quantize(Decimal("0.01"))),
        "net_settled_volume": str((gross_captured - total_refunded).quantize(Decimal("0.01"))),
        "failed_payment_volume": str(failed_volume.quantize(Decimal("0.01"))),
        "total_payment_count": len(payments),
        "total_refund_count": len(refunds),
        "payment_status_breakdown": dict(by_status),
        "active_user_sessions": active_sessions,
    }
