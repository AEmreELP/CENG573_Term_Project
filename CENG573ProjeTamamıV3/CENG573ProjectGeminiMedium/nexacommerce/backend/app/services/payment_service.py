from decimal import Decimal
import secrets
from typing import Optional
from sqlalchemy.orm import Session
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.integrations.email_service import send_templated_notification
from app.integrations.stripe_gateway import payment_gateway
from app.models.catalog import InventoryMovement
from app.models.commerce import (
    Order,
    OrderItem,
    OrderStatusHistory,
    ReturnItem,
    ReturnRequest,
)
from app.models.customer import CustomerProfile
from app.models.finance import (
    Payment,
    PaymentEvent,
    PaymentTransaction,
    Refund,
    RefundTransaction,
)
from app.models.iam import User
from app.schemas.commerce import (
    PaymentCheckoutRequest,
    PaymentOut,
    PaymentTransactionOut,
    RefundCreateRequest,
    RefundOut,
    ReturnItemOut,
    ReturnRequestCreate,
    ReturnRequestOut,
    ReturnReviewUpdateRequest,
)
from app.schemas.common import quantize_money
from app.services.audit_service import record_audit_event
from app.services.catalog_service import invalidate_catalog_cache
from app.services.order_service import _resolve_inventory_row


def serialize_payment(db: Session, payment: Payment) -> PaymentOut:
    order = db.query(Order).filter(Order.id == payment.order_id).first()
    return PaymentOut(
        id=payment.id,
        order_id=payment.order_id,
        order_reference=order.order_reference if order else None,
        user_id=payment.user_id,
        provider=payment.provider,
        provider_session_id=payment.provider_session_id,
        provider_payment_intent_id=payment.provider_payment_intent_id,
        amount=quantize_money(payment.amount),
        refunded_amount=quantize_money(payment.refunded_amount),
        currency=payment.currency,
        status=payment.status,
        checkout_url=payment.checkout_url,
        failure_reason=payment.failure_reason,
        transactions=[PaymentTransactionOut.model_validate(tx) for tx in payment.transactions],
        created_at=payment.created_at,
        updated_at=payment.updated_at,
    )


def initiate_payment_checkout(
    db: Session,
    *,
    user: User,
    payload: PaymentCheckoutRequest,
    request_id: str,
    ip_address: str,
) -> PaymentOut:
    order = db.query(Order).filter(Order.id == payload.order_id).first()
    if order is None:
        raise AppError(404, "order_not_found", "Order not found.")
    if order.user_id != user.id and not {"admin", "super_admin"}.intersection(user.role_names):
        raise AppError(403, "forbidden_order_payment", "You cannot initiate payment for another user's order.")
    if order.status != "pending_payment":
        raise AppError(
            409,
            "order_not_payable",
            f"Order '{order.order_reference}' is currently '{order.status}' and does not require payment.",
        )

    existing_pending = (
        db.query(Payment)
        .filter(Payment.order_id == order.id, Payment.status.in_(["pending", "processing"]))
        .order_by(Payment.id.desc())
        .first()
    )
    if existing_pending is not None:
        return serialize_payment(db, existing_pending)

    gateway_resp = payment_gateway.create_checkout_session(
        order_id=order.id,
        order_reference=order.order_reference,
        amount=quantize_money(order.total_amount),
        currency=order.currency,
        customer_email=user.email,
        success_url=payload.success_url,
        cancel_url=payload.cancel_url,
    )

    payment = Payment(
        order_id=order.id,
        user_id=order.user_id,
        provider=gateway_resp["provider"],
        provider_session_id=gateway_resp["session_id"],
        provider_payment_intent_id=gateway_resp["payment_intent_id"],
        amount=quantize_money(order.total_amount),
        refunded_amount=Decimal("0.00"),
        currency=order.currency,
        status="pending",
        checkout_url=gateway_resp["checkout_url"],
    )
    db.add(payment)
    db.flush()

    db.add(
        PaymentTransaction(
            payment_id=payment.id,
            transaction_reference=f"tx_init_{secrets.token_hex(8)}",
            transaction_type="authorization_session",
            amount=payment.amount,
            currency=payment.currency,
            status="pending",
            raw_response=gateway_resp["raw"],
        )
    )
    order.payment_reference = payment.provider_payment_intent_id

    record_audit_event(
        db,
        action_type="payment.checkout_initiated",
        resource_type="payment",
        resource_id=payment.id,
        actor=user,
        request_id=request_id,
        ip_address=ip_address,
        metadata={"order_reference": order.order_reference, "amount": str(payment.amount)},
    )
    db.commit()
    db.refresh(payment)
    return serialize_payment(db, payment)


def settle_verified_payment(
    db: Session,
    *,
    payment: Payment,
    actor: Optional[User],
    verification_source: str,
    external_reference: Optional[str] = None,
    raw_payload: Optional[dict] = None,
    request_id: str = "system",
    ip_address: str = "127.0.0.1",
) -> PaymentOut:
    settings = get_settings()
    interactive_sandbox = verification_source == "sandbox_interactive"
    if interactive_sandbox:
        if (settings.APP_ENV or "").lower() not in {"development", "testing"} or payment_gateway.is_live_stripe_test_mode:
            raise AppError(
                403,
                "sandbox_confirmation_disabled",
                "Interactive sandbox confirmation is disabled outside local mock mode; use signed Stripe webhooks.",
            )
        if payment.provider != "stripe_mock_sandbox":
            raise AppError(
                403,
                "provider_requires_webhook",
                "Live Stripe test-mode payments can only be settled via verified Stripe webhooks.",
            )

    try:
        verification_meta = payment_gateway.verify_settlement_eligibility(
            provider=payment.provider,
            session_id=payment.provider_session_id,
            payment_intent_id=payment.provider_payment_intent_id,
            interactive_sandbox=interactive_sandbox,
        )
    except PermissionError as exc:
        raise AppError(403, "sandbox_confirmation_disabled", str(exc))
    except ValueError as exc:
        raise AppError(409, "provider_settlement_unverified", str(exc))

    if payment.status == "succeeded":
        return serialize_payment(db, payment)
    if payment.status not in {"pending", "processing", "failed"}:
        raise AppError(
            409,
            "invalid_payment_state",
            f"Payment in state '{payment.status}' cannot be confirmed.",
        )

    order = db.query(Order).filter(Order.id == payment.order_id).first()
    if order is None:
        raise AppError(404, "order_not_found", "Associated order not found.")
    if order.status == "canceled":
        raise AppError(409, "order_canceled", "Cannot confirm payment on a canceled order.")

    payment.status = "succeeded"
    payment.failure_reason = None
    tx_ref = external_reference or f"tx_charge_{secrets.token_hex(8)}"
    db.add(
        PaymentTransaction(
            payment_id=payment.id,
            transaction_reference=tx_ref,
            transaction_type="charge",
            amount=payment.amount,
            currency=payment.currency,
            status="succeeded",
            raw_response={**(raw_payload or {}), **verification_meta},
        )
    )

    # Finalize reserved stock into sold stock
    if not order.stock_finalized:
        for item in order.items:
            inv = _resolve_inventory_row(db, item.product_id, item.variant_id)
            if inv is not None:
                if order.stock_reserved:
                    consume = min(inv.reserved_stock, item.quantity)
                    inv.reserved_stock -= consume
                inv.sold_stock += item.quantity
                db.add(
                    InventoryMovement(
                        inventory_id=inv.id,
                        product_id=item.product_id,
                        variant_id=item.variant_id,
                        movement_type="sale_confirmed",
                        quantity_change=0,
                        reason=f"Payment succeeded for order {order.order_reference}",
                        reference_type="payment",
                        reference_id=str(payment.id),
                        actor_id=actor.id if actor else order.user_id,
                    )
                )
        order.stock_reserved = False
        order.stock_finalized = True

    if order.status == "pending_payment":
        order.status = "paid"
        order.payment_reference = payment.provider_payment_intent_id or tx_ref
        db.add(
            OrderStatusHistory(
                order_id=order.id,
                from_status="pending_payment",
                to_status="paid",
                actor_id=actor.id if actor else order.user_id,
                note="Sandbox payment confirmed.",
            )
        )

    profile = db.query(CustomerProfile).filter(CustomerProfile.user_id == order.user_id).first()
    if profile is not None:
        profile.loyalty_points += max(1, int(Decimal(str(order.total_amount))))

    customer = db.query(User).filter(User.id == order.user_id).first()
    if customer is not None:
        send_templated_notification(
            db,
            user_id=customer.id,
            recipient_email=customer.email,
            notification_type="payment_confirmation",
            context={
                "first_name": customer.first_name,
                "order_reference": order.order_reference,
                "total_amount": str(payment.amount),
                "currency": payment.currency,
            },
        )

    record_audit_event(
        db,
        action_type="payment.succeeded",
        resource_type="payment",
        resource_id=payment.id,
        actor=actor,
        actor_id=order.user_id if actor is None else None,
        request_id=request_id,
        ip_address=ip_address,
        metadata={"order_reference": order.order_reference, "amount": str(payment.amount)},
    )
    db.commit()
    db.refresh(payment)
    return serialize_payment(db, payment)


def record_payment_failure(
    db: Session,
    *,
    payment: Payment,
    reason: str,
    actor: Optional[User],
    request_id: str,
    ip_address: str,
) -> PaymentOut:
    if payment.status in {"succeeded", "refunded", "partially_refunded"}:
        raise AppError(409, "payment_already_settled", "Cannot mark an already settled payment as failed.")

    payment.status = "failed"
    payment.failure_reason = reason[:250]
    db.add(
        PaymentTransaction(
            payment_id=payment.id,
            transaction_reference=f"tx_fail_{secrets.token_hex(8)}",
            transaction_type="charge_attempt",
            amount=payment.amount,
            currency=payment.currency,
            status="failed",
            raw_response={"reason": reason},
        )
    )
    order = db.query(Order).filter(Order.id == payment.order_id).first()
    if order:
        customer = db.query(User).filter(User.id == order.user_id).first()
        if customer:
            send_templated_notification(
                db,
                user_id=customer.id,
                recipient_email=customer.email,
                notification_type="payment_failure",
                context={
                    "first_name": customer.first_name,
                    "order_reference": order.order_reference,
                    "reason": reason,
                },
            )
    record_audit_event(
        db,
        action_type="payment.failed",
        resource_type="payment",
        resource_id=payment.id,
        actor=actor,
        request_id=request_id,
        ip_address=ip_address,
        outcome="failure",
        metadata={"reason": reason},
    )
    db.commit()
    db.refresh(payment)
    return serialize_payment(db, payment)


def process_stripe_webhook(
    db: Session,
    *,
    payload_bytes: bytes,
    signature_header: Optional[str],
    request_id: str,
    ip_address: str,
) -> dict:
    try:
        event_data = payment_gateway.parse_and_verify_webhook(payload_bytes, signature_header)
    except ValueError as exc:
        raise AppError(400, "invalid_webhook_signature", str(exc))

    ext_event_id = str(event_data.get("id"))
    event_type = str(event_data.get("type"))

    duplicate = db.query(PaymentEvent).filter(PaymentEvent.external_event_id == ext_event_id).first()
    if duplicate is not None:
        return {"received": True, "duplicate": True, "event_id": ext_event_id}

    obj = (event_data.get("data") or {}).get("object") or {}
    session_id = obj.get("id") if event_type.startswith("checkout.session") else obj.get("session_id")
    intent_id = obj.get("payment_intent") or (obj.get("id") if event_type.startswith("payment_intent") else None)
    payment_id_meta = (obj.get("metadata") or {}).get("payment_id")

    payment: Optional[Payment] = None
    if payment_id_meta and str(payment_id_meta).isdigit():
        payment = db.query(Payment).filter(Payment.id == int(payment_id_meta)).first()
    if payment is None and session_id:
        payment = db.query(Payment).filter(Payment.provider_session_id == session_id).first()
    if payment is None and intent_id:
        payment = db.query(Payment).filter(Payment.provider_payment_intent_id == intent_id).first()

    db.add(
        PaymentEvent(
            payment_id=payment.id if payment else None,
            external_event_id=ext_event_id,
            event_type=event_type,
            status="processed",
            payload=event_data,
        )
    )
    db.flush()

    if payment is not None:
        if event_type in {"checkout.session.completed", "payment_intent.succeeded"}:
            settle_verified_payment(
                db,
                payment=payment,
                actor=None,
                verification_source="webhook_hmac",
                external_reference=f"wh_{ext_event_id}",
                raw_payload=obj,
                request_id=request_id,
                ip_address=ip_address,
            )
        elif event_type in {"payment_intent.payment_failed", "checkout.session.expired"}:
            record_payment_failure(
                db,
                payment=payment,
                reason=obj.get("failure_message") or f"Webhook event {event_type}",
                actor=None,
                request_id=request_id,
                ip_address=ip_address,
            )
    else:
        db.commit()

    return {"received": True, "duplicate": False, "event_id": ext_event_id}


def serialize_return_request(db: Session, ret: ReturnRequest) -> ReturnRequestOut:
    order = db.query(Order).filter(Order.id == ret.order_id).first()
    items_out: list[ReturnItemOut] = []
    for ri in ret.items:
        oi = db.query(OrderItem).filter(OrderItem.id == ri.order_item_id).first()
        items_out.append(
            ReturnItemOut(
                id=ri.id,
                order_item_id=ri.order_item_id,
                product_name=oi.product_name_snapshot if oi else None,
                quantity=ri.quantity,
                reason=ri.reason,
                condition_status=ri.condition_status,
            )
        )
    return ReturnRequestOut(
        id=ret.id,
        order_id=ret.order_id,
        order_reference=order.order_reference if order else None,
        user_id=ret.user_id,
        status=ret.status,
        reason=ret.reason,
        inspection_notes=ret.inspection_notes,
        requested_refund_amount=quantize_money(ret.requested_refund_amount),
        reviewed_by_id=ret.reviewed_by_id,
        attachment_file_id=ret.attachment_file_id,
        items=items_out,
        created_at=ret.created_at,
        updated_at=ret.updated_at,
    )


def create_return_request(
    db: Session,
    *,
    user: User,
    order_id: int,
    payload: ReturnRequestCreate,
    request_id: str,
    ip_address: str,
) -> ReturnRequestOut:
    order = db.query(Order).filter(Order.id == order_id).first()
    if order is None:
        raise AppError(404, "order_not_found", "Order not found.")
    if order.user_id != user.id:
        raise AppError(403, "forbidden_order_return", "You can only request returns on your own orders.")
    if order.status not in {"shipped", "delivered", "partially_refunded"}:
        raise AppError(
            409,
            "order_not_returnable",
            f"Orders in status '{order.status}' are not eligible for product returns.",
        )

    order_items_by_id = {oi.id: oi for oi in order.items}
    estimated_refund = Decimal("0.00")

    ret = ReturnRequest(
        order_id=order.id,
        user_id=user.id,
        status="requested",
        reason=payload.reason.strip(),
        attachment_file_id=payload.attachment_file_id,
        requested_refund_amount=Decimal("0.00"),
    )
    db.add(ret)
    db.flush()

    for item_in in payload.items:
        oi = order_items_by_id.get(item_in.order_item_id)
        if oi is None:
            raise AppError(400, "invalid_order_item", f"Order item #{item_in.order_item_id} does not belong to order.")
        remaining_qty = oi.quantity - oi.returned_quantity
        if item_in.quantity > remaining_qty:
            raise AppError(
                409,
                "return_quantity_exceeded",
                f"Cannot return {item_in.quantity} unit(s) of '{oi.product_name_snapshot}' (eligible: {remaining_qty}).",
            )
        oi.returned_quantity += item_in.quantity
        estimated_refund += quantize_money(Decimal(str(oi.unit_price)) * item_in.quantity)
        db.add(
            ReturnItem(
                return_request_id=ret.id,
                order_item_id=oi.id,
                quantity=item_in.quantity,
                reason=item_in.reason.strip() or payload.reason.strip()[:240],
                condition_status="pending_inspection",
            )
        )

    ret.requested_refund_amount = min(quantize_money(order.total_amount), quantize_money(estimated_refund))
    prev_status = order.status
    order.status = "return_requested"
    db.add(
        OrderStatusHistory(
            order_id=order.id,
            from_status=prev_status,
            to_status="return_requested",
            actor_id=user.id,
            note=f"Return request #{ret.id} submitted by customer.",
        )
    )

    record_audit_event(
        db,
        action_type="return.requested",
        resource_type="return_request",
        resource_id=ret.id,
        actor=user,
        request_id=request_id,
        ip_address=ip_address,
        metadata={"order_reference": order.order_reference, "estimated_refund": str(ret.requested_refund_amount)},
    )
    db.commit()
    db.refresh(ret)
    return serialize_return_request(db, ret)


def review_return_request(
    db: Session,
    *,
    admin: User,
    return_id: int,
    payload: ReturnReviewUpdateRequest,
    request_id: str,
    ip_address: str,
) -> ReturnRequestOut:
    ret = db.query(ReturnRequest).filter(ReturnRequest.id == return_id).first()
    if ret is None:
        raise AppError(404, "return_not_found", "Return request not found.")

    order = db.query(Order).filter(Order.id == ret.order_id).first()
    if order is None:
        raise AppError(404, "order_not_found", "Associated order not found.")

    prev_ret_status = ret.status
    ret.status = payload.status
    ret.inspection_notes = payload.inspection_notes.strip()
    ret.reviewed_by_id = admin.id

    if payload.status == "rejected" and prev_ret_status != "rejected":
        for ri in ret.items:
            oi = db.query(OrderItem).filter(OrderItem.id == ri.order_item_id).first()
            if oi:
                oi.returned_quantity = max(0, oi.returned_quantity - ri.quantity)
            ri.condition_status = "rejected"
        if order.status == "return_requested":
            order.status = "delivered"
            db.add(
                OrderStatusHistory(
                    order_id=order.id,
                    from_status="return_requested",
                    to_status="delivered",
                    actor_id=admin.id,
                    note=f"Return request #{ret.id} rejected.",
                )
            )
    elif payload.status in {"approved", "received", "completed"} and prev_ret_status == "requested":
        # Restore returned items back into available stock
        for ri in ret.items:
            ri.condition_status = "inspected_restocked"
            oi = db.query(OrderItem).filter(OrderItem.id == ri.order_item_id).first()
            if oi:
                inv = _resolve_inventory_row(db, oi.product_id, oi.variant_id)
                if inv:
                    inv.available_stock += ri.quantity
                    inv.sold_stock = max(0, inv.sold_stock - ri.quantity)
                    db.add(
                        InventoryMovement(
                            inventory_id=inv.id,
                            product_id=oi.product_id,
                            variant_id=oi.variant_id,
                            movement_type="return_restock",
                            quantity_change=ri.quantity,
                            reason=f"Return request #{ret.id} approved",
                            reference_type="return_request",
                            reference_id=str(ret.id),
                            actor_id=admin.id,
                        )
                    )
        if order.status == "return_requested":
            order.status = "returned"
            db.add(
                OrderStatusHistory(
                    order_id=order.id,
                    from_status="return_requested",
                    to_status="returned",
                    actor_id=admin.id,
                    note=f"Return request #{ret.id} {payload.status}.",
                )
            )
        invalidate_catalog_cache()

    customer = db.query(User).filter(User.id == ret.user_id).first()
    if customer:
        send_templated_notification(
            db,
            user_id=customer.id,
            recipient_email=customer.email,
            notification_type="return_update",
            context={
                "first_name": customer.first_name,
                "return_id": ret.id,
                "order_reference": order.order_reference,
                "status": ret.status,
            },
        )

    record_audit_event(
        db,
        action_type="return.reviewed",
        resource_type="return_request",
        resource_id=ret.id,
        actor=admin,
        request_id=request_id,
        ip_address=ip_address,
        metadata={"status": ret.status, "order_reference": order.order_reference},
    )
    db.commit()
    db.refresh(ret)
    return serialize_return_request(db, ret)


def process_refund(
    db: Session,
    *,
    admin: User,
    payload: RefundCreateRequest,
    request_id: str,
    ip_address: str,
) -> RefundOut:
    order = db.query(Order).filter(Order.id == payload.order_id).first()
    if order is None:
        raise AppError(404, "order_not_found", "Order not found.")

    if payload.payment_id is not None:
        payment = (
            db.query(Payment)
            .filter(Payment.id == payload.payment_id, Payment.order_id == order.id)
            .first()
        )
    else:
        payment = (
            db.query(Payment)
            .filter(
                Payment.order_id == order.id,
                Payment.status.in_(["succeeded", "partially_refunded"]),
            )
            .order_by(Payment.id.desc())
            .first()
        )

    if payment is None:
        raise AppError(400, "no_refundable_payment", "No settled payment record found for this order.")

    remaining = quantize_money(Decimal(str(payment.amount)) - Decimal(str(payment.refunded_amount)))
    if remaining <= Decimal("0.00"):
        raise AppError(409, "already_fully_refunded", "This payment has already been refunded in full.")

    refund_amount = quantize_money(payload.amount) if payload.amount is not None else remaining
    if refund_amount > remaining:
        raise AppError(
            400,
            "refund_exceeds_remaining",
            f"Requested refund ({refund_amount}) exceeds remaining refundable balance ({remaining}).",
        )

    gw_res = payment_gateway.create_refund(
        payment_intent_id=payment.provider_payment_intent_id or f"pi_test_mock_{payment.id}",
        amount=refund_amount,
        currency=payment.currency,
        reason=payload.reason,
    )

    refund = Refund(
        order_id=order.id,
        payment_id=payment.id,
        return_request_id=payload.return_request_id,
        initiated_by_id=admin.id,
        amount=refund_amount,
        currency=payment.currency,
        reason=payload.reason.strip(),
        status=gw_res["status"],
        provider_refund_id=gw_res["refund_id"],
    )
    db.add(refund)
    db.flush()

    db.add(
        RefundTransaction(
            refund_id=refund.id,
            transaction_reference=gw_res["refund_id"],
            amount=refund_amount,
            status=gw_res["status"],
            raw_response=gw_res["raw"],
        )
    )

    new_refunded_total = quantize_money(Decimal(str(payment.refunded_amount)) + refund_amount)
    payment.refunded_amount = new_refunded_total
    is_full = new_refunded_total >= quantize_money(payment.amount)
    payment.status = "refunded" if is_full else "partially_refunded"

    prev_order_status = order.status
    order.status = "refunded" if is_full else "partially_refunded"
    db.add(
        OrderStatusHistory(
            order_id=order.id,
            from_status=prev_order_status,
            to_status=order.status,
            actor_id=admin.id,
            note=f"Refund of {refund_amount} {payment.currency} processed ({payload.reason[:120]}).",
        )
    )

    if payload.return_request_id is not None:
        ret = db.query(ReturnRequest).filter(ReturnRequest.id == payload.return_request_id).first()
        if ret and ret.order_id == order.id:
            ret.status = "completed"

    customer = db.query(User).filter(User.id == order.user_id).first()
    if customer:
        send_templated_notification(
            db,
            user_id=customer.id,
            recipient_email=customer.email,
            notification_type="refund_confirmation",
            context={
                "first_name": customer.first_name,
                "order_reference": order.order_reference,
                "refund_amount": str(refund_amount),
                "currency": payment.currency,
            },
        )

    record_audit_event(
        db,
        action_type="payment.refund_processed",
        resource_type="refund",
        resource_id=refund.id,
        actor=admin,
        request_id=request_id,
        ip_address=ip_address,
        metadata={
            "order_reference": order.order_reference,
            "amount": str(refund_amount),
            "full_refund": is_full,
        },
    )
    db.commit()
    db.refresh(refund)
    return RefundOut(
        id=refund.id,
        order_id=refund.order_id,
        order_reference=order.order_reference,
        payment_id=refund.payment_id,
        return_request_id=refund.return_request_id,
        initiated_by_id=refund.initiated_by_id,
        amount=quantize_money(refund.amount),
        currency=refund.currency,
        reason=refund.reason,
        status=refund.status,
        provider_refund_id=refund.provider_refund_id,
        created_at=refund.created_at,
    )
