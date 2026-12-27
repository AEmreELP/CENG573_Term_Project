import csv
from decimal import Decimal, InvalidOperation
import io
import json
from pathlib import Path
import secrets
from typing import Optional
from fastapi import UploadFile
from sqlalchemy.orm import Session
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.security import utc_now
from app.models.admin import ReportExport, UploadedFile
from app.models.catalog import Category, Inventory, InventoryMovement, Product
from app.models.commerce import Order
from app.models.finance import Payment, Refund
from app.models.iam import User
from app.schemas.admin import ImportSummaryOut, UploadedFileOut
from app.schemas.common import quantize_money
from app.services.audit_service import record_audit_event
from app.services.catalog_service import invalidate_catalog_cache, slugify

PURPOSE_CONFIG: dict[str, tuple[str, bool, set[str]]] = {
    "product_image": ("public/products", True, {".png", ".jpg", ".jpeg", ".webp", ".svg"}),
    "profile_avatar": ("private/avatars", False, {".png", ".jpg", ".jpeg", ".webp", ".svg"}),
    "support_attachment": ("private/support", False, {".png", ".jpg", ".jpeg", ".webp", ".pdf", ".txt"}),
    "return_attachment": ("private/returns", False, {".png", ".jpg", ".jpeg", ".webp", ".pdf", ".txt"}),
}

FORBIDDEN_EXTENSIONS = {".exe", ".sh", ".bat", ".cmd", ".php", ".py", ".js", ".html", ".htm", ".dll", ".so"}


def serialize_uploaded_file(f: UploadedFile) -> UploadedFileOut:
    dl = f"/media/products/{f.stored_filename}" if f.is_public else f"/api/v1/files/{f.id}"
    return UploadedFileOut(
        id=f.id,
        owner_id=f.owner_id,
        purpose=f.purpose,
        original_filename=f.original_filename,
        stored_filename=f.stored_filename,
        content_type=f.content_type,
        size_bytes=f.size_bytes,
        is_public=f.is_public,
        download_url=dl,
        created_at=f.created_at,
    )


async def handle_file_upload(
    db: Session,
    *,
    file: UploadFile,
    purpose: str,
    user: User,
    request_id: str,
    ip_address: str,
) -> UploadedFileOut:
    settings = get_settings()
    if purpose not in PURPOSE_CONFIG:
        raise AppError(
            400,
            "invalid_upload_purpose",
            f"Unsupported upload purpose '{purpose}'. Expected one of: {', '.join(PURPOSE_CONFIG)}.",
        )

    if purpose == "product_image" and not {"admin", "super_admin"}.intersection(user.role_names):
        raise AppError(403, "forbidden_product_image_upload", "Only administrators can upload public product images.")

    orig_name = Path(file.filename or "upload.bin").name
    ext = Path(orig_name).suffix.lower()
    subdir, is_public, allowed_exts = PURPOSE_CONFIG[purpose]

    if ext in FORBIDDEN_EXTENSIONS or ext not in allowed_exts:
        raise AppError(
            400,
            "unsupported_file_type",
            f"File extension '{ext or 'none'}' is not permitted for '{purpose}'.",
        )

    content = await file.read()
    size = len(content)
    if size == 0:
        raise AppError(400, "empty_file", "Uploaded file cannot be empty.")
    if size > settings.MAX_UPLOAD_SIZE:
        raise AppError(
            413,
            "file_too_large",
            f"File exceeds maximum allowed size of {settings.MAX_UPLOAD_SIZE} bytes.",
        )

    stored_name = f"{purpose}_{secrets.token_hex(12)}{ext}"
    base_dir = Path(settings.UPLOAD_DIRECTORY).resolve()
    target_dir = (base_dir / subdir).resolve()
    target_dir.mkdir(parents=True, exist_ok=True)
    target_path = (target_dir / stored_name).resolve()

    if not str(target_path).startswith(str(base_dir)):
        raise AppError(400, "invalid_path", "Invalid storage destination.")

    target_path.write_bytes(content)
    rel_path = f"{subdir}/{stored_name}"

    record = UploadedFile(
        owner_id=user.id,
        purpose=purpose,
        original_filename=orig_name[:255],
        stored_filename=stored_name,
        relative_path=rel_path,
        content_type=(file.content_type or "application/octet-stream")[:120],
        size_bytes=size,
        is_public=is_public,
    )
    db.add(record)
    db.flush()

    if purpose == "profile_avatar":
        user.avatar_file_id = record.id

    record_audit_event(
        db,
        action_type="file.uploaded",
        resource_type="file",
        resource_id=record.id,
        actor=user,
        request_id=request_id,
        ip_address=ip_address,
        metadata={"purpose": purpose, "size_bytes": size, "is_public": is_public},
    )
    db.commit()
    db.refresh(record)
    return serialize_uploaded_file(record)


def resolve_file_for_download(
    db: Session,
    *,
    file_id: int,
    requester: Optional[User],
) -> tuple[UploadedFile, Path]:
    settings = get_settings()
    record = db.query(UploadedFile).filter(UploadedFile.id == file_id).first()
    if record is None:
        raise AppError(404, "file_not_found", "Requested file was not found.")

    if not record.is_public:
        if requester is None:
            raise AppError(401, "unauthorized_file_access", "Authentication is required to access private files.")
        is_staff = bool({"admin", "super_admin"}.intersection(requester.role_names))
        if not is_staff and record.owner_id != requester.id:
            raise AppError(403, "forbidden_file_access", "You do not have permission to access this file.")

    base_dir = Path(settings.UPLOAD_DIRECTORY).resolve()
    full_path = (base_dir / record.relative_path).resolve()
    if not str(full_path).startswith(str(base_dir)) or not full_path.is_file():
        raise AppError(404, "file_missing_on_disk", "File content is no longer available on disk.")

    return record, full_path


def delete_file_record(
    db: Session,
    *,
    file_id: int,
    requester: User,
    request_id: str,
    ip_address: str,
) -> None:
    settings = get_settings()
    record = db.query(UploadedFile).filter(UploadedFile.id == file_id).first()
    if record is None:
        raise AppError(404, "file_not_found", "File not found.")

    is_staff = bool({"admin", "super_admin"}.intersection(requester.role_names))
    if not is_staff and record.owner_id != requester.id:
        raise AppError(403, "forbidden_file_delete", "You cannot delete a file owned by another user.")

    base_dir = Path(settings.UPLOAD_DIRECTORY).resolve()
    full_path = (base_dir / record.relative_path).resolve()
    if str(full_path).startswith(str(base_dir)) and full_path.is_file():
        full_path.unlink(missing_ok=True)

    db.delete(record)
    record_audit_event(
        db,
        action_type="file.deleted",
        resource_type="file",
        resource_id=file_id,
        actor=requester,
        request_id=request_id,
        ip_address=ip_address,
    )
    db.commit()


async def import_products_from_csv(
    db: Session,
    *,
    file: UploadFile,
    actor: User,
    request_id: str,
    ip_address: str,
) -> ImportSummaryOut:
    raw = await file.read()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise AppError(400, "invalid_csv_encoding", "CSV file must be UTF-8 encoded.")

    reader = csv.DictReader(io.StringIO(text))
    required_cols = {"sku", "name", "regular_price"}
    if not reader.fieldnames or not required_cols.issubset({c.strip() for c in reader.fieldnames}):
        raise AppError(
            400,
            "missing_csv_columns",
            f"CSV must contain at least columns: {', '.join(sorted(required_cols))}.",
        )

    total_rows = 0
    created_count = 0
    updated_count = 0
    errors: list[dict] = []

    for row_idx, row in enumerate(reader, start=2):
        total_rows += 1
        sku = (row.get("sku") or "").strip().upper()
        name = (row.get("name") or "").strip()
        price_raw = (row.get("regular_price") or "").strip()

        if not sku or not name or not price_raw:
            errors.append({"row": row_idx, "sku": sku, "error": "Missing required sku, name, or regular_price."})
            continue

        try:
            reg_price = quantize_money(Decimal(price_raw))
            if reg_price <= Decimal("0.00"):
                raise ValueError("Price must be positive")
        except (InvalidOperation, ValueError):
            errors.append({"row": row_idx, "sku": sku, "error": f"Invalid regular_price '{price_raw}'."})
            continue

        disc_raw = (row.get("discount_price") or "").strip()
        disc_price: Optional[Decimal] = None
        if disc_raw:
            try:
                disc_price = quantize_money(Decimal(disc_raw))
                if disc_price >= reg_price or disc_price <= Decimal("0.00"):
                    errors.append(
                        {"row": row_idx, "sku": sku, "error": "discount_price must be > 0 and < regular_price."}
                    )
                    continue
            except InvalidOperation:
                errors.append({"row": row_idx, "sku": sku, "error": f"Invalid discount_price '{disc_raw}'."})
                continue

        stock_raw = (row.get("stock_quantity") or "10").strip()
        try:
            stock_qty = int(stock_raw)
            if stock_qty < 0:
                raise ValueError
        except ValueError:
            errors.append({"row": row_idx, "sku": sku, "error": f"Invalid stock_quantity '{stock_raw}'."})
            continue

        cat_name = (row.get("category") or "").strip()
        cat_obj: Optional[Category] = None
        if cat_name:
            cat_slug = slugify(cat_name)
            cat_obj = (
                db.query(Category)
                .filter((Category.slug == cat_slug) | (Category.name == cat_name))
                .first()
            )
            if cat_obj is None:
                cat_obj = Category(name=cat_name, slug=cat_slug, description=f"{cat_name} products")
                db.add(cat_obj)
                db.flush()

        existing = db.query(Product).filter(Product.sku == sku).first()
        if existing is not None:
            existing.name = name
            existing.brand = (row.get("brand") or existing.brand).strip()
            existing.short_description = (row.get("short_description") or existing.short_description).strip()
            existing.regular_price = reg_price
            existing.discount_price = disc_price
            existing.status = (row.get("status") or existing.status).strip() or "active"
            existing.deleted_at = None
            if cat_obj:
                existing.primary_category_id = cat_obj.id
                if cat_obj not in existing.categories:
                    existing.categories.append(cat_obj)
            inv = (
                db.query(Inventory)
                .filter(Inventory.product_id == existing.id, Inventory.variant_id.is_(None))
                .first()
            )
            if inv:
                inv.available_stock = stock_qty
            updated_count += 1
        else:
            base_slug = slugify(name)
            slug = base_slug
            k = 1
            while db.query(Product).filter(Product.slug == slug).first() is not None:
                k += 1
                slug = f"{base_slug}-{k}"
            prod = Product(
                sku=sku,
                name=name,
                slug=slug,
                short_description=(row.get("short_description") or name).strip()[:500],
                detailed_description=(row.get("detailed_description") or name).strip(),
                primary_category_id=cat_obj.id if cat_obj else None,
                brand=(row.get("brand") or "NexaBrand").strip(),
                regular_price=reg_price,
                discount_price=disc_price,
                status=(row.get("status") or "active").strip() or "active",
            )
            if cat_obj:
                prod.categories.append(cat_obj)
            db.add(prod)
            db.flush()
            inv = Inventory(product_id=prod.id, variant_id=None, available_stock=stock_qty)
            db.add(inv)
            db.flush()
            db.add(
                InventoryMovement(
                    inventory_id=inv.id,
                    product_id=prod.id,
                    movement_type="csv_import",
                    quantity_change=stock_qty,
                    reason="CSV product import",
                    actor_id=actor.id,
                )
            )
            created_count += 1

    record_audit_event(
        db,
        action_type="admin.import_products_csv",
        resource_type="product",
        actor=actor,
        request_id=request_id,
        ip_address=ip_address,
        metadata={
            "total_rows": total_rows,
            "created": created_count,
            "updated": updated_count,
            "errors": len(errors),
        },
    )
    db.commit()
    invalidate_catalog_cache()
    return ImportSummaryOut(
        total_rows=total_rows,
        created_count=created_count,
        updated_count=updated_count,
        error_count=len(errors),
        errors=errors,
    )


async def import_inventory_from_csv(
    db: Session,
    *,
    file: UploadFile,
    actor: User,
    request_id: str,
    ip_address: str,
) -> ImportSummaryOut:
    raw = await file.read()
    text = raw.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames or not {"sku", "available_stock"}.issubset({c.strip() for c in reader.fieldnames}):
        raise AppError(400, "missing_csv_columns", "Inventory CSV requires columns: sku, available_stock.")

    total_rows = 0
    updated_count = 0
    errors: list[dict] = []

    for row_idx, row in enumerate(reader, start=2):
        total_rows += 1
        sku = (row.get("sku") or "").strip().upper()
        qty_raw = (row.get("available_stock") or "").strip()
        try:
            qty = int(qty_raw)
            if qty < 0:
                raise ValueError
        except ValueError:
            errors.append({"row": row_idx, "sku": sku, "error": f"Invalid available_stock '{qty_raw}'."})
            continue

        prod = db.query(Product).filter(Product.sku == sku).first()
        if prod is None:
            errors.append({"row": row_idx, "sku": sku, "error": "SKU not found."})
            continue

        inv = (
            db.query(Inventory)
            .filter(Inventory.product_id == prod.id, Inventory.variant_id.is_(None))
            .first()
        )
        if inv is None:
            inv = Inventory(product_id=prod.id, variant_id=None, available_stock=0)
            db.add(inv)
            db.flush()
        delta = qty - inv.available_stock
        inv.available_stock = qty
        db.add(
            InventoryMovement(
                inventory_id=inv.id,
                product_id=prod.id,
                movement_type="csv_inventory_import",
                quantity_change=delta,
                reason="CSV inventory bulk update",
                actor_id=actor.id,
            )
        )
        updated_count += 1

    record_audit_event(
        db,
        action_type="admin.import_inventory_csv",
        resource_type="inventory",
        actor=actor,
        request_id=request_id,
        ip_address=ip_address,
        metadata={"total_rows": total_rows, "updated": updated_count, "errors": len(errors)},
    )
    db.commit()
    invalidate_catalog_cache()
    return ImportSummaryOut(
        total_rows=total_rows,
        created_count=0,
        updated_count=updated_count,
        error_count=len(errors),
        errors=errors,
    )


def generate_admin_export(
    db: Session,
    *,
    report_type: str,
    export_format: str,
    actor: User,
    status_filter: Optional[str] = None,
    request_id: str,
    ip_address: str,
) -> tuple[str, str, bytes]:
    settings = get_settings()
    rows: list[dict] = []

    if report_type == "orders":
        q = db.query(Order).order_by(Order.id.desc())
        if status_filter:
            q = q.filter(Order.status == status_filter)
        for o in q.all():
            rows.append(
                {
                    "order_id": o.id,
                    "order_reference": o.order_reference,
                    "user_id": o.user_id,
                    "status": o.status,
                    "subtotal": str(quantize_money(o.subtotal_amount)),
                    "discount": str(quantize_money(o.discount_amount)),
                    "tax": str(quantize_money(o.tax_amount)),
                    "shipping": str(quantize_money(o.shipping_amount)),
                    "total": str(quantize_money(o.total_amount)),
                    "currency": o.currency,
                    "created_at": o.created_at.isoformat(),
                }
            )
    elif report_type == "products":
        for p in db.query(Product).filter(Product.deleted_at.is_(None)).order_by(Product.id.asc()).all():
            inv = (
                db.query(Inventory)
                .filter(Inventory.product_id == p.id, Inventory.variant_id.is_(None))
                .first()
            )
            rows.append(
                {
                    "sku": p.sku,
                    "name": p.name,
                    "brand": p.brand,
                    "category": p.primary_category.name if p.primary_category else "",
                    "regular_price": str(quantize_money(p.regular_price)),
                    "discount_price": str(quantize_money(p.discount_price)) if p.discount_price else "",
                    "stock_quantity": inv.available_stock if inv else 0,
                    "status": p.status,
                }
            )
    elif report_type == "customers":
        for u in db.query(User).filter(User.deleted_at.is_(None)).order_by(User.id.asc()).all():
            rows.append(
                {
                    "user_id": u.id,
                    "email": u.email,
                    "first_name": u.first_name,
                    "last_name": u.last_name,
                    "roles": ",".join(u.role_names),
                    "is_active": u.is_active,
                    "is_verified": u.is_verified,
                    "created_at": u.created_at.isoformat(),
                }
            )
    elif report_type == "financial":
        for pay in db.query(Payment).order_by(Payment.id.desc()).all():
            rows.append(
                {
                    "payment_id": pay.id,
                    "order_id": pay.order_id,
                    "provider": pay.provider,
                    "status": pay.status,
                    "amount": str(quantize_money(pay.amount)),
                    "refunded_amount": str(quantize_money(pay.refunded_amount)),
                    "net_amount": str(quantize_money(Decimal(str(pay.amount)) - Decimal(str(pay.refunded_amount)))),
                    "currency": pay.currency,
                    "created_at": pay.created_at.isoformat(),
                }
            )
    else:
        raise AppError(400, "invalid_report_type", f"Unsupported report type '{report_type}'.")

    fmt = export_format.lower()
    now_tag = utc_now().strftime("%Y%m%d_%H%M%S")
    if fmt == "json":
        payload_bytes = json.dumps({"report_type": report_type, "count": len(rows), "items": rows}, indent=2).encode(
            "utf-8"
        )
        media_type = "application/json"
        filename = f"nexacommerce_{report_type}_{now_tag}.json"
    else:
        buf = io.StringIO()
        fieldnames = list(rows[0].keys()) if rows else ["empty"]
        writer = csv.DictWriter(buf, fieldnames=fieldnames)
        writer.writeheader()
        for r in rows:
            writer.writerow(r)
        payload_bytes = buf.getvalue().encode("utf-8")
        media_type = "text/csv"
        filename = f"nexacommerce_{report_type}_{now_tag}.csv"

    export_dir = (Path(settings.UPLOAD_DIRECTORY) / "private" / "exports").resolve()
    export_dir.mkdir(parents=True, exist_ok=True)
    saved_path = export_dir / filename
    saved_path.write_bytes(payload_bytes)

    db.add(
        ReportExport(
            requested_by_id=actor.id,
            report_type=report_type,
            export_format=fmt,
            filters_json={"status": status_filter} if status_filter else {},
            row_count=len(rows),
            file_path=str(saved_path),
        )
    )
    record_audit_event(
        db,
        action_type="admin.data_exported",
        resource_type="report_export",
        actor=actor,
        request_id=request_id,
        ip_address=ip_address,
        metadata={"report_type": report_type, "format": fmt, "row_count": len(rows)},
    )
    db.commit()
    return filename, media_type, payload_bytes
