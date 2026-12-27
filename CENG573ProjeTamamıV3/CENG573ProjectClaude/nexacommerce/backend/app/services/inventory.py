"""Stock rules. Reservations use single conditional UPDATEs, so concurrent buyers cannot oversell."""
from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from app.core.errors import Conflict, NotFound
from app.models import Inventory, InventoryMovement, Product, ProductVariant, User
from app.services import audit, notifications


def sellable():
    """Excludes the unused product-level row of products whose stock is held by their variants."""
    has_variants = select(ProductVariant.id).where(ProductVariant.product_id == Inventory.product_id,
                                                   ProductVariant.is_active).exists()
    return or_(Inventory.variant_id.is_not(None), ~has_variants)


def for_item(db: Session, product_id: int, variant_id: int | None) -> Inventory:
    stmt = select(Inventory).where(Inventory.product_id == product_id)
    stmt = stmt.where(Inventory.variant_id == variant_id if variant_id else Inventory.variant_id.is_(None))
    row = db.scalar(stmt)
    if row is None:
        raise NotFound("No stock record exists for this item.")
    return row


def _move(db: Session, inventory_id: int, kind: str, quantity: int, order_id=None, actor_id=None, note="") -> None:
    db.add(InventoryMovement(inventory_id=inventory_id, kind=kind, quantity=quantity, order_id=order_id,
                             actor_id=actor_id, note=note[:255]))


def _apply(db: Session, inventory_id: int, condition, **values) -> Inventory | None:
    stmt = update(Inventory).where(Inventory.id == inventory_id, condition).values(**values).returning(Inventory.id)
    if db.execute(stmt).first() is None:
        return None
    return db.get(Inventory, inventory_id, populate_existing=True)


def _low_stock_check(db: Session, row: Inventory, before: int) -> None:
    if before > row.low_stock_threshold >= row.available:
        product = db.get(Product, row.product_id)
        notifications.alert_staff(db, "low_stock", sku=product.sku, product=product.name, available=row.available)


def reserve(db: Session, inventory_id: int, quantity: int, order_id: int) -> None:
    row = _apply(db, inventory_id, Inventory.on_hand - Inventory.reserved >= quantity,
                 reserved=Inventory.reserved + quantity)
    if row is None:
        raise Conflict("Not enough stock is available.", code="insufficient_stock",
                       details={"inventory_id": inventory_id})
    _move(db, inventory_id, "reserve", quantity, order_id)
    _low_stock_check(db, row, row.available + quantity)


def release(db: Session, inventory_id: int, quantity: int, order_id: int) -> None:
    if _apply(db, inventory_id, Inventory.reserved >= quantity, reserved=Inventory.reserved - quantity) is None:
        raise Conflict("Reserved stock is inconsistent.")
    _move(db, inventory_id, "release", quantity, order_id)


def commit_sale(db: Session, inventory_id: int, quantity: int, order_id: int) -> None:
    row = _apply(db, inventory_id, Inventory.reserved >= quantity, reserved=Inventory.reserved - quantity,
                 on_hand=Inventory.on_hand - quantity, sold=Inventory.sold + quantity)
    if row is None:
        raise Conflict("Reserved stock is inconsistent.")
    _move(db, inventory_id, "sale", quantity, order_id)


def restore(db: Session, inventory_id: int, quantity: int, order_id: int, actor_id=None, note="") -> None:
    _apply(db, inventory_id, Inventory.id == inventory_id, on_hand=Inventory.on_hand + quantity,
           sold=Inventory.sold - quantity)
    _move(db, inventory_id, "restore", quantity, order_id, actor_id, note)


def adjust(db: Session, actor: User, inventory_id: int, delta: int, note: str, kind: str | None = None) -> Inventory:
    current = db.get(Inventory, inventory_id)
    if current is None:
        raise NotFound("Inventory record was not found.")
    before = current.available
    row = _apply(db, inventory_id, Inventory.on_hand + delta >= Inventory.reserved, on_hand=Inventory.on_hand + delta)
    if row is None:
        raise Conflict("Stock cannot fall below the reserved quantity.", code="insufficient_stock")
    _move(db, inventory_id, kind or ("replenish" if delta > 0 else "adjust"), delta, actor_id=actor.id, note=note)
    audit.record(db, actor, "inventory.adjust", "inventory", inventory_id, delta=delta, note=note)
    _low_stock_check(db, row, before)
    return row
