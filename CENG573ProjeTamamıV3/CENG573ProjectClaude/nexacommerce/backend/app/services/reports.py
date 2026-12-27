"""Dashboard figures, sales reports, CSV/JSON exports, CSV imports and PDF invoices."""
import csv
import io
import json
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError, Invalid
from app.core.security import now
from app.models import (AuditLog, Category, Inventory, Invoice, Order, Payment, Product, Refund, ReportExport, Role,
                        User)
from app.services import audit, inventory

PAID = ("paid", "processing", "shipped", "delivered", "return_requested", "returned", "partially_refunded", "refunded")


def _range(stmt, column, start: date | None, end: date | None):
    if start:
        stmt = stmt.where(column >= datetime.combine(start, datetime.min.time()).astimezone())
    if end:
        stmt = stmt.where(column < datetime.combine(end + timedelta(days=1), datetime.min.time()).astimezone())
    return stmt


def sales(db: Session, start: date | None = None, end: date | None = None) -> dict:
    day = func.date(Order.paid_at)
    stmt = _range(select(day, func.count(), func.sum(Order.total), func.sum(Order.tax_amount),
                         func.sum(Order.discount_amount)).where(Order.paid_at.is_not(None)), Order.paid_at, start, end)
    rows = [{"date": str(d), "orders": c, "gross": str(g), "tax": str(t), "discount": str(x)}
            for d, c, g, t, x in db.execute(stmt.group_by(day).order_by(day))]
    refunds = db.scalar(_range(select(func.coalesce(func.sum(Refund.amount), 0)).where(Refund.status == "succeeded"),
                               Refund.created_at, start, end))
    gross = sum((Decimal(r["gross"]) for r in rows), Decimal("0.00"))
    return {"rows": rows, "gross": str(gross), "refunds": str(refunds), "net": str(gross - refunds),
            "orders": sum(r["orders"] for r in rows)}


def dashboard(db: Session) -> dict:
    count = lambda model, *where: db.scalar(select(func.count()).select_from(model).where(*where))  # noqa: E731
    gross = db.scalar(select(func.coalesce(func.sum(Order.total), 0)).where(Order.paid_at.is_not(None)))
    refunded = db.scalar(select(func.coalesce(func.sum(Refund.amount), 0)).where(Refund.status == "succeeded"))
    customers = db.scalar(select(func.count()).select_from(User).join(User.roles).where(Role.name == "customer"))
    low = db.execute(select(Product.name, Product.sku, Inventory.on_hand - Inventory.reserved)
                     .join(Product, Product.id == Inventory.product_id)
                     .where(Inventory.on_hand - Inventory.reserved <= Inventory.low_stock_threshold,
                            Product.status == "active", inventory.sellable()).order_by(Inventory.on_hand - Inventory.reserved).limit(10))
    month = date.today() - timedelta(days=90)
    return {
        "total_sales": str(gross), "refunded": str(refunded), "net_revenue": str(gross - refunded),
        "total_orders": count(Order), "total_customers": customers,
        "total_products": count(Product, Product.deleted_at.is_(None)),
        "pending_orders": count(Order, Order.status.in_(["pending_payment", "paid", "processing"])),
        "pending_refunds": count(Refund, Refund.status == "pending"),
        "low_stock": [{"name": n, "sku": s, "available": a} for n, s, a in low],
        "order_status": {s: c for s, c in db.execute(select(Order.status, func.count()).group_by(Order.status))},
        "sales_chart": sales(db, month)["rows"],
        "recent_transactions": [
            {"id": p.id, "order_id": p.order_id, "amount": str(p.amount), "status": p.status,
             "created_at": p.created_at.isoformat()}
            for p in db.scalars(select(Payment).order_by(Payment.created_at.desc()).limit(8))],
        "recent_activity": [
            {"id": a.id, "action": a.action, "actor_role": a.actor_role, "resource": a.resource_type,
             "created_at": a.created_at.isoformat()}
            for a in db.scalars(select(AuditLog).where(AuditLog.actor_role.in_(["admin", "super_admin"]))
                                .order_by(AuditLog.id.desc()).limit(8))],
    }


def safe_cell(value) -> str:
    """Neutralizes spreadsheet formula injection."""
    text = "" if value is None else str(value)
    if text.startswith(("=", "+", "-", "@", "\t", "\r")):
        try:
            Decimal(text)
        except InvalidOperation:
            return "'" + text
    return text


def to_csv(rows: list[dict], columns: list[str]) -> str:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(columns)
    for row in rows:
        writer.writerow([safe_cell(row.get(c)) for c in columns])
    return out.getvalue()


PRODUCT_COLUMNS = ["sku", "name", "category", "brand", "price", "discount_price", "status", "short_description", "stock"]


def _export_rows(db: Session, kind: str, filters: dict) -> tuple[list[dict], list[str]]:
    start = date.fromisoformat(filters["start"]) if filters.get("start") else None
    end = date.fromisoformat(filters["end"]) if filters.get("end") else None
    status = filters.get("status")
    if kind == "orders":
        stmt = _range(select(Order), Order.created_at, start, end).order_by(Order.id)
        if status:
            stmt = stmt.where(Order.status == status)
        return ([{"reference": o.reference, "customer_id": o.user_id, "status": o.status, "total": o.total,
                  "tax": o.tax_amount, "currency": o.currency, "created_at": o.created_at.isoformat()}
                 for o in db.scalars(stmt)],
                ["reference", "customer_id", "status", "total", "tax", "currency", "created_at"])
    if kind == "products":
        base = dict(db.execute(select(Inventory.product_id, func.sum(Inventory.on_hand)).group_by(Inventory.product_id)).all())
        stmt = select(Product).where(Product.deleted_at.is_(None)).order_by(Product.id)
        if status:
            stmt = stmt.where(Product.status == status)
        return ([{"sku": p.sku, "name": p.name, "category": p.categories[0].slug if p.categories else "",
                  "brand": p.brand, "price": p.price, "discount_price": p.discount_price, "status": p.status,
                  "short_description": p.short_description, "stock": base.get(p.id, 0)}
                 for p in db.scalars(stmt)], PRODUCT_COLUMNS)
    if kind == "customers":
        stmt = _range(select(User).join(User.roles).where(Role.name == "customer"), User.created_at, start, end)
        return ([{"id": u.id, "email": u.email, "first_name": u.first_name, "last_name": u.last_name,
                  "active": u.is_active, "created_at": u.created_at.isoformat()}
                 for u in db.scalars(stmt.order_by(User.id))],
                ["id", "email", "first_name", "last_name", "active", "created_at"])
    if kind == "financial":
        return sales(db, start, end)["rows"], ["date", "orders", "gross", "tax", "discount"]
    raise Invalid("Unknown export kind.")


EXPORT_PERMISSION = {"orders": "reports:export", "products": "reports:export",
                     "customers": "customers:export", "financial": "reports:financial"}


def generate_export(db: Session, export: ReportExport) -> None:
    rows, columns = _export_rows(db, export.kind, export.filters)
    export.row_count = len(rows)
    export.content = (to_csv(rows, columns) if export.format == "csv"
                      else json.dumps(rows, default=str, indent=2))
    export.status = "ready"


def create_export(db: Session, actor: User, kind: str, fmt: str, filters: dict, background: bool) -> ReportExport:
    if fmt not in ("csv", "json"):
        raise Invalid("Format must be csv or json.")
    export = ReportExport(requested_by=actor.id, kind=kind, format=fmt, filters=filters, status="pending")
    db.add(export)
    db.flush()
    if not background:
        generate_export(db, export)
    audit.record(db, actor, "data.export", "report", export.id, kind=kind, format=fmt)
    return export


def process_pending_exports(db: Session) -> int:
    rows = db.scalars(select(ReportExport).where(ReportExport.status == "pending").with_for_update(skip_locked=True)).all()
    for export in rows:
        try:
            generate_export(db, export)
        except (AppError, ValueError):
            export.status = "failed"
    db.commit()
    return len(rows)


def _decimal(row: dict, key: str, required: bool = True) -> Decimal | None:
    raw = (row.get(key) or "").strip()
    if not raw and not required:
        return None
    try:
        value = Decimal(raw)
    except InvalidOperation:
        raise Invalid(f"{key} must be a number")
    if not value.is_finite() or value < 0 or value >= 10**9:
        raise Invalid(f"{key} is out of range")
    return value.quantize(Decimal("0.01"))


def import_csv(db: Session, actor: User, data: bytes, kind: str) -> dict:
    """Each row runs in its own savepoint so one bad row does not discard the rest."""
    try:
        reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig")))
        required = {"products": {"sku", "name", "price"}, "inventory": {"sku", "stock"}}[kind]
        if not required <= set(reader.fieldnames or []):
            raise Invalid(f"CSV must contain columns: {', '.join(sorted(required))}")
        rows = list(reader)
    except (UnicodeDecodeError, csv.Error):
        raise Invalid("The file is not a valid UTF-8 CSV.")
    if len(rows) > 5000:
        raise Invalid("At most 5000 rows per import.")
    created = updated = 0
    errors: list[dict] = []
    seen: set[str] = set()
    categories = {c.slug: c for c in db.scalars(select(Category))}
    for number, row in enumerate(rows, start=2):
        savepoint = db.begin_nested()
        try:
            sku = (row.get("sku") or "").strip()
            if not sku or len(sku) > 64:
                raise Invalid("sku is required (max 64 characters)")
            if sku in seen:
                raise Invalid("duplicate sku in file")
            seen.add(sku)
            product = db.scalar(select(Product).where(Product.sku == sku))
            if kind == "inventory":
                stock = int(row["stock"])
                if stock < 0:
                    raise Invalid("stock cannot be negative")
                if product:
                    record = inventory.for_item(db, product.id, None)
                else:
                    from app.models import ProductVariant
                    variant = db.scalar(select(ProductVariant).where(ProductVariant.sku == sku))
                    if not variant:
                        raise Invalid("unknown sku")
                    record = inventory.for_item(db, variant.product_id, variant.id)
                inventory.adjust(db, actor, record.id, stock - record.on_hand, "CSV import", kind="import")
                updated += 1
            else:
                name = (row.get("name") or "").strip()
                if not name or len(name) > 200:
                    raise Invalid("name is required (max 200 characters)")
                price, discount = _decimal(row, "price"), _decimal(row, "discount_price", required=False)
                if discount is not None and discount >= price:
                    raise Invalid("discount_price must be below price")
                status = (row.get("status") or "draft").strip()
                if status not in ("draft", "active", "inactive"):
                    raise Invalid("status must be draft, active or inactive")
                category = None
                if row.get("category"):
                    category = categories.get(row["category"].strip())
                    if not category:
                        raise Invalid("unknown category slug")
                is_new = product is None
                if is_new:
                    from app.services.catalog import unique_slug
                    product = Product(sku=sku, slug=unique_slug(db, name), categories=[])
                    db.add(product)
                product.name, product.price, product.discount_price, product.status = name, price, discount, status
                product.brand = (row.get("brand") or product.brand or "")[:100]
                product.short_description = (row.get("short_description") or product.short_description or "")[:300]
                if category:
                    product.categories = [category]
                db.flush()
                if is_new:
                    record = Inventory(product_id=product.id, on_hand=0, reserved=0, sold=0)
                    db.add(record)
                    db.flush()
                    stock = int(row.get("stock") or 0)
                    if stock < 0:
                        raise Invalid("stock cannot be negative")
                    if stock:
                        inventory.adjust(db, actor, record.id, stock, "CSV import", kind="import")
                    created += 1
                else:
                    updated += 1
            savepoint.commit()
        except (AppError, ValueError) as exc:
            savepoint.rollback()
            errors.append({"row": number, "message": getattr(exc, "message", "invalid number")})
    audit.record(db, actor, "data.import", kind, None, created=created, updated=updated, failed=len(errors))
    return {"total_rows": len(rows), "created": created, "updated": updated, "failed": len(errors), "errors": errors}


def invoice_pdf(db: Session, order: Order, invoice: Invoice) -> bytes:
    from html import escape as _html_escape

    def escape(text: str) -> str:
        return _html_escape(text, quote=False)

    styles = getSampleStyleSheet()
    out = io.BytesIO()
    address = order.billing_address
    story = [Paragraph("NexaCommerce - Invoice (demo, no fiscal validity)", styles["Title"]),
             Paragraph(f"Invoice {invoice.number}<br/>Order {order.reference}<br/>Date {invoice.created_at:%Y-%m-%d}",
                       styles["Normal"]), Spacer(1, 12),
             Paragraph("<br/>".join(escape(str(address[k])) for k in ("full_name", "line1", "city", "postal_code", "country")),
                       styles["Normal"]), Spacer(1, 12)]
    table = [["Item", "Qty", "Unit", "Discount", "Tax", "Total"]]
    table += [[Paragraph(escape(i.product_name), styles["BodyText"]), i.quantity, str(i.unit_price),
               str(i.discount_amount), str(i.tax_amount), str(i.line_total)] for i in order.items]
    for label, value in (("Subtotal", order.subtotal), ("Discount", -order.discount_amount), ("Tax", order.tax_amount),
                         ("Shipping", order.shipping_amount), (f"Total ({order.currency})", order.total)):
        table.append(["", "", "", "", label, str(value)])
    grid = Table(table, colWidths=[190, 35, 60, 55, 75, 65])
    grid.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                              ("LINEBELOW", (0, 0), (-1, len(order.items)), 0.25, colors.grey)]))
    story.append(grid)
    SimpleDocTemplate(out, pagesize=A4, title=invoice.number).build(story)
    return out.getvalue()


def expire_time() -> datetime:
    return now()
