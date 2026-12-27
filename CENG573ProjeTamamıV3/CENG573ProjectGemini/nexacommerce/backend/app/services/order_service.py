from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import RequestContext, assert_owner_or_staff
from app.core.config import settings
from app.core.exceptions import (
    AppException,
    InvalidStateTransitionError,
    NotFoundError,
)
from app.core.redis_client import cache_manager
from app.integrations.shipping_service import shipping_integration
from app.models.admin import UploadedFile
from app.models.catalog import Product
from app.models.customer import Address
from app.models.finance import Payment
from app.models.iam import User
from app.models.orders import (
    Invoice,
    Order,
    OrderItem,
    OrderStatusHistory,
    Shipment,
)
from app.models.shopping import Cart, CartItem, Coupon, CouponUsage
from app.schemas.common import PaginatedResponse, PaginationMeta
from app.schemas.orders import (
    InlineAddressInput,
    InvoiceSummaryResponse,
    OrderCreateRequest,
    OrderItemResponse,
    OrderResponse,
    OrderStatusHistoryResponse,
    ShipmentResponse,
)
from app.services.audit_service import record_audit_event
from app.services.cart_service import _compute_unit_price, _get_commerce_rates, calculate_shipping_cost
from app.services.discount_service import validate_and_calculate_coupon_discount
from app.services.inventory_service import release_reserved_stock, reserve_stock, restock_sold_items
from app.services.notification_service import create_and_dispatch_notification
from app.utils.invoice_pdf import generate_invoice_pdf

ALLOWED_ORDER_TRANSITIONS: dict[str, set[str]] = {
    "pending_payment": {"paid", "canceled"},
    "paid": {"processing", "shipped", "canceled", "return_requested", "partially_refunded", "refunded"},
    "processing": {"shipped", "canceled", "return_requested", "partially_refunded", "refunded"},
    "shipped": {"delivered", "return_requested", "partially_refunded", "refunded"},
    "delivered": {"return_requested", "returned", "partially_refunded", "refunded"},
    "return_requested": {"returned", "partially_refunded", "refunded", "delivered"},
    "returned": {"partially_refunded", "refunded"},
    "partially_refunded": {"return_requested", "returned", "refunded"},
    "refunded": set(),
    "canceled": set(),
}


def validate_order_transition(current_status: str, target_status: str) -> None:
    if current_status == target_status:
        return
    allowed = ALLOWED_ORDER_TRANSITIONS.get(current_status, set())
    if target_status not in allowed:
        raise InvalidStateTransitionError(
            f"Cannot transition order from '{current_status}' to '{target_status}'."
        )


def _order_load_options() -> tuple[Any, ...]:
    return (
        selectinload(Order.user),
        selectinload(Order.items),
        selectinload(Order.status_history),
        selectinload(Order.shipments),
        selectinload(Order.invoice),
    )


def format_order_response(order: Order) -> OrderResponse:
    u = order.user
    return OrderResponse(
        id=order.id,
        order_reference=order.order_reference,
        user_id=order.user_id,
        customer_email=u.email if u else None,
        customer_name=u.full_name if u else None,
        status=order.status,
        currency=order.currency,
        subtotal=Decimal(order.subtotal),
        discount_amount=Decimal(order.discount_amount),
        tax_amount=Decimal(order.tax_amount),
        shipping_amount=Decimal(order.shipping_amount),
        total_amount=Decimal(order.total_amount),
        coupon_code_snapshot=order.coupon_code_snapshot,
        shipping_method=order.shipping_method,
        shipping_address_snapshot=order.shipping_address_snapshot,
        billing_address_snapshot=order.billing_address_snapshot,
        payment_reference=order.payment_reference,
        notes=order.notes,
        cancellation_reason=order.cancellation_reason,
        placed_at=order.placed_at,
        paid_at=order.paid_at,
        canceled_at=order.canceled_at,
        created_at=order.created_at,
        updated_at=order.updated_at,
        items=[OrderItemResponse.model_validate(i) for i in order.items],
        status_history=[OrderStatusHistoryResponse.model_validate(h) for h in order.status_history],
        shipments=[ShipmentResponse.model_validate(s) for s in order.shipments],
        invoice=InvoiceSummaryResponse.model_validate(order.invoice) if order.invoice else None,
    )


def _resolve_address_snapshot(
    db: Session,
    user: User,
    address_id: int | None,
    inline_addr: InlineAddressInput | None,
) -> dict[str, Any]:
    if address_id is not None:
        addr = db.scalar(
            select(Address).where(Address.id == address_id, Address.user_id == user.id, Address.deleted_at.is_(None))
        )
        if addr is None:
            raise NotFoundError("Selected address was not found in your account.")
        return {
            "recipient_name": addr.recipient_name,
            "phone": addr.phone,
            "line1": addr.line1,
            "line2": addr.line2,
            "city": addr.city,
            "state": addr.state,
            "postal_code": addr.postal_code,
            "country_code": addr.country_code,
        }
    if inline_addr is not None:
        return inline_addr.model_dump()
    raise AppException("Address information is required for checkout.")


def create_order_from_cart(
    db: Session,
    user: User,
    payload: OrderCreateRequest,
    ctx: RequestContext,
) -> OrderResponse:
    if payload.idempotency_key:
        existing_order = db.scalar(
            select(Order).options(*_order_load_options()).where(Order.idempotency_key == payload.idempotency_key)
        )
        if existing_order is not None and existing_order.user_id == user.id:
            return format_order_response(existing_order)

    cart = db.scalar(
        select(Cart)
        .options(
            selectinload(Cart.items).selectinload(CartItem.product).selectinload(Product.category_links),
            selectinload(Cart.items).selectinload(CartItem.variant),
            selectinload(Cart.coupon),
        )
        .where(Cart.user_id == user.id, Cart.status == "active")
    )
    if cart is None or not cart.items:
        raise AppException("Your shopping cart is empty.", status_code=400, code="EMPTY_CART")

    shipping_snapshot = _resolve_address_snapshot(db, user, payload.shipping_address_id, payload.shipping_address)
    if payload.use_shipping_for_billing:
        billing_snapshot = dict(shipping_snapshot)
    else:
        billing_snapshot = _resolve_address_snapshot(db, user, payload.billing_address_id, payload.billing_address)

    default_tax_rate, _, _, _ = _get_commerce_rates(db)
    subtotal = Decimal("0.00")
    prepared_lines: list[dict[str, Any]] = []

    for ci in cart.items:
        product = ci.product
        if product is None or product.deleted_at is not None or product.status != "active":
            raise AppException(
                f"Product '{product.name if product else ci.product_id}' is no longer available.",
                status_code=409,
                code="PRODUCT_UNAVAILABLE",
            )
        variant = ci.variant
        if ci.variant_id is not None and (variant is None or not variant.is_active):
            raise AppException("A selected product variant is no longer available.", status_code=409)

        unit_price = _compute_unit_price(product, variant)
        line_sub = (unit_price * ci.quantity).quantize(Decimal("0.01"))
        p_tax_rate = Decimal(product.tax_rate) if product.tax_rate is not None else default_tax_rate
        cat_ids = {link.category_id for link in product.category_links}
        if product.primary_category_id:
            cat_ids.add(product.primary_category_id)

        prepared_lines.append(
            {
                "product": product,
                "variant": variant,
                "product_id": product.id,
                "variant_id": ci.variant_id,
                "sku": variant.sku if variant else product.sku,
                "product_name": product.name,
                "variant_name": variant.name if variant else None,
                "quantity": ci.quantity,
                "unit_price": unit_price,
                "line_subtotal": line_sub,
                "tax_rate": p_tax_rate,
                "category_ids": cat_ids,
            }
        )
        subtotal += line_sub

    coupon: Coupon | None = cart.coupon
    if payload.coupon_code:
        code_norm = payload.coupon_code.strip().upper()
        coupon = db.scalar(select(Coupon).where(Coupon.code == code_norm))
        if coupon is None:
            raise NotFoundError(f"Coupon '{code_norm}' not found.")

    discount_amount = Decimal("0.00")
    if coupon is not None:
        discount_amount = validate_and_calculate_coupon_discount(
            db,
            coupon=coupon,
            subtotal=subtotal,
            line_items=prepared_lines,
            user_id=user.id,
        )

    discount_ratio = (subtotal - discount_amount) / subtotal if subtotal > Decimal("0.00") else Decimal("1")
    total_tax = Decimal("0.00")
    for pl in prepared_lines:
        line_disc = (pl["line_subtotal"] - (pl["line_subtotal"] * discount_ratio)).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        taxable = max(Decimal("0.00"), pl["line_subtotal"] - line_disc)
        line_tax = (taxable * pl["tax_rate"]).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        pl["line_discount"] = line_disc
        pl["line_tax"] = line_tax
        pl["line_total"] = (taxable + line_tax).quantize(Decimal("0.01"))
        total_tax += line_tax

    discounted_sub = max(Decimal("0.00"), subtotal - discount_amount)
    shipping_amount = calculate_shipping_cost(db, discounted_sub, payload.shipping_method, True)
    total_amount = (discounted_sub + total_tax + shipping_amount).quantize(Decimal("0.01"))

    now = datetime.now(timezone.utc)
    order_ref = f"NXC-{now.strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"

    order = Order(
        order_reference=order_ref,
        user_id=user.id,
        status="pending_payment",
        currency=cart.currency,
        subtotal=subtotal,
        discount_amount=discount_amount,
        tax_amount=total_tax,
        shipping_amount=shipping_amount,
        total_amount=total_amount,
        coupon_id=coupon.id if coupon else None,
        coupon_code_snapshot=coupon.code if coupon else None,
        shipping_method=payload.shipping_method,
        shipping_address_snapshot=shipping_snapshot,
        billing_address_snapshot=billing_snapshot,
        idempotency_key=payload.idempotency_key,
        notes=payload.notes,
        reservation_expires_at=now + timedelta(minutes=settings.RESERVATION_TTL_MINUTES),
        placed_at=now,
    )
    db.add(order)
    db.flush()

    for pl in prepared_lines:
        reserve_stock(
            db,
            product_id=pl["product_id"],
            variant_id=pl["variant_id"],
            quantity=pl["quantity"],
            order_reference=order.order_reference,
            actor_id=user.id,
        )
        db.add(
            OrderItem(
                order_id=order.id,
                product_id=pl["product_id"],
                variant_id=pl["variant_id"],
                sku_snapshot=pl["sku"],
                product_name_snapshot=pl["product_name"],
                variant_name_snapshot=pl["variant_name"],
                quantity=pl["quantity"],
                unit_price=pl["unit_price"],
                tax_rate=pl["tax_rate"],
                tax_amount=pl["line_tax"],
                discount_amount=pl["line_discount"],
                line_total=pl["line_total"],
            )
        )

    db.add(
        OrderStatusHistory(
            order_id=order.id,
            from_status=None,
            to_status="pending_payment",
            note="Order created and inventory reserved.",
            actor_id=user.id,
        )
    )
    db.add(
        Shipment(
            order_id=order.id,
            carrier=shipping_integration.CARRIER_NAME,
            service_level=payload.shipping_method,
            status="preparing",
            shipping_cost=shipping_amount,
            tracking_events=[],
        )
    )

    if coupon is not None:
        coupon.usage_count += 1
        db.add(
            CouponUsage(
                coupon_id=coupon.id,
                user_id=user.id,
                order_id=order.id,
                discount_amount=discount_amount,
            )
        )

    for ci in list(cart.items):
        db.delete(ci)
    cart.coupon_id = None

    cache_manager.set_json(
        f"checkout:order:{order.id}",
        {"order_reference": order.order_reference, "status": order.status, "total": str(order.total_amount)},
        ttl_seconds=settings.RESERVATION_TTL_MINUTES * 60,
    )

    create_and_dispatch_notification(
        db,
        notification_type="order_confirmation",
        user=user,
        context={
            "order_reference": order.order_reference,
            "total_amount": f"{order.total_amount:.2f}",
            "currency": order.currency,
        },
    )

    record_audit_event(
        db,
        action_type="order.created",
        resource_type="order",
        resource_id=order.id,
        actor=user,
        ip_address=ctx.ip_address,
        metadata={"order_reference": order.order_reference, "total_amount": str(order.total_amount)},
    )
    db.commit()

    reloaded = db.scalar(select(Order).options(*_order_load_options()).where(Order.id == order.id))
    if reloaded is None:
        raise NotFoundError("Order not found.")
    return format_order_response(reloaded)


def ensure_order_invoice(db: Session, order: Order) -> Invoice:
    existing = db.scalar(select(Invoice).where(Invoice.order_id == order.id))
    if existing is not None and existing.pdf_path and Path(existing.pdf_path).exists():
        return existing

    user = db.get(User, order.user_id)
    email = user.email if user else "customer@nexacommerce.local"
    now = datetime.now(timezone.utc)

    if existing is None:
        inv_number = f"INV-{now.strftime('%Y%m%d')}-{order.id:05d}"
        existing = Invoice(
            invoice_number=inv_number,
            order_id=order.id,
            user_id=order.user_id,
            status="issued",
            subtotal=order.subtotal,
            discount_amount=order.discount_amount,
            tax_amount=order.tax_amount,
            shipping_amount=order.shipping_amount,
            total_amount=order.total_amount,
            currency=order.currency,
            issued_at=now,
        )
        db.add(existing)
        db.flush()

    _ = order.items
    pdf_path, sha256_digest, size_bytes = generate_invoice_pdf(order, existing, email)
    uf = UploadedFile(
        owner_id=order.user_id,
        original_filename=pdf_path.name,
        stored_filename=f"inv_{uuid.uuid4().hex[:10]}_{pdf_path.name}",
        storage_path=str(pdf_path),
        public_url=None,
        content_type="application/pdf",
        file_size=size_bytes,
        checksum_sha256=sha256_digest,
        visibility="private",
        purpose="invoice_pdf",
    )
    db.add(uf)
    db.flush()
    existing.file_id = uf.id
    existing.pdf_path = str(pdf_path)
    db.flush()
    return existing


def list_orders_for_user(db: Session, user_id: int, page: int = 1, page_size: int = 15) -> PaginatedResponse[OrderResponse]:
    base_stmt = select(Order).where(Order.user_id == user_id)
    total = int(db.scalar(select(func.count()).select_from(base_stmt.subquery())) or 0)
    rows = db.scalars(
        base_stmt.options(*_order_load_options())
        .order_by(Order.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return PaginatedResponse(
        items=[format_order_response(o) for o in rows],
        meta=PaginationMeta.create(page=page, page_size=page_size, total_items=total),
    )


def get_order_detail(db: Session, order_id: int, requester: User) -> OrderResponse:
    order = db.scalar(select(Order).options(*_order_load_options()).where(Order.id == order_id))
    if order is None:
        raise NotFoundError("Order not found.")
    assert_owner_or_staff(requester, order.user_id)
    return format_order_response(order)


def cancel_order(
    db: Session,
    order_id: int,
    requester: User,
    reason: str,
    ip_address: str | None = None,
) -> OrderResponse:
    order = db.scalar(select(Order).options(*_order_load_options()).where(Order.id == order_id))
    if order is None:
        raise NotFoundError("Order not found.")
    assert_owner_or_staff(requester, order.user_id)

    if order.status in ("shipped", "delivered", "returned", "refunded", "canceled"):
        raise InvalidStateTransitionError(f"Order in '{order.status}' status cannot be canceled directly.")

    validate_order_transition(order.status, "canceled")
    prev_status = order.status
    now = datetime.now(timezone.utc)

    if prev_status == "pending_payment":
        for item in order.items:
            release_reserved_stock(
                db,
                product_id=item.product_id,
                variant_id=item.variant_id,
                quantity=item.quantity,
                order_reference=order.order_reference,
                reason=f"Order canceled: {reason}",
                actor_id=requester.id,
            )
        pending_payments = db.scalars(
            select(Payment).where(Payment.order_id == order.id, Payment.status.in_(("pending", "processing")))
        ).all()
        for pm in pending_payments:
            pm.status = "canceled"
    elif prev_status in ("paid", "processing"):
        for item in order.items:
            restock_sold_items(
                db,
                product_id=item.product_id,
                variant_id=item.variant_id,
                quantity=item.quantity,
                reference_id=order.order_reference,
                reason=f"Paid order canceled before shipment: {reason}",
                actor_id=requester.id,
            )

    order.status = "canceled"
    order.cancellation_reason = reason
    order.canceled_at = now
    db.add(
        OrderStatusHistory(
            order_id=order.id,
            from_status=prev_status,
            to_status="canceled",
            note=reason,
            actor_id=requester.id,
        )
    )

    customer = db.get(User, order.user_id)
    if customer:
        create_and_dispatch_notification(
            db,
            notification_type="order_cancellation",
            user=customer,
            context={"order_reference": order.order_reference, "reason": reason},
        )

    record_audit_event(
        db,
        action_type="order.canceled",
        resource_type="order",
        resource_id=order.id,
        actor=requester,
        ip_address=ip_address,
        metadata={"order_reference": order.order_reference, "from_status": prev_status, "reason": reason},
    )
    db.commit()
    db.refresh(order)
    reloaded = db.scalar(select(Order).options(*_order_load_options()).where(Order.id == order.id))
    if reloaded is None:
        raise NotFoundError("Order not found.")
    return format_order_response(reloaded)


def admin_update_order_status(
    db: Session,
    order_id: int,
    target_status: str,
    note: str | None,
    actor: User,
    ip_address: str | None = None,
) -> OrderResponse:
    order = db.scalar(select(Order).options(*_order_load_options()).where(Order.id == order_id))
    if order is None:
        raise NotFoundError("Order not found.")

    if target_status == "canceled":
        return cancel_order(db, order_id, actor, note or "Canceled by administrator", ip_address)

    validate_order_transition(order.status, target_status)
    prev_status = order.status
    now = datetime.now(timezone.utc)
    order.status = target_status

    shipment = order.shipments[0] if order.shipments else None
    if target_status == "shipped":
        label = shipping_integration.create_shipment_label(order.order_reference, order.shipping_method)
        if shipment is None:
            shipment = Shipment(order_id=order.id)
            db.add(shipment)
        shipment.carrier = label["carrier"]
        shipment.service_level = label["service_level"]
        shipment.tracking_number = label["tracking_number"]
        shipment.tracking_url = label["tracking_url"]
        shipment.status = "in_transit"
        shipment.shipped_at = label["shipped_at"]
        shipment.estimated_delivery_at = label["estimated_delivery_at"]
        shipment.tracking_events = label["events"]

        customer = db.get(User, order.user_id)
        if customer:
            create_and_dispatch_notification(
                db,
                notification_type="shipping_update",
                user=customer,
                context={
                    "order_reference": order.order_reference,
                    "status": "shipped",
                    "tracking_number": shipment.tracking_number,
                },
            )
    elif target_status == "delivered" and shipment is not None:
        shipment.status = "delivered"
        shipment.delivered_at = now
        events = list(shipment.tracking_events or [])
        events.append(
            {
                "timestamp": now.isoformat(),
                "status": "delivered",
                "location": "Customer Destination",
                "description": "Package delivered to recipient",
            }
        )
        shipment.tracking_events = events

    db.add(
        OrderStatusHistory(
            order_id=order.id,
            from_status=prev_status,
            to_status=target_status,
            note=note or f"Status updated to {target_status}",
            actor_id=actor.id,
        )
    )

    record_audit_event(
        db,
        action_type="order.status_updated",
        resource_type="order",
        resource_id=order.id,
        actor=actor,
        ip_address=ip_address,
        metadata={"order_reference": order.order_reference, "from": prev_status, "to": target_status},
    )
    db.commit()
    reloaded = db.scalar(select(Order).options(*_order_load_options()).where(Order.id == order.id))
    if reloaded is None:
        raise NotFoundError("Order not found.")
    return format_order_response(reloaded)
