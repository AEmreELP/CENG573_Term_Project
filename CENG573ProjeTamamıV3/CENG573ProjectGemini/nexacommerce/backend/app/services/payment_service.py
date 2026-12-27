from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import RequestContext, assert_owner_or_staff
from app.core.exceptions import (
    AppException,
    InvalidStateTransitionError,
    NotFoundError,
)
from app.integrations.stripe_service import payment_gateway
from app.models.finance import (
    Payment,
    PaymentEvent,
    PaymentTransaction,
    Refund,
    RefundTransaction,
)
from app.models.iam import User
from app.models.orders import Order, OrderStatusHistory, ReturnRequest
from app.schemas.orders import (
    AdminRefundCreateRequest,
    PaymentCheckoutRequest,
    PaymentResponse,
    PaymentSimulateActionRequest,
    PaymentTransactionResponse,
    RefundResponse,
)
from app.services.audit_service import record_audit_event
from app.services.inventory_service import commit_reserved_stock, restock_sold_items
from app.services.notification_service import create_and_dispatch_notification
from app.services.order_service import ensure_order_invoice

ALLOWED_PAYMENT_TRANSITIONS: dict[str, set[str]] = {
    "pending": {"processing", "succeeded", "failed", "canceled"},
    "processing": {"succeeded", "failed", "canceled"},
    "succeeded": {"partially_refunded", "refunded"},
    "partially_refunded": {"partially_refunded", "refunded"},
    "failed": set(),
    "canceled": set(),
    "refunded": set(),
}


def validate_payment_transition(current_status: str, target_status: str) -> None:
    if current_status == target_status:
        return
    allowed = ALLOWED_PAYMENT_TRANSITIONS.get(current_status, set())
    if target_status not in allowed:
        raise InvalidStateTransitionError(
            f"Cannot transition payment from '{current_status}' to '{target_status}'."
        )


def format_payment_response(payment: Payment) -> PaymentResponse:
    return PaymentResponse(
        id=payment.id,
        payment_reference=payment.payment_reference,
        order_id=payment.order_id,
        order_reference=payment.order.order_reference if payment.order else None,
        user_id=payment.user_id,
        provider=payment.provider,
        provider_session_id=payment.provider_session_id,
        provider_payment_intent_id=payment.provider_payment_intent_id,
        status=payment.status,
        amount=Decimal(payment.amount),
        refunded_amount=Decimal(payment.refunded_amount),
        currency=payment.currency,
        checkout_url=payment.checkout_url,
        failure_code=payment.failure_code,
        failure_message=payment.failure_message,
        paid_at=payment.paid_at,
        created_at=payment.created_at,
        updated_at=payment.updated_at,
        transactions=[PaymentTransactionResponse.model_validate(t) for t in payment.transactions],
    )


def _apply_payment_succeeded(db: Session, payment: Payment, provider_tx_id: str, raw_payload: dict[str, Any]) -> None:
    if payment.status == "succeeded":
        return
    validate_payment_transition(payment.status, "succeeded")
    now = datetime.now(timezone.utc)
    payment.status = "succeeded"
    payment.paid_at = now
    payment.failure_code = None
    payment.failure_message = None

    db.add(
        PaymentTransaction(
            payment_id=payment.id,
            transaction_type="charge",
            provider_transaction_id=provider_tx_id,
            amount=payment.amount,
            currency=payment.currency,
            status="succeeded",
            raw_response=raw_payload,
        )
    )

    order = db.scalar(select(Order).options(selectinload(Order.items)).where(Order.id == payment.order_id))
    if order is not None and order.status == "pending_payment":
        prev_status = order.status
        order.status = "paid"
        order.paid_at = now
        order.payment_reference = payment.payment_reference
        order.reservation_expires_at = None

        for item in order.items:
            commit_reserved_stock(
                db,
                product_id=item.product_id,
                variant_id=item.variant_id,
                quantity=item.quantity,
                order_reference=order.order_reference,
                actor_id=order.user_id,
            )

        db.add(
            OrderStatusHistory(
                order_id=order.id,
                from_status=prev_status,
                to_status="paid",
                note=f"Payment {payment.payment_reference} succeeded.",
                actor_id=order.user_id,
            )
        )
        ensure_order_invoice(db, order)

        customer = db.get(User, order.user_id)
        if customer:
            create_and_dispatch_notification(
                db,
                notification_type="payment_confirmation",
                user=customer,
                context={
                    "payment_reference": payment.payment_reference,
                    "order_reference": order.order_reference,
                    "amount": f"{payment.amount:.2f}",
                    "currency": payment.currency,
                },
            )


def _apply_payment_failed(db: Session, payment: Payment, reason: str, raw_payload: dict[str, Any]) -> None:
    if payment.status == "failed":
        return
    validate_payment_transition(payment.status, "failed")
    payment.status = "failed"
    payment.failure_code = "card_declined_sandbox"
    payment.failure_message = reason[:250]

    db.add(
        PaymentTransaction(
            payment_id=payment.id,
            transaction_type="failure",
            provider_transaction_id=f"tx_fail_{uuid.uuid4().hex[:12]}",
            amount=payment.amount,
            currency=payment.currency,
            status="failed",
            raw_response=raw_payload,
        )
    )

    order = db.get(Order, payment.order_id)
    customer = db.get(User, payment.user_id)
    if order and customer:
        create_and_dispatch_notification(
            db,
            notification_type="payment_failure",
            user=customer,
            context={"order_reference": order.order_reference, "reason": reason},
        )


def _apply_payment_canceled(db: Session, payment: Payment) -> None:
    if payment.status == "canceled":
        return
    validate_payment_transition(payment.status, "canceled")
    payment.status = "canceled"
    db.add(
        PaymentTransaction(
            payment_id=payment.id,
            transaction_type="void",
            provider_transaction_id=f"tx_void_{uuid.uuid4().hex[:12]}",
            amount=payment.amount,
            currency=payment.currency,
            status="canceled",
            raw_response={"status": "canceled"},
        )
    )


def initialize_checkout_payment(
    db: Session,
    user: User,
    payload: PaymentCheckoutRequest,
    ctx: RequestContext,
) -> PaymentResponse:
    if payload.idempotency_key:
        idem_existing = db.scalar(
            select(Payment)
            .options(selectinload(Payment.transactions), selectinload(Payment.order))
            .where(Payment.idempotency_key == payload.idempotency_key)
        )
        if idem_existing is not None and idem_existing.user_id == user.id:
            return format_payment_response(idem_existing)

    order = db.scalar(select(Order).where(Order.id == payload.order_id))
    if order is None:
        raise NotFoundError("Order not found.")
    assert_owner_or_staff(user, order.user_id)

    if order.status != "pending_payment":
        raise AppException(f"Order is currently '{order.status}' and cannot initialize a new payment.", code="ORDER_NOT_PAYABLE")

    pay_ref = f"PAY-{uuid.uuid4().hex[:12].upper()}"
    session_info = payment_gateway.create_checkout_session(
        payment_reference=pay_ref,
        order_reference=order.order_reference,
        amount=Decimal(order.total_amount),
        currency=order.currency,
        customer_email=user.email,
        idempotency_key=payload.idempotency_key,
    )

    payment = Payment(
        payment_reference=pay_ref,
        order_id=order.id,
        user_id=user.id,
        provider=session_info["provider"],
        provider_session_id=session_info["session_id"],
        provider_payment_intent_id=session_info["payment_intent_id"],
        status="pending",
        amount=order.total_amount,
        refunded_amount=Decimal("0.00"),
        currency=order.currency,
        checkout_url=session_info["checkout_url"],
        idempotency_key=payload.idempotency_key,
    )
    db.add(payment)
    db.flush()

    db.add(
        PaymentTransaction(
            payment_id=payment.id,
            transaction_type="authorization",
            provider_transaction_id=session_info["session_id"],
            amount=payment.amount,
            currency=payment.currency,
            status="pending",
            raw_response=session_info["raw"],
        )
    )
    order.payment_reference = pay_ref

    if payload.simulate_outcome == "succeeded":
        _apply_payment_succeeded(db, payment, session_info["payment_intent_id"], {"simulated": True})
    elif payload.simulate_outcome == "failed":
        _apply_payment_failed(db, payment, "Sandbox simulated card decline", {"simulated": True})
    elif payload.simulate_outcome == "canceled":
        _apply_payment_canceled(db, payment)

    record_audit_event(
        db,
        action_type="payment.initialized",
        resource_type="payment",
        resource_id=payment.id,
        actor=user,
        ip_address=ctx.ip_address,
        metadata={
            "payment_reference": pay_ref,
            "order_reference": order.order_reference,
            "status": payment.status,
        },
    )
    db.commit()

    reloaded = db.scalar(
        select(Payment)
        .options(selectinload(Payment.transactions), selectinload(Payment.order))
        .where(Payment.id == payment.id)
    )
    if reloaded is None:
        raise NotFoundError("Payment not found.")
    return format_payment_response(reloaded)


def simulate_sandbox_payment_action(
    db: Session,
    payment_id: int,
    user: User,
    payload: PaymentSimulateActionRequest,
    ctx: RequestContext,
) -> PaymentResponse:
    payment = db.scalar(
        select(Payment)
        .options(selectinload(Payment.transactions), selectinload(Payment.order))
        .where(Payment.id == payment_id)
    )
    if payment is None:
        raise NotFoundError("Payment not found.")
    assert_owner_or_staff(user, payment.user_id)

    if payload.outcome == "succeeded":
        _apply_payment_succeeded(
            db,
            payment,
            payment.provider_payment_intent_id or f"pi_sim_{uuid.uuid4().hex[:12]}",
            {"sandbox_portal": "confirmed"},
        )
    elif payload.outcome == "failed":
        _apply_payment_failed(
            db,
            payment,
            payload.failure_reason or "Sandbox card declined by customer test action",
            {"sandbox_portal": "failed"},
        )
    elif payload.outcome == "canceled":
        _apply_payment_canceled(db, payment)

    record_audit_event(
        db,
        action_type=f"payment.{payload.outcome}",
        resource_type="payment",
        resource_id=payment.id,
        actor=user,
        ip_address=ctx.ip_address,
        metadata={"payment_reference": payment.payment_reference},
    )
    db.commit()
    reloaded = db.scalar(
        select(Payment)
        .options(selectinload(Payment.transactions), selectinload(Payment.order))
        .where(Payment.id == payment.id)
    )
    if reloaded is None:
        raise NotFoundError("Payment not found.")
    return format_payment_response(reloaded)


def get_payment_detail(db: Session, payment_id: int, requester: User) -> PaymentResponse:
    payment = db.scalar(
        select(Payment)
        .options(selectinload(Payment.transactions), selectinload(Payment.order))
        .where(Payment.id == payment_id)
    )
    if payment is None:
        raise NotFoundError("Payment not found.")
    assert_owner_or_staff(requester, payment.user_id)
    return format_payment_response(payment)


def process_webhook_event(
    db: Session,
    raw_body: bytes,
    signature_header: str | None,
) -> dict[str, Any]:
    event_data = payment_gateway.verify_and_parse_webhook(raw_body, signature_header)
    provider_event_id = str(event_data["id"])
    event_type = str(event_data["type"])

    existing_evt = db.scalar(select(PaymentEvent).where(PaymentEvent.provider_event_id == provider_event_id))
    if existing_evt is not None:
        return {
            "received": True,
            "duplicate": True,
            "event_id": provider_event_id,
            "status": "already_processed",
        }

    obj = (event_data.get("data") or {}).get("object") or {}
    metadata = obj.get("metadata") or {}
    pay_ref = metadata.get("payment_reference") or obj.get("payment_reference")
    intent_id = obj.get("payment_intent") or obj.get("id")
    session_id = obj.get("session_id") or obj.get("id")

    payment: Payment | None = None
    if pay_ref:
        payment = db.scalar(select(Payment).where(Payment.payment_reference == str(pay_ref)))
    if payment is None and intent_id:
        payment = db.scalar(select(Payment).where(Payment.provider_payment_intent_id == str(intent_id)))
    if payment is None and session_id:
        payment = db.scalar(select(Payment).where(Payment.provider_session_id == str(session_id)))

    evt_record = PaymentEvent(
        payment_id=payment.id if payment else None,
        provider="stripe" if payment_gateway.use_live_stripe_sdk else "mock",
        provider_event_id=provider_event_id,
        event_type=event_type,
        payload=event_data,
        processed=False,
    )
    db.add(evt_record)
    db.flush()

    if payment is not None:
        if event_type in ("checkout.session.completed", "payment_intent.succeeded"):
            _apply_payment_succeeded(db, payment, str(intent_id or payment.provider_payment_intent_id or provider_event_id), event_data)
        elif event_type in ("payment_intent.payment_failed", "charge.failed"):
            reason = str(obj.get("failure_message") or "Payment declined by provider webhook")
            _apply_payment_failed(db, payment, reason, event_data)
        elif event_type in ("payment_intent.canceled", "checkout.session.expired"):
            _apply_payment_canceled(db, payment)

        record_audit_event(
            db,
            action_type="payment.webhook_processed",
            resource_type="payment",
            resource_id=payment.id,
            metadata={"event_id": provider_event_id, "event_type": event_type, "new_status": payment.status},
        )

    evt_record.processed = True
    evt_record.processed_at = datetime.now(timezone.utc)
    db.commit()
    return {
        "received": True,
        "duplicate": False,
        "event_id": provider_event_id,
        "payment_status": payment.status if payment else "unmatched",
    }


def create_refund(
    db: Session,
    payload: AdminRefundCreateRequest,
    actor: User,
    ip_address: str | None = None,
) -> RefundResponse:
    payment: Payment | None = None
    if payload.payment_id is not None:
        payment = db.get(Payment, payload.payment_id)
    elif payload.order_id is not None:
        payment = db.scalar(
            select(Payment).where(
                Payment.order_id == payload.order_id,
                Payment.status.in_(("succeeded", "partially_refunded")),
            )
        )
    elif payload.return_request_id is not None:
        ret = db.get(ReturnRequest, payload.return_request_id)
        if ret is not None:
            payment = db.scalar(
                select(Payment).where(
                    Payment.order_id == ret.order_id,
                    Payment.status.in_(("succeeded", "partially_refunded")),
                )
            )

    if payment is None:
        raise NotFoundError("No eligible succeeded payment found for refund.")

    if payment.status not in ("succeeded", "partially_refunded"):
        raise AppException(f"Payment in '{payment.status}' status is not eligible for refund.", code="PAYMENT_NOT_REFUNDABLE")

    remaining = (Decimal(payment.amount) - Decimal(payment.refunded_amount)).quantize(Decimal("0.01"))
    if remaining <= Decimal("0.00"):
        raise AppException("This payment has already been refunded in full.", code="ALREADY_FULLY_REFUNDED")

    refund_amount = Decimal(payload.amount).quantize(Decimal("0.01")) if payload.amount is not None else remaining
    if refund_amount > remaining:
        raise AppException(
            f"Requested refund amount ({refund_amount}) exceeds remaining refundable balance ({remaining}).",
            code="REFUND_EXCEEDS_BALANCE",
        )

    gateway_res = payment_gateway.issue_refund(
        payment_intent_id=payment.provider_payment_intent_id,
        amount=refund_amount,
        currency=payment.currency,
        reason=payload.reason,
    )

    now = datetime.now(timezone.utc)
    refund_ref = f"RFD-{uuid.uuid4().hex[:10].upper()}"
    refund = Refund(
        refund_reference=refund_ref,
        payment_id=payment.id,
        order_id=payment.order_id,
        return_request_id=payload.return_request_id,
        amount=refund_amount,
        currency=payment.currency,
        reason=payload.reason,
        status=gateway_res["status"],
        provider_refund_id=gateway_res["provider_refund_id"],
        initiated_by=actor.id,
        processed_at=now,
    )
    db.add(refund)
    db.flush()

    db.add(
        RefundTransaction(
            refund_id=refund.id,
            provider_transaction_id=gateway_res["provider_refund_id"],
            amount=refund_amount,
            currency=payment.currency,
            status=gateway_res["status"],
            raw_response=gateway_res["raw"],
        )
    )

    payment.refunded_amount = (Decimal(payment.refunded_amount) + refund_amount).quantize(Decimal("0.01"))
    is_full = payment.refunded_amount >= Decimal(payment.amount)
    payment.status = "refunded" if is_full else "partially_refunded"

    order = db.scalar(select(Order).options(selectinload(Order.items)).where(Order.id == payment.order_id))
    if order is not None:
        prev_order_status = order.status
        order.status = "refunded" if is_full else "partially_refunded"
        db.add(
            OrderStatusHistory(
                order_id=order.id,
                from_status=prev_order_status,
                to_status=order.status,
                note=f"Refund {refund_ref} of {refund_amount} {payment.currency} processed.",
                actor_id=actor.id,
            )
        )
        if payload.restock_order_items and is_full:
            for item in order.items:
                restock_qty = max(0, item.quantity - item.returned_quantity)
                if restock_qty > 0:
                    restock_sold_items(
                        db,
                        product_id=item.product_id,
                        variant_id=item.variant_id,
                        quantity=restock_qty,
                        reference_id=refund_ref,
                        reason=f"Restocked following full refund {refund_ref}",
                        actor_id=actor.id,
                    )

        customer = db.get(User, order.user_id)
        if customer:
            create_and_dispatch_notification(
                db,
                notification_type="refund_confirmation",
                user=customer,
                context={
                    "refund_reference": refund_ref,
                    "amount": f"{refund_amount:.2f}",
                    "currency": payment.currency,
                    "order_reference": order.order_reference,
                },
            )

    if payload.return_request_id is not None:
        ret_req = db.get(ReturnRequest, payload.return_request_id)
        if ret_req is not None:
            ret_req.status = "refunded"
            ret_req.approved_refund_amount = refund_amount

    record_audit_event(
        db,
        action_type="refund.processed",
        resource_type="refund",
        resource_id=refund.id,
        actor=actor,
        ip_address=ip_address,
        metadata={
            "refund_reference": refund_ref,
            "amount": str(refund_amount),
            "payment_id": payment.id,
            "order_id": payment.order_id,
        },
    )
    db.commit()
    db.refresh(refund)
    return RefundResponse.model_validate(refund)
