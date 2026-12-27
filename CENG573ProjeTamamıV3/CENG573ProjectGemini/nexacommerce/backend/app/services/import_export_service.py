from __future__ import annotations

import csv
import hashlib
import io
import json
import uuid
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.config import settings
from app.core.exceptions import AppException
from app.core.redis_client import cache_manager
from app.models.admin import ReportExport, UploadedFile
from app.models.catalog import Category, Inventory, InventoryMovement, Product, ProductCategory, ProductVariant
from app.models.finance import Payment, Refund
from app.models.iam import User, UserRole
from app.models.orders import Order
from app.services.audit_service import record_audit_event
from app.services.catalog_service import slugify


def import_products_csv(
    db: Session,
    csv_bytes: bytes,
    actor: User,
    update_duplicates: bool = True,
    ip_address: str | None = None,
) -> dict[str, Any]:
    try:
        decoded = csv_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise AppException("CSV file must be UTF-8 encoded.", code="INVALID_CSV_ENCODING") from exc

    reader = csv.DictReader(io.StringIO(decoded))
    required_cols = {"sku", "name", "regular_price", "brand"}
    if not reader.fieldnames or not required_cols.issubset({c.strip().lower() for c in reader.fieldnames}):
        raise AppException(
            f"CSV header must include at least: {', '.join(sorted(required_cols))}.",
            code="INVALID_CSV_HEADERS",
        )

    created_count = 0
    updated_count = 0
    row_errors: list[dict[str, Any]] = []

    for row_idx, raw_row in enumerate(reader, start=2):
        row = {k.strip().lower(): (v or "").strip() for k, v in raw_row.items() if k}
        sku = row.get("sku", "").upper()
        name = row.get("name", "")
        brand = row.get("brand", "NexaBrand")

        if not sku or not name:
            row_errors.append({"row": row_idx, "sku": sku, "error": "Missing required sku or name."})
            continue

        try:
            reg_price = Decimal(row["regular_price"])
            if reg_price <= Decimal("0"):
                raise ValueError("Price must be > 0")
            disc_raw = row.get("discount_price")
            disc_price = Decimal(disc_raw) if disc_raw else None
            if disc_price is not None and disc_price >= reg_price:
                raise ValueError("Discount price must be lower than regular price")
            stock_qty = int(row.get("stock", "25") or "25")
            if stock_qty < 0:
                raise ValueError("Stock cannot be negative")
        except (InvalidOperation, ValueError) as exc:
            row_errors.append({"row": row_idx, "sku": sku, "error": f"Invalid numeric field: {exc}"})
            continue

        cat_obj: Category | None = None
        cat_slug = slugify(row.get("category", "")) if row.get("category") else ""
        if cat_slug:
            cat_obj = db.scalar(select(Category).where(Category.slug == cat_slug))
            if cat_obj is None:
                cat_obj = Category(name=row["category"], slug=cat_slug, is_active=True)
                db.add(cat_obj)
                db.flush()

        existing = db.scalar(select(Product).where(Product.sku == sku))
        if existing is not None:
            if not update_duplicates:
                row_errors.append({"row": row_idx, "sku": sku, "error": "Duplicate SKU skipped."})
                continue
            existing.name = name
            existing.brand = brand
            existing.regular_price = reg_price
            existing.discount_price = disc_price
            if row.get("short_description"):
                existing.short_description = row["short_description"][:500]
            if row.get("detailed_description"):
                existing.detailed_description = row["detailed_description"]
            if cat_obj:
                existing.primary_category_id = cat_obj.id
            inv = db.scalar(
                select(Inventory).where(Inventory.product_id == existing.id, Inventory.variant_id.is_(None))
            )
            if inv is not None and "stock" in row and row["stock"]:
                delta = stock_qty - inv.available_stock
                inv.available_stock = stock_qty
                inv.version += 1
                db.add(
                    InventoryMovement(
                        inventory_id=inv.id,
                        movement_type="import",
                        quantity_delta=delta,
                        available_after=stock_qty,
                        reserved_after=inv.reserved_stock,
                        sold_after=inv.sold_stock,
                        reference_type="csv_import",
                        reason="CSV product import stock sync",
                        actor_id=actor.id,
                    )
                )
            updated_count += 1
        else:
            base_slug = slugify(name)
            slug = base_slug
            counter = 2
            while db.scalar(select(Product).where(Product.slug == slug)) is not None:
                slug = f"{base_slug}-{counter}"
                counter += 1

            product = Product(
                sku=sku,
                name=name,
                slug=slug,
                short_description=(row.get("short_description") or f"{name} by {brand}")[:500],
                detailed_description=row.get("detailed_description") or f"High-performance {name} engineered by {brand}.",
                primary_category_id=cat_obj.id if cat_obj else None,
                brand=brand,
                regular_price=reg_price,
                discount_price=disc_price,
                status=row.get("status") if row.get("status") in ("active", "draft", "inactive") else "active",
            )
            db.add(product)
            db.flush()
            if cat_obj:
                db.add(ProductCategory(product_id=product.id, category_id=cat_obj.id, is_primary=True))
            inv = Inventory(product_id=product.id, variant_id=None, available_stock=stock_qty)
            db.add(inv)
            db.flush()
            db.add(
                InventoryMovement(
                    inventory_id=inv.id,
                    movement_type="import",
                    quantity_delta=stock_qty,
                    available_after=stock_qty,
                    reserved_after=0,
                    sold_after=0,
                    reference_type="csv_import",
                    reason="Initial stock from CSV product import",
                    actor_id=actor.id,
                )
            )
            created_count += 1

    record_audit_event(
        db,
        action_type="import.products_csv",
        resource_type="product",
        actor=actor,
        ip_address=ip_address,
        metadata={"created": created_count, "updated": updated_count, "errors": len(row_errors)},
    )
    db.commit()
    cache_manager.invalidate_prefix("catalog:")
    return {
        "created_count": created_count,
        "updated_count": updated_count,
        "error_count": len(row_errors),
        "row_errors": row_errors,
    }


def import_inventory_csv(
    db: Session,
    csv_bytes: bytes,
    actor: User,
    ip_address: str | None = None,
) -> dict[str, Any]:
    try:
        decoded = csv_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise AppException("CSV file must be UTF-8 encoded.", code="INVALID_CSV_ENCODING") from exc

    reader = csv.DictReader(io.StringIO(decoded))
    if not reader.fieldnames or not {"sku", "available_stock"}.issubset({c.strip().lower() for c in reader.fieldnames}):
        raise AppException("Inventory CSV must include 'sku' and 'available_stock' columns.", code="INVALID_CSV_HEADERS")

    updated_count = 0
    row_errors: list[dict[str, Any]] = []

    for row_idx, raw_row in enumerate(reader, start=2):
        row = {k.strip().lower(): (v or "").strip() for k, v in raw_row.items() if k}
        sku = row.get("sku", "").upper()
        try:
            new_stock = int(row["available_stock"])
            if new_stock < 0:
                raise ValueError("Stock must be >= 0")
        except ValueError as exc:
            row_errors.append({"row": row_idx, "sku": sku, "error": str(exc)})
            continue

        variant = db.scalar(select(ProductVariant).where(ProductVariant.sku == sku))
        inv: Inventory | None = None
        if variant is not None:
            inv = db.scalar(select(Inventory).where(Inventory.variant_id == variant.id))
        else:
            prod = db.scalar(select(Product).where(Product.sku == sku))
            if prod is not None:
                inv = db.scalar(select(Inventory).where(Inventory.product_id == prod.id, Inventory.variant_id.is_(None)))

        if inv is None:
            row_errors.append({"row": row_idx, "sku": sku, "error": "SKU not found in catalog."})
            continue

        delta = new_stock - inv.available_stock
        inv.available_stock = new_stock
        inv.version += 1
        db.add(
            InventoryMovement(
                inventory_id=inv.id,
                movement_type="import",
                quantity_delta=delta,
                available_after=new_stock,
                reserved_after=inv.reserved_stock,
                sold_after=inv.sold_stock,
                reference_type="csv_inventory_import",
                reason=row.get("reason") or "CSV inventory import",
                actor_id=actor.id,
            )
        )
        updated_count += 1

    record_audit_event(
        db,
        action_type="import.inventory_csv",
        resource_type="inventory",
        actor=actor,
        ip_address=ip_address,
        metadata={"updated": updated_count, "errors": len(row_errors)},
    )
    db.commit()
    cache_manager.invalidate_prefix("catalog:")
    return {"updated_count": updated_count, "error_count": len(row_errors), "row_errors": row_errors}


def _persist_export_artifact(
    db: Session,
    *,
    export_type: str,
    fmt: str,
    content_bytes: bytes,
    filename: str,
    content_type: str,
    row_count: int,
    filters: dict[str, Any],
    actor: User,
    ip_address: str | None = None,
) -> tuple[Path, ReportExport]:
    exports_dir = Path(settings.UPLOAD_DIRECTORY) / "private" / "exports"
    exports_dir.mkdir(parents=True, exist_ok=True)
    stored_name = f"{uuid.uuid4().hex[:12]}_{filename}"
    path = exports_dir / stored_name
    path.write_bytes(content_bytes)

    uf = UploadedFile(
        owner_id=actor.id,
        original_filename=filename,
        stored_filename=stored_name,
        storage_path=str(path),
        public_url=None,
        content_type=content_type,
        file_size=len(content_bytes),
        checksum_sha256=hashlib.sha256(content_bytes).hexdigest(),
        visibility="private",
        purpose="report_export",
    )
    db.add(uf)
    db.flush()

    exp = ReportExport(
        export_type=export_type,
        format=fmt,
        status="completed",
        filters_json=filters,
        row_count=row_count,
        file_id=uf.id,
        requested_by=actor.id,
    )
    db.add(exp)
    record_audit_event(
        db,
        action_type=f"export.{export_type}",
        resource_type="report_export",
        actor=actor,
        ip_address=ip_address,
        metadata={"row_count": row_count, "format": fmt},
    )
    db.commit()
    return path, exp


def export_orders_csv(
    db: Session,
    actor: User,
    status_filter: str | None = None,
    ip_address: str | None = None,
) -> Path:
    stmt = select(Order).options(selectinload(Order.user)).order_by(Order.created_at.desc())
    if status_filter:
        stmt = stmt.where(Order.status == status_filter)
    orders = db.scalars(stmt).all()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "order_reference",
            "customer_email",
            "status",
            "subtotal",
            "discount_amount",
            "tax_amount",
            "shipping_amount",
            "total_amount",
            "currency",
            "placed_at",
        ]
    )
    for o in orders:
        writer.writerow(
            [
                o.order_reference,
                o.user.email if o.user else "",
                o.status,
                f"{o.subtotal:.2f}",
                f"{o.discount_amount:.2f}",
                f"{o.tax_amount:.2f}",
                f"{o.shipping_amount:.2f}",
                f"{o.total_amount:.2f}",
                o.currency,
                o.placed_at.isoformat(),
            ]
        )

    path, _ = _persist_export_artifact(
        db,
        export_type="orders_csv",
        fmt="csv",
        content_bytes=buf.getvalue().encode("utf-8"),
        filename="nexacommerce_orders_export.csv",
        content_type="text/csv",
        row_count=len(orders),
        filters={"status": status_filter},
        actor=actor,
        ip_address=ip_address,
    )
    return path


def export_products_csv(db: Session, actor: User, ip_address: str | None = None) -> Path:
    products = db.scalars(
        select(Product)
        .options(selectinload(Product.primary_category), selectinload(Product.inventory_records))
        .where(Product.deleted_at.is_(None))
        .order_by(Product.id.asc())
    ).all()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["sku", "name", "brand", "category", "regular_price", "discount_price", "status", "available_stock"])
    for p in products:
        stock = sum(r.available_stock for r in p.inventory_records)
        writer.writerow(
            [
                p.sku,
                p.name,
                p.brand,
                p.primary_category.name if p.primary_category else "",
                f"{p.regular_price:.2f}",
                f"{p.discount_price:.2f}" if p.discount_price is not None else "",
                p.status,
                stock,
            ]
        )

    path, _ = _persist_export_artifact(
        db,
        export_type="products_csv",
        fmt="csv",
        content_bytes=buf.getvalue().encode("utf-8"),
        filename="nexacommerce_products_export.csv",
        content_type="text/csv",
        row_count=len(products),
        filters={},
        actor=actor,
        ip_address=ip_address,
    )
    return path


def export_customers_csv(db: Session, actor: User, ip_address: str | None = None) -> Path:
    users = db.scalars(
        select(User)
        .options(selectinload(User.user_roles).selectinload(UserRole.role))
        .where(User.deleted_at.is_(None))
        .order_by(User.id.asc())
    ).all()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["id", "email", "first_name", "last_name", "roles", "is_active", "is_verified", "created_at"])
    for u in users:
        writer.writerow(
            [
                u.id,
                u.email,
                u.first_name,
                u.last_name,
                ",".join(u.role_names),
                u.is_active,
                u.is_verified,
                u.created_at.isoformat(),
            ]
        )

    path, _ = _persist_export_artifact(
        db,
        export_type="customers_csv",
        fmt="csv",
        content_bytes=buf.getvalue().encode("utf-8"),
        filename="nexacommerce_customers_export.csv",
        content_type="text/csv",
        row_count=len(users),
        filters={},
        actor=actor,
        ip_address=ip_address,
    )
    return path


def export_financial_csv(db: Session, actor: User, ip_address: str | None = None) -> Path:
    payments = db.scalars(select(Payment).options(selectinload(Payment.order)).order_by(Payment.created_at.desc())).all()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        ["payment_reference", "order_reference", "provider", "status", "amount", "refunded_amount", "net_amount", "currency", "created_at"]
    )
    for pm in payments:
        net = Decimal(pm.amount) - Decimal(pm.refunded_amount)
        writer.writerow(
            [
                pm.payment_reference,
                pm.order.order_reference if pm.order else "",
                pm.provider,
                pm.status,
                f"{pm.amount:.2f}",
                f"{pm.refunded_amount:.2f}",
                f"{net:.2f}",
                pm.currency,
                pm.created_at.isoformat(),
            ]
        )

    path, _ = _persist_export_artifact(
        db,
        export_type="financial_csv",
        fmt="csv",
        content_bytes=buf.getvalue().encode("utf-8"),
        filename="nexacommerce_financial_report.csv",
        content_type="text/csv",
        row_count=len(payments),
        filters={},
        actor=actor,
        ip_address=ip_address,
    )
    return path


def export_sales_report_json(
    db: Session, report_data: dict[str, Any], actor: User, ip_address: str | None = None
) -> Path:
    raw = json.dumps(report_data, indent=2, default=str).encode("utf-8")
    path, _ = _persist_export_artifact(
        db,
        export_type="sales_json",
        fmt="json",
        content_bytes=raw,
        filename="nexacommerce_sales_report.json",
        content_type="application/json",
        row_count=len(report_data.get("daily_series", [])),
        filters={},
        actor=actor,
        ip_address=ip_address,
    )
    return path
