from __future__ import annotations

from sqlalchemy import select, update
from sqlalchemy.orm import Session, selectinload

from app.core.exceptions import AppException, InventoryConflictError, NotFoundError
from app.core.redis_client import cache_manager
from app.models.catalog import Inventory, InventoryMovement, Product, ProductVariant
from app.models.iam import User
from app.schemas.catalog import InventoryAdjustRequest, InventoryMovementResponse, InventoryRecordResponse
from app.services.audit_service import record_audit_event
from app.services.notification_service import create_and_dispatch_notification


def get_inventory_record(
    db: Session,
    product_id: int,
    variant_id: int | None = None,
    lock_for_update: bool = False,
) -> Inventory | None:
    stmt = select(Inventory).where(
        Inventory.product_id == product_id,
        Inventory.variant_id == variant_id if variant_id is not None else Inventory.variant_id.is_(None),
    )
    if lock_for_update and db.bind is not None and db.bind.dialect.name != "sqlite":
        stmt = stmt.with_for_update()
    inv = db.scalar(stmt)
    if inv is None and variant_id is not None:
        # Fallback to base product inventory only if no variant-specific record exists
        fallback = select(Inventory).where(Inventory.product_id == product_id, Inventory.variant_id.is_(None))
        if lock_for_update and db.bind is not None and db.bind.dialect.name != "sqlite":
            fallback = fallback.with_for_update()
        inv = db.scalar(fallback)
    return inv


def get_product_total_available_stock(db: Session, product: Product) -> int:
    records = product.inventory_records
    if not records:
        records = list(db.scalars(select(Inventory).where(Inventory.product_id == product.id)).all())
    if not records:
        return 0
    variant_records = [r for r in records if r.variant_id is not None]
    if variant_records:
        return sum(max(0, r.available_stock) for r in variant_records)
    return sum(max(0, r.available_stock) for r in records)


def _record_movement(
    db: Session,
    inv: Inventory,
    *,
    movement_type: str,
    quantity_delta: int,
    reference_type: str | None = None,
    reference_id: str | int | None = None,
    reason: str | None = None,
    actor_id: int | None = None,
) -> InventoryMovement:
    mv = InventoryMovement(
        inventory_id=inv.id,
        movement_type=movement_type,
        quantity_delta=quantity_delta,
        available_after=inv.available_stock,
        reserved_after=inv.reserved_stock,
        sold_after=inv.sold_stock,
        reference_type=reference_type,
        reference_id=str(reference_id) if reference_id is not None else None,
        reason=reason,
        actor_id=actor_id,
    )
    db.add(mv)
    return mv


def reserve_stock(
    db: Session,
    *,
    product_id: int,
    variant_id: int | None,
    quantity: int,
    order_reference: str,
    actor_id: int | None = None,
) -> Inventory:
    inv = get_inventory_record(db, product_id, variant_id, lock_for_update=True)
    if inv is None:
        raise InventoryConflictError("No inventory record configured for requested product.")

    current_version = inv.version
    stmt = (
        update(Inventory)
        .where(
            Inventory.id == inv.id,
            Inventory.version == current_version,
            Inventory.available_stock >= quantity,
        )
        .values(
            available_stock=Inventory.available_stock - quantity,
            reserved_stock=Inventory.reserved_stock + quantity,
            version=Inventory.version + 1,
        )
    )
    res = db.execute(stmt)
    if res.rowcount != 1:
        db.refresh(inv)
        raise InventoryConflictError(
            f"Insufficient stock available (requested {quantity}, available {inv.available_stock}).",
            details={"product_id": product_id, "variant_id": variant_id, "available": inv.available_stock},
        )

    db.refresh(inv)
    _record_movement(
        db,
        inv,
        movement_type="reservation",
        quantity_delta=-quantity,
        reference_type="order",
        reference_id=order_reference,
        reason=f"Reserved {quantity} units for order {order_reference}",
        actor_id=actor_id,
    )

    if inv.available_stock <= inv.low_stock_threshold:
        product = db.get(Product, product_id)
        if product is not None:
            create_and_dispatch_notification(
                db,
                notification_type="low_stock_alert",
                recipient_email="ops-alerts@nexacommerce.local",
                context={
                    "product_name": product.name,
                    "sku": product.sku,
                    "available_stock": inv.available_stock,
                },
                deliver_immediately=False,
            )

    cache_manager.invalidate_prefix("catalog:")
    return inv


def commit_reserved_stock(
    db: Session,
    *,
    product_id: int,
    variant_id: int | None,
    quantity: int,
    order_reference: str,
    actor_id: int | None = None,
) -> Inventory:
    inv = get_inventory_record(db, product_id, variant_id, lock_for_update=True)
    if inv is None:
        raise NotFoundError("Inventory record not found.")

    consume_reserved = min(inv.reserved_stock, quantity)
    inv.reserved_stock -= consume_reserved
    inv.sold_stock += quantity
    inv.version += 1

    product = db.get(Product, product_id)
    if product is not None:
        product.sold_count += quantity

    _record_movement(
        db,
        inv,
        movement_type="sale",
        quantity_delta=-quantity,
        reference_type="order",
        reference_id=order_reference,
        reason=f"Finalized sale of {quantity} units for paid order {order_reference}",
        actor_id=actor_id,
    )
    cache_manager.invalidate_prefix("catalog:")
    return inv


def release_reserved_stock(
    db: Session,
    *,
    product_id: int,
    variant_id: int | None,
    quantity: int,
    order_reference: str,
    reason: str = "Order reservation released",
    actor_id: int | None = None,
) -> Inventory:
    inv = get_inventory_record(db, product_id, variant_id, lock_for_update=True)
    if inv is None:
        raise NotFoundError("Inventory record not found.")

    release_qty = min(inv.reserved_stock, quantity)
    inv.reserved_stock -= release_qty
    inv.available_stock += release_qty
    inv.version += 1

    _record_movement(
        db,
        inv,
        movement_type="release",
        quantity_delta=release_qty,
        reference_type="order",
        reference_id=order_reference,
        reason=reason,
        actor_id=actor_id,
    )
    cache_manager.invalidate_prefix("catalog:")
    return inv


def restock_sold_items(
    db: Session,
    *,
    product_id: int,
    variant_id: int | None,
    quantity: int,
    reference_id: str,
    reason: str,
    actor_id: int | None = None,
) -> Inventory:
    inv = get_inventory_record(db, product_id, variant_id, lock_for_update=True)
    if inv is None:
        raise NotFoundError("Inventory record not found.")

    inv.available_stock += quantity
    inv.sold_stock = max(0, inv.sold_stock - quantity)
    inv.version += 1

    product = db.get(Product, product_id)
    if product is not None:
        product.sold_count = max(0, product.sold_count - quantity)

    _record_movement(
        db,
        inv,
        movement_type="return_restock",
        quantity_delta=quantity,
        reference_type="return",
        reference_id=reference_id,
        reason=reason,
        actor_id=actor_id,
    )
    cache_manager.invalidate_prefix("catalog:")
    return inv


def format_inventory_record(inv: Inventory) -> InventoryRecordResponse:
    p = inv.product
    v = inv.variant
    return InventoryRecordResponse(
        id=inv.id,
        product_id=inv.product_id,
        product_name=p.name if p else f"Product #{inv.product_id}",
        product_sku=p.sku if p else "",
        variant_id=inv.variant_id,
        variant_name=v.name if v else None,
        variant_sku=v.sku if v else None,
        available_stock=inv.available_stock,
        reserved_stock=inv.reserved_stock,
        sold_stock=inv.sold_stock,
        low_stock_threshold=inv.low_stock_threshold,
        is_low_stock=inv.available_stock <= inv.low_stock_threshold,
        warehouse_location=inv.warehouse_location,
        updated_at=inv.updated_at,
    )


def adjust_inventory_manual(
    db: Session,
    inventory_id: int,
    payload: InventoryAdjustRequest,
    actor: User,
    ip_address: str | None = None,
) -> InventoryRecordResponse:
    inv = db.scalar(
        select(Inventory)
        .options(selectinload(Inventory.product), selectinload(Inventory.variant))
        .where(Inventory.id == inventory_id)
    )
    if inv is None:
        raise NotFoundError("Inventory record not found.")

    before_avail = inv.available_stock
    if payload.adjustment_type == "replenishment":
        if payload.quantity <= 0:
            raise AppException("Replenishment quantity must be positive.")
        inv.available_stock += payload.quantity
        delta = payload.quantity
        mv_type = "replenishment"
    elif payload.adjustment_type == "set_available":
        if payload.quantity < 0:
            raise AppException("Available stock cannot be negative.")
        delta = payload.quantity - before_avail
        inv.available_stock = payload.quantity
        mv_type = "adjustment"
    else:
        if inv.available_stock + payload.quantity < 0:
            raise AppException("Resulting available stock cannot be negative.")
        inv.available_stock += payload.quantity
        delta = payload.quantity
        mv_type = "adjustment"

    if payload.low_stock_threshold is not None:
        inv.low_stock_threshold = payload.low_stock_threshold
    if payload.warehouse_location is not None:
        inv.warehouse_location = payload.warehouse_location.strip()
    inv.version += 1

    _record_movement(
        db,
        inv,
        movement_type=mv_type,
        quantity_delta=delta,
        reference_type="manual_admin",
        reference_id=inv.id,
        reason=payload.reason,
        actor_id=actor.id,
    )
    record_audit_event(
        db,
        action_type="inventory.adjusted",
        resource_type="inventory",
        resource_id=inv.id,
        actor=actor,
        ip_address=ip_address,
        metadata={"before": before_avail, "after": inv.available_stock, "reason": payload.reason},
    )
    db.commit()
    db.refresh(inv)
    cache_manager.invalidate_prefix("catalog:")
    return format_inventory_record(inv)


def list_inventory_movements(db: Session, inventory_id: int, limit: int = 50) -> list[InventoryMovementResponse]:
    rows = db.scalars(
        select(InventoryMovement)
        .where(InventoryMovement.inventory_id == inventory_id)
        .order_by(InventoryMovement.created_at.desc())
        .limit(limit)
    ).all()
    return [InventoryMovementResponse.model_validate(r) for r in rows]
