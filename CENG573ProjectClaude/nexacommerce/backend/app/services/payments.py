"""Payment state machine, event processing and refunds.

Lock order everywhere: order row first, then payment row.
"""
import logging
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.errors import Conflict, ExternalServiceError, Invalid, NotFound
from app.core.security import now
from app.integrations.payments import get_gateway
from app.models import (IntegrationSetting, Order, Payment, PaymentEvent, PaymentTransaction, Refund,
                        RefundTransaction, User)
from app.services import audit, inventory, notifications, orders

log = logging.getLogger("app.payments")

PAYMENT_TRANSITIONS = {
    "pending": {"processing", "succeeded", "failed", "canceled"},
    "processing": {"succeeded", "failed", "canceled"},
    "failed": {"processing", "succeeded", "canceled"},  # the customer may retry inside the same session
    "canceled": {"succeeded"},  # a late capture must be recorded so it can be refunded
    "succeeded": {"partially_refunded", "refunded"},
    "partially_refunded": {"refunded"},
    "refunded": set(),
}
OPEN = ("pending", "processing")


def _txn(db: Session, payment: Payment, kind: str, amount: Decimal, ref: str | None = None) -> None:
    db.add(PaymentTransaction(payment_id=payment.id, kind=kind, status=payment.status, amount=amount,
                              provider_ref=ref))


def _set_status(db: Session, payment: Payment, status: str) -> bool:
    if status not in PAYMENT_TRANSITIONS[payment.status]:
        return False  # out-of-order events never move a payment backwards
    audit.record(db, None, "payment.status", "payment", payment.id, from_status=payment.status, to_status=status)
    payment.status = status
    return True


def checkout(db: Session, user: User, order_id: int) -> Payment:
    order = orders.lock(db, order_id)
    if order.user_id != user.id:
        raise NotFound("Order was not found.")
    if order.status != "pending_payment":
        raise Conflict("This order is not awaiting payment.", code="invalid_transition")
    if order.expires_at and order.expires_at <= now():
        orders.cancel_unpaid(db, order, None, "Payment window expired")
        db.commit()
        raise Conflict("This order has expired. Please order again.", code="order_expired")
    # A failed attempt keeps its provider session, so it is reused rather than opening a second one.
    current = db.scalar(select(Payment).where(Payment.order_id == order.id, Payment.status.in_((*OPEN, "failed")))
                        .order_by(Payment.id.desc()).limit(1))
    if current and current.checkout_url:
        return current  # duplicate submission
    integration = db.scalar(select(IntegrationSetting).where(IntegrationSetting.name == "payments"))
    if integration and not integration.enabled:
        raise ExternalServiceError("Payments are temporarily disabled.")
    gateway = get_gateway()
    payment = Payment(order_id=order.id, provider=gateway.name, amount=order.total, currency=order.currency,
                      refunded_amount=Decimal("0.00"), status="pending")
    db.add(payment)
    db.flush()
    session = gateway.create_session(payment.id, order.reference, order.total, order.currency, user.email)
    payment.session_ref, payment.intent_ref, payment.checkout_url = session.session_ref, session.intent_ref, session.url
    _txn(db, payment, "session", order.total, session.session_ref)
    audit.record(db, user, "payment.create", "payment", payment.id, provider=gateway.name)
    return payment


def cancel(db: Session, user: User, payment_id: int) -> Payment:
    payment = owned(db, user, payment_id)
    order = orders.lock(db, payment.order_id)
    db.refresh(payment, with_for_update=True)
    if payment.status not in (*OPEN, "failed"):
        raise Conflict("This payment can no longer be canceled.", code="invalid_transition")
    if payment.session_ref:
        get_gateway(payment.provider).cancel_session(payment.session_ref)
    _set_status(db, payment, "canceled")
    _txn(db, payment, "cancel", payment.amount)
    if order.status == "pending_payment":
        orders.cancel_unpaid(db, order, user, "Payment canceled by customer")
    return payment


def owned(db: Session, user: User, payment_id: int) -> Payment:
    payment = db.get(Payment, payment_id)
    if payment is None or (db.get(Order, payment.order_id).user_id != user.id
                           and "payments:read" not in user.permission_codes):
        raise NotFound("Payment was not found.")
    return payment


def _find(db: Session, event: dict) -> Payment | None:
    if event.get("session_ref"):
        found = db.scalar(select(Payment).where(Payment.session_ref == event["session_ref"]))
        if found:
            return found
    if event.get("intent_ref"):
        found = db.scalar(select(Payment).where(Payment.intent_ref == event["intent_ref"]))
        if found:
            return found
    pid = event.get("payment_id")
    return db.get(Payment, int(pid)) if pid and str(pid).isdigit() else None


def process_event(db: Session, provider: str, event: dict) -> str:
    """Idempotent: the unique (provider, event_id) row is inserted in the same transaction as its effects."""
    payment = _find(db, event)
    if payment and payment.provider != provider:
        payment = None
    inserted = db.execute(
        insert(PaymentEvent).values(
            provider=provider, event_id=event["id"], event_type=event.get("raw_type", event["type"])[:80],
            payment_id=payment.id if payment else None,
            payload={k: (str(v) if isinstance(v, Decimal) else v) for k, v in event.items()})
        .on_conflict_do_nothing(constraint="uq_payment_events_event").returning(PaymentEvent.id)).first()
    if inserted is None:
        return "duplicate"
    if payment is None or event["type"] == "ignored":
        return "ignored"
    order = orders.lock(db, payment.order_id)
    db.refresh(payment, with_for_update=True)
    kind = event["type"]
    if kind == "refund":
        _reconcile_refund(db, payment, order, event)
        return "processed"
    if kind == "succeeded":
        if event.get("amount") is not None and Decimal(str(event["amount"])) != payment.amount:
            audit.record(db, None, "payment.amount_mismatch", "payment", payment.id, outcome="failure")
            return "amount_mismatch"
        payment.intent_ref = event.get("intent_ref") or payment.intent_ref
        if not _set_status(db, payment, "succeeded"):
            return "ignored"
        _txn(db, payment, "capture", payment.amount, payment.intent_ref)
        if order.status == "pending_payment":
            orders.mark_paid(db, order, payment)
        else:
            # Money arrived for a canceled or already paid order: give it back.
            db.flush()
            _refund(db, None, payment, order, payment.amount, "Payment received for an order that is not payable",
                    update_order=order.status == "canceled")
    elif kind in ("failed", "canceled", "processing"):
        if not _set_status(db, payment, kind):
            return "ignored"
        payment.failure_reason = event.get("reason")
        _txn(db, payment, {"failed": "failure", "canceled": "cancel", "processing": "session"}[kind], payment.amount)
        if kind == "failed":
            notifications.queue(db, db.get(User, order.user_id), "payment_failed", reference=order.reference)
        if kind == "canceled" and order.status == "pending_payment":
            orders.cancel_unpaid(db, order, None, "Checkout session canceled")
    return "processed"


def _apply_refund_totals(db: Session, payment: Payment, order: Order, refund: Refund, actor: User | None,
                         update_order: bool = True) -> None:
    payment.refunded_amount += refund.amount
    full = payment.refunded_amount >= payment.amount
    _set_status(db, payment, "refunded" if full else "partially_refunded")
    _txn(db, payment, "refund", refund.amount, refund.provider_ref)
    if update_order:
        target = "refunded" if full else "partially_refunded"
        if target in orders.TRANSITIONS[order.status] and not (order.status == "canceled" and not full):
            orders.set_status(db, order, target, actor, "Refund issued")
    if full and not order.shipments:
        orders.restock(db, order, actor)  # nothing left the warehouse
    notifications.queue(db, db.get(User, order.user_id), "refund_confirmation", reference=order.reference,
                        total=refund.amount, currency=payment.currency)


def refundable(db: Session, payment: Payment) -> Decimal:
    pending = db.scalar(select(func.coalesce(func.sum(Refund.amount), 0))
                        .where(Refund.payment_id == payment.id, Refund.status == "pending"))
    if payment.status not in ("succeeded", "partially_refunded"):
        return Decimal("0.00")
    return payment.amount - payment.refunded_amount - pending


def _refund(db: Session, actor: User | None, payment: Payment, order: Order, amount: Decimal, reason: str,
            return_id: int | None = None, update_order: bool = True) -> Refund:
    available = refundable(db, payment)
    if amount <= 0 or amount > available:
        raise Invalid(f"The refundable amount is {available}.", code="refund_not_eligible")
    refund = Refund(payment_id=payment.id, order_id=order.id, return_id=return_id, amount=amount, reason=reason[:255],
                    actor_id=actor.id if actor else None, status="pending")
    db.add(refund)
    db.flush()
    ref, status = get_gateway(payment.provider).refund(payment.intent_ref, amount, f"{payment.id}-{refund.id}")
    refund.provider_ref, refund.status = ref, status
    db.add(RefundTransaction(refund_id=refund.id, status=status, provider_ref=ref))
    audit.record(db, actor, "refund.create", "refund", refund.id, amount=str(amount), status=status)
    if status == "succeeded":
        _apply_refund_totals(db, payment, order, refund, actor, update_order)
    return refund


def create_refund(db: Session, actor: User, order_id: int, amount: Decimal | None, reason: str,
                  return_id: int | None = None) -> Refund:
    order = orders.lock(db, order_id)
    payment = db.scalar(select(Payment).where(
        Payment.order_id == order.id, Payment.status.in_(["succeeded", "partially_refunded"]))
        .order_by(Payment.id).limit(1).with_for_update().execution_options(populate_existing=True))
    if payment is None:
        raise Invalid("This order has no refundable payment.", code="refund_not_eligible")
    return _refund(db, actor, payment, order, amount if amount is not None else refundable(db, payment), reason,
                   return_id)


def _reconcile_refund(db: Session, payment: Payment, order: Order, event: dict) -> None:
    refund = db.scalar(select(Refund).where(Refund.provider_ref == event["refund_ref"]))
    status = event.get("refund_status") or "pending"
    if refund is None:  # refund created in the provider dashboard
        amount = Decimal(str(event["amount"] or 0))
        if amount <= 0 or amount > refundable(db, payment):
            return
        refund = Refund(payment_id=payment.id, order_id=order.id, amount=amount, reason="Created at the provider",
                        status="pending", provider_ref=event["refund_ref"])
        db.add(refund)
        db.flush()
    if refund.status != "pending" or status == "pending":
        return
    refund.status = status
    db.add(RefundTransaction(refund_id=refund.id, status=status, provider_ref=refund.provider_ref))
    if status == "succeeded":
        _apply_refund_totals(db, payment, order, refund, None)


def cancel_order(db: Session, actor: User, order_id: int, reason: str) -> Order:
    """Cancellation rules: unpaid -> release; paid and not shipped -> refund and restock."""
    order = orders.lock(db, order_id)
    if order.status == "pending_payment":
        orders.cancel_unpaid(db, order, actor, reason)
    elif order.status in ("paid", "processing", "partially_refunded") and not order.shipments:
        payment = db.scalar(select(Payment).where(Payment.order_id == order.id,
                                                  Payment.status.in_(["succeeded", "partially_refunded"])))
        orders.restock(db, order, actor)
        orders.set_status(db, order, "canceled", actor, reason)
        if payment:
            db.refresh(payment, with_for_update=True)
            remaining = refundable(db, payment)
            if remaining > 0:
                _refund(db, actor, payment, order, remaining, reason)
    else:
        raise Conflict("This order can no longer be canceled.", code="invalid_transition")
    notifications.queue(db, db.get(User, order.user_id), "order_canceled", reference=order.reference)
    return order


def sync_status(db: Session, payment: Payment) -> Payment:
    """Reconciliation for a missed webhook: ask the provider."""
    if payment.status not in OPEN or not payment.session_ref:
        return payment
    state = get_gateway(payment.provider).status(payment.session_ref)
    if state:
        process_event(db, payment.provider, {"id": f"sync-{payment.id}-{state}", "type": state,
                                             "session_ref": payment.session_ref, "intent_ref": payment.intent_ref,
                                             "amount": None})
        db.commit()
        db.refresh(payment)
    return payment


def serialize(payment: Payment) -> dict:
    return {"id": payment.id, "order_id": payment.order_id, "provider": payment.provider, "status": payment.status,
            "amount": str(payment.amount), "refunded_amount": str(payment.refunded_amount),
            "currency": payment.currency, "checkout_url": payment.checkout_url if payment.status in (*OPEN, "failed") else None,
            "failure_reason": payment.failure_reason, "created_at": payment.created_at.isoformat()}


def serialize_refund(refund: Refund) -> dict:
    return {"id": refund.id, "order_id": refund.order_id, "payment_id": refund.payment_id,
            "return_id": refund.return_id, "amount": str(refund.amount), "reason": refund.reason,
            "status": refund.status, "actor_id": refund.actor_id, "provider_ref": refund.provider_ref,
            "created_at": refund.created_at.isoformat()}
