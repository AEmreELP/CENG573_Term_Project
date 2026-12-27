from datetime import timedelta
from decimal import Decimal
from pathlib import Path
import secrets
from typing import Optional
from sqlalchemy.orm import Session
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.security import utc_now
from app.integrations.email_service import send_templated_notification
from app.integrations.shipping_service import shipping_integration
from app.models.catalog import Inventory, InventoryMovement, Product, ProductVariant
from app.models.commerce import (
    CartItem,
    Coupon,
    CouponUsage,
    Invoice,
    Order,
    OrderItem,
    OrderStatusHistory,
    Shipment,
)
from app.models.customer import Address
from app.models.finance import Payment
from app.models.iam import User
from app.schemas.commerce import (
    InlineAddressPayload,
    InvoiceSummaryOut,
    OrderCreateRequest,
    OrderItemOut,
    OrderOut,
    OrderStatusHistoryOut,
    ShipmentOut,
)
from app.schemas.common import quantize_money
from app.services.audit_service import record_audit_event
from app.services.cart_service import get_or_create_cart, serialize_cart, validate_and_compute_coupon_discount
from app.services.catalog_service import invalidate_catalog_cache
from app.utils.pdf_generator import generate_invoice_pdf_bytes, save_invoice_pdf

ALLOWED_ORDER_TRANSITIONS: dict[str, set[str]] = {
    "pending_payment": {"paid", "canceled"},
    "paid": {"processing", "shipped", "canceled", "partially_refunded", "refunded"},
    "processing": {"shipped", "canceled", "partially_refunded", "refunded"},
    "shipped": {"delivered", "return_requested", "partially_refunded", "refunded"},
    "delivered": {"return_requested", "returned", "partially_refunded", "refunded"},
    "return_requested": {"returned", "delivered", "partially_refunded", "refunded"},
    "returned": {"partially_refunded", "refunded"},
    "partially_refunded": {"refunded", "return_requested", "returned"},
    "refunded": set(),
    "canceled": set(),
}


def _resolve_inventory_row(db: Session, product_id: int, variant_id: Optional[int]) -> Optional[Inventory]:
    if variant_id is not None:
        inv = (
            db.query(Inventory)
            .filter(Inventory.product_id == product_id, Inventory.variant_id == variant_id)
            .first()
        )
        if inv is not None:
            return inv
    return (
        db.query(Inventory)
        .filter(Inventory.product_id == product_id, Inventory.variant_id.is_(None))
        .first()
    )


def _address_to_snapshot(addr: Address) -> dict:
    return {
        "recipient_name": addr.recipient_name,
        "phone_number": addr.phone_number or "",
        "line1": addr.line1,
        "line2": addr.line2 or "",
        "city": addr.city,
        "state": addr.state,
        "postal_code": addr.postal_code,
        "country": addr.country,
    }


def _inline_to_snapshot(addr: InlineAddressPayload) -> dict:
    return {
        "recipient_name": addr.recipient_name.strip(),
        "phone_number": (addr.phone_number or "").strip(),
        "line1": addr.line1.strip(),
        "line2": (addr.line2 or "").strip(),
        "city": addr.city.strip(),
        "state": addr.state.strip(),
        "postal_code": addr.postal_code.strip(),
        "country": addr.country.strip(),
    }


def serialize_order(db: Session, order: Order) -> OrderOut:
    user = db.query(User).filter(User.id == order.user_id).first()
    shipment = db.query(Shipment).filter(Shipment.order_id == order.id).order_by(Shipment.id.desc()).first()
    invoice = db.query(Invoice).filter(Invoice.order_id == order.id).first()

    return OrderOut(
        id=order.id,
        order_reference=order.order_reference,
        user_id=order.user_id,
        customer_email=user.email if user else None,
        coupon_code=order.coupon_code,
        shipping_address_snapshot=order.shipping_address_snapshot,
        billing_address_snapshot=order.billing_address_snapshot,
        shipping_method=order.shipping_method,
        subtotal_amount=quantize_money(order.subtotal_amount),
        discount_amount=quantize_money(order.discount_amount),
        tax_amount=quantize_money(order.tax_amount),
        shipping_amount=quantize_money(order.shipping_amount),
        total_amount=quantize_money(order.total_amount),
        currency=order.currency,
        payment_reference=order.payment_reference,
        status=order.status,
        notes=order.notes,
        items=[OrderItemOut.model_validate(it) for it in order.items],
        status_history=[
            OrderStatusHistoryOut.model_validate(h)
            for h in sorted(order.status_history, key=lambda x: x.id)
        ],
        shipment=ShipmentOut.model_validate(shipment) if shipment else None,
        invoice=InvoiceSummaryOut.model_validate(invoice) if invoice else None,
        created_at=order.created_at,
        updated_at=order.updated_at,
    )


def create_order_from_cart(
    db: Session,
    *,
    user: User,
    payload: OrderCreateRequest,
    request_id: str,
    ip_address: str,
) -> OrderOut:
    settings = get_settings()

    if payload.idempotency_key:
        existing_order = (
            db.query(Order)
            .filter(Order.idempotency_key == payload.idempotency_key.strip(), Order.user_id == user.id)
            .first()
        )
        if existing_order is not None:
            return serialize_order(db, existing_order)

    # Resolve shipping address
    if payload.shipping_address_id is not None:
        s_addr = (
            db.query(Address)
            .filter(Address.id == payload.shipping_address_id, Address.user_id == user.id)
            .first()
        )
        if s_addr is None:
            raise AppError(404, "shipping_address_not_found", "Selected shipping address was not found.")
        shipping_snapshot = _address_to_snapshot(s_addr)
    elif payload.shipping_address is not None:
        shipping_snapshot = _inline_to_snapshot(payload.shipping_address)
    else:
        raise AppError(400, "missing_shipping_address", "A shipping address is required to place an order.")

    # Resolve billing address
    if payload.use_shipping_for_billing:
        billing_snapshot = dict(shipping_snapshot)
    elif payload.billing_address_id is not None:
        b_addr = (
            db.query(Address)
            .filter(Address.id == payload.billing_address_id, Address.user_id == user.id)
            .first()
        )
        if b_addr is None:
            raise AppError(404, "billing_address_not_found", "Selected billing address was not found.")
        billing_snapshot = _address_to_snapshot(b_addr)
    elif payload.billing_address is not None:
        billing_snapshot = _inline_to_snapshot(payload.billing_address)
    else:
        billing_snapshot = dict(shipping_snapshot)

    cart = get_or_create_cart(db, user=user, guest_token=None)
    if not cart.items:
        raise AppError(400, "empty_cart", "Your shopping cart is empty.")

    cart.shipping_method = payload.shipping_method
    if payload.coupon_code:
        code_clean = payload.coupon_code.strip().upper()
        cp = db.query(Coupon).filter(Coupon.code == code_clean).first()
        if cp is None:
            raise AppError(404, "coupon_not_found", f"Coupon '{code_clean}' does not exist.")
        cart.coupon_id = cp.id
    db.flush()

    cart_summary = serialize_cart(db, cart)
    if not cart_summary.items:
        raise AppError(400, "unavailable_cart_items", "Items in your cart are no longer available.")

    # Strict coupon re-validation if coupon attached
    active_coupon: Optional[Coupon] = None
    if cart.coupon_id is not None:
        active_coupon = db.query(Coupon).filter(Coupon.id == cart.coupon_id).first()
        if active_coupon is not None:
            line_pairs = []
            for item_out in cart_summary.items:
                p_obj = db.query(Product).filter(Product.id == item_out.product_id).first()
                if p_obj:
                    line_pairs.append((p_obj, item_out))
            validate_and_compute_coupon_discount(
                db,
                coupon=active_coupon,
                line_records=line_pairs,
                subtotal=cart_summary.subtotal_amount,
                user_id=user.id,
                raise_on_invalid=True,
            )

    # Atomic stock check & reservation
    reserved_entries: list[tuple[Inventory, Product, Optional[ProductVariant], int]] = []
    for item_out in cart_summary.items:
        prod = (
            db.query(Product)
            .filter(Product.id == item_out.product_id, Product.deleted_at.is_(None))
            .first()
        )
        if prod is None or prod.status != "active":
            raise AppError(409, "product_unavailable", f"Product '{item_out.product_name}' is unavailable.")
        variant = (
            db.query(ProductVariant).filter(ProductVariant.id == item_out.variant_id).first()
            if item_out.variant_id is not None
            else None
        )
        inv = _resolve_inventory_row(db, prod.id, item_out.variant_id)
        if inv is None or inv.available_stock < item_out.quantity:
            avail_now = inv.available_stock if inv else 0
            raise AppError(
                409,
                "insufficient_stock",
                f"Insufficient stock for '{prod.name}'. Requested {item_out.quantity}, available {avail_now}.",
            )
        reserved_entries.append((inv, prod, variant, item_out.quantity))

    now = utc_now()
    order_ref = f"NX-{now.strftime('%Y%m%d')}-{secrets.token_hex(3).upper()}"
    order = Order(
        order_reference=order_ref,
        user_id=user.id,
        coupon_id=active_coupon.id if (active_coupon and cart_summary.discount_amount > 0) else None,
        coupon_code=cart_summary.coupon_code,
        shipping_address_snapshot=shipping_snapshot,
        billing_address_snapshot=billing_snapshot,
        shipping_method=cart.shipping_method,
        subtotal_amount=cart_summary.subtotal_amount,
        discount_amount=cart_summary.discount_amount,
        tax_amount=cart_summary.tax_amount,
        shipping_amount=cart_summary.shipping_amount,
        total_amount=cart_summary.total_amount,
        currency=cart_summary.currency,
        status="pending_payment",
        idempotency_key=payload.idempotency_key.strip() if payload.idempotency_key else None,
        notes=payload.notes.strip(),
        stock_reserved=True,
        stock_finalized=False,
        expires_at=now + timedelta(hours=2),
    )
    db.add(order)
    db.flush()

    invoice_items_payload: list[dict] = []
    for (inv, prod, variant, qty), item_out in zip(reserved_entries, cart_summary.items):
        inv.available_stock -= qty
        inv.reserved_stock += qty
        prod.popularity_score += qty

        db.add(
            InventoryMovement(
                inventory_id=inv.id,
                product_id=prod.id,
                variant_id=variant.id if variant else None,
                movement_type="reserved",
                quantity_change=-qty,
                reason=f"Reserved for order {order_ref}",
                reference_type="order",
                reference_id=order_ref,
                actor_id=user.id,
            )
        )

        if inv.available_stock <= inv.low_stock_threshold:
            send_templated_notification(
                db,
                user_id=None,
                recipient_email=settings.EMAIL_FROM,
                notification_type="low_stock_alert",
                context={
                    "sku": variant.sku if variant else prod.sku,
                    "product_name": prod.name,
                    "available_stock": inv.available_stock,
                },
            )

        db.add(
            OrderItem(
                order_id=order.id,
                product_id=prod.id,
                variant_id=variant.id if variant else None,
                sku_snapshot=item_out.sku,
                product_name_snapshot=item_out.product_name,
                variant_name_snapshot=item_out.variant_name,
                unit_price=item_out.unit_price,
                tax_rate=item_out.tax_rate,
                quantity=qty,
                line_subtotal=item_out.line_subtotal,
            )
        )
        invoice_items_payload.append(
            {
                "name": item_out.product_name,
                "sku": item_out.sku,
                "quantity": qty,
                "unit_price": str(item_out.unit_price),
                "subtotal": str(item_out.line_subtotal),
            }
        )

    db.add(
        OrderStatusHistory(
            order_id=order.id,
            from_status=None,
            to_status="pending_payment",
            actor_id=user.id,
            note="Order created and inventory reserved awaiting payment.",
        )
    )

    if active_coupon is not None and cart_summary.discount_amount > Decimal("0.00"):
        active_coupon.used_count += 1
        db.add(
            CouponUsage(
                coupon_id=active_coupon.id,
                user_id=user.id,
                order_id=order.id,
                discount_applied=cart_summary.discount_amount,
            )
        )

    inv_num = f"INV-{now.strftime('%Y%m%d')}-{order.id:05d}"
    pdf_bytes = generate_invoice_pdf_bytes(
        invoice_number=inv_num,
        order_reference=order.order_reference,
        issued_at_str=now.strftime("%Y-%m-%d %H:%M UTC"),
        customer_name=f"{user.first_name} {user.last_name}",
        customer_email=user.email,
        shipping_address=shipping_snapshot,
        items=invoice_items_payload,
        subtotal=str(order.subtotal_amount),
        discount=str(order.discount_amount),
        tax=str(order.tax_amount),
        shipping=str(order.shipping_amount),
        total=str(order.total_amount),
        currency=order.currency,
    )
    pdf_file_path = save_invoice_pdf(Path(settings.UPLOAD_DIRECTORY), inv_num, pdf_bytes)
    db.add(
        Invoice(
            order_id=order.id,
            invoice_number=inv_num,
            issued_at=now,
            subtotal_amount=order.subtotal_amount,
            discount_amount=order.discount_amount,
            tax_amount=order.tax_amount,
            shipping_amount=order.shipping_amount,
            total_amount=order.total_amount,
            currency=order.currency,
            pdf_path=str(pdf_file_path),
        )
    )

    # Clear cart items and reset coupon
    db.query(CartItem).filter(CartItem.cart_id == cart.id).delete(synchronize_session=False)
    cart.coupon_id = None

    send_templated_notification(
        db,
        user_id=user.id,
        recipient_email=user.email,
        notification_type="order_confirmation",
        context={
            "first_name": user.first_name,
            "order_reference": order.order_reference,
            "total_amount": str(order.total_amount),
            "currency": order.currency,
        },
    )

    record_audit_event(
        db,
        action_type="order.created",
        resource_type="order",
        resource_id=order.id,
        actor=user,
        request_id=request_id,
        ip_address=ip_address,
        metadata={"order_reference": order.order_reference, "total_amount": str(order.total_amount)},
    )
    db.commit()
    db.refresh(order)
    invalidate_catalog_cache()
    return serialize_order(db, order)


def cancel_order(
    db: Session,
    *,
    order: Order,
    actor: User,
    reason: str,
    request_id: str,
    ip_address: str,
) -> OrderOut:
    is_staff = bool({"admin", "super_admin"}.intersection(actor.role_names))
    if not is_staff and order.user_id != actor.id:
        raise AppError(403, "forbidden_order_access", "You do not have permission to cancel this order.")

    if order.status not in {"pending_payment", "paid", "processing"}:
        raise AppError(
            409,
            "order_not_cancelable",
            f"Order in status '{order.status}' cannot be canceled directly. Please submit a return request.",
        )

    prev_status = order.status
    for item in order.items:
        inv = _resolve_inventory_row(db, item.product_id, item.variant_id)
        if inv is not None:
            if order.stock_finalized:
                inv.sold_stock = max(0, inv.sold_stock - item.quantity)
                inv.available_stock += item.quantity
            elif order.stock_reserved:
                rel = min(inv.reserved_stock, item.quantity)
                inv.reserved_stock -= rel
                inv.available_stock += item.quantity
            db.add(
                InventoryMovement(
                    inventory_id=inv.id,
                    product_id=item.product_id,
                    variant_id=item.variant_id,
                    movement_type="cancellation_restock",
                    quantity_change=item.quantity,
                    reason=f"Order {order.order_reference} canceled: {reason}",
                    reference_type="order",
                    reference_id=order.order_reference,
                    actor_id=actor.id,
                )
            )

    order.stock_reserved = False
    order.stock_finalized = False
    order.status = "canceled"

    # Cancel any pending payment records
    for pay in db.query(Payment).filter(Payment.order_id == order.id, Payment.status == "pending").all():
        pay.status = "canceled"

    db.add(
        OrderStatusHistory(
            order_id=order.id,
            from_status=prev_status,
            to_status="canceled",
            actor_id=actor.id,
            note=reason[:250] or "Order canceled",
        )
    )

    customer = db.query(User).filter(User.id == order.user_id).first()
    if customer:
        send_templated_notification(
            db,
            user_id=customer.id,
            recipient_email=customer.email,
            notification_type="order_cancellation",
            context={"first_name": customer.first_name, "order_reference": order.order_reference},
        )

    record_audit_event(
        db,
        action_type="order.canceled",
        resource_type="order",
        resource_id=order.id,
        actor=actor,
        request_id=request_id,
        ip_address=ip_address,
        metadata={"order_reference": order.order_reference, "from_status": prev_status, "reason": reason},
    )
    db.commit()
    db.refresh(order)
    invalidate_catalog_cache()
    return serialize_order(db, order)


def transition_order_status(
    db: Session,
    *,
    order: Order,
    new_status: str,
    actor: User,
    note: str,
    request_id: str,
    ip_address: str,
) -> OrderOut:
    if order.status == new_status:
        return serialize_order(db, order)

    allowed = ALLOWED_ORDER_TRANSITIONS.get(order.status, set())
    if new_status not in allowed:
        raise AppError(
            409,
            "invalid_order_transition",
            f"Invalid order status transition from '{order.status}' to '{new_status}'.",
        )

    if new_status == "canceled":
        return cancel_order(
            db,
            order=order,
            actor=actor,
            reason=note or "Administrative order cancellation",
            request_id=request_id,
            ip_address=ip_address,
        )

    prev = order.status
    order.status = new_status
    now = utc_now()

    shipment = db.query(Shipment).filter(Shipment.order_id == order.id).order_by(Shipment.id.desc()).first()
    if new_status in {"processing", "shipped", "delivered"} and shipment is None:
        ship_payload = shipping_integration.create_shipment_payload(
            order.order_reference, order.shipping_method
        )
        shipment = Shipment(
            order_id=order.id,
            carrier=ship_payload["carrier"],
            service_level=ship_payload["service_level"],
            tracking_number=ship_payload["tracking_number"],
            status="preparing",
            estimated_delivery=ship_payload["estimated_delivery"],
            tracking_events=ship_payload["tracking_events"],
        )
        db.add(shipment)
        db.flush()

    if shipment is not None:
        events = list(shipment.tracking_events or [])
        if new_status == "shipped":
            shipment.status = "in_transit"
            shipment.shipped_at = now
            events.append(
                shipping_integration.build_tracking_event("in_transit", "Package departed fulfillment facility.")
            )
        elif new_status == "delivered":
            shipment.status = "delivered"
            shipment.delivered_at = now
            events.append(
                shipping_integration.build_tracking_event("delivered", "Package delivered to recipient.")
            )
        shipment.tracking_events = events

    db.add(
        OrderStatusHistory(
            order_id=order.id,
            from_status=prev,
            to_status=new_status,
            actor_id=actor.id,
            note=note[:250] or f"Status updated to {new_status}",
        )
    )

    customer = db.query(User).filter(User.id == order.user_id).first()
    if customer and new_status in {"processing", "shipped", "delivered"}:
        send_templated_notification(
            db,
            user_id=customer.id,
            recipient_email=customer.email,
            notification_type="shipping_update",
            context={
                "first_name": customer.first_name,
                "order_reference": order.order_reference,
                "status": new_status,
                "tracking_number": shipment.tracking_number if shipment else "Pending",
            },
        )

    record_audit_event(
        db,
        action_type="order.status_updated",
        resource_type="order",
        resource_id=order.id,
        actor=actor,
        request_id=request_id,
        ip_address=ip_address,
        metadata={"order_reference": order.order_reference, "from": prev, "to": new_status},
    )
    db.commit()
    db.refresh(order)
    return serialize_order(db, order)


def get_or_generate_order_invoice_bytes(db: Session, order: Order) -> tuple[str, bytes]:
    settings = get_settings()
    invoice = db.query(Invoice).filter(Invoice.order_id == order.id).first()
    user = db.query(User).filter(User.id == order.user_id).first()

    if invoice is not None and invoice.pdf_path:
        p = Path(invoice.pdf_path)
        if p.is_file():
            return invoice.invoice_number, p.read_bytes()

    now = utc_now()
    inv_num = invoice.invoice_number if invoice else f"INV-{now.strftime('%Y%m%d')}-{order.id:05d}"
    items_payload = [
        {
            "name": it.product_name_snapshot,
            "sku": it.sku_snapshot,
            "quantity": it.quantity,
            "unit_price": str(quantize_money(it.unit_price)),
            "subtotal": str(quantize_money(it.line_subtotal)),
        }
        for it in order.items
    ]
    pdf_bytes = generate_invoice_pdf_bytes(
        invoice_number=inv_num,
        order_reference=order.order_reference,
        issued_at_str=now.strftime("%Y-%m-%d %H:%M UTC"),
        customer_name=f"{user.first_name} {user.last_name}" if user else "Customer",
        customer_email=user.email if user else "customer@nexacommerce.local",
        shipping_address=order.shipping_address_snapshot,
        items=items_payload,
        subtotal=str(quantize_money(order.subtotal_amount)),
        discount=str(quantize_money(order.discount_amount)),
        tax=str(quantize_money(order.tax_amount)),
        shipping=str(quantize_money(order.shipping_amount)),
        total=str(quantize_money(order.total_amount)),
        currency=order.currency,
    )
    saved_path = save_invoice_pdf(Path(settings.UPLOAD_DIRECTORY), inv_num, pdf_bytes)
    if invoice is None:
        invoice = Invoice(
            order_id=order.id,
            invoice_number=inv_num,
            issued_at=now,
            subtotal_amount=order.subtotal_amount,
            discount_amount=order.discount_amount,
            tax_amount=order.tax_amount,
            shipping_amount=order.shipping_amount,
            total_amount=order.total_amount,
            currency=order.currency,
            pdf_path=str(saved_path),
        )
        db.add(invoice)
    else:
        invoice.pdf_path = str(saved_path)
    db.commit()
    return inv_num, pdf_bytes
