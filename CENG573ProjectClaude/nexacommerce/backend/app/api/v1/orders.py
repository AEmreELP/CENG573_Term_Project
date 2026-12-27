"""Orders, invoices, returns and payments."""
from fastapi import APIRouter, Depends, Header, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import Page, current_user, paging
from app.core import redis
from app.core.config import settings
from app.core.db import get_db
from app.core.errors import Invalid, NotFound
from app.integrations.payments import StripeGateway
from app.models import Invoice, Order, Payment, User
from app.repositories.common import paginate
from app.schemas import common as s
from app.schemas.responses import OrderOut, PaymentOut
from app.services import orders, payments, reports, returns

router = APIRouter()


def order_detail(db: Session, order: Order) -> dict:
    db.refresh(order)
    data = orders.serialize(order)
    data["payments"] = [payments.serialize(p) for p in db.scalars(
        select(Payment).where(Payment.order_id == order.id).order_by(Payment.id))]
    return data


@router.post("/orders", status_code=201, tags=["Orders"], response_model=OrderOut)
def create(body: s.OrderCreate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    order = orders.create(db, user, body.shipping_address_id, body.billing_address_id, body.shipping_method,
                          body.idempotency_key, body.expected_total)
    db.commit()
    redis.invalidate_catalog()
    return order_detail(db, order)


@router.get("/orders", tags=["Orders"], response_model=s.PageOut[OrderOut])
def history(page: Page = Depends(paging), user: User = Depends(current_user), db: Session = Depends(get_db)):
    stmt = select(Order).where(Order.user_id == user.id).order_by(Order.id.desc())
    return paginate(db, stmt, page.page, page.size, lambda o: orders.serialize(o, detail=False))


@router.get("/orders/{order_id}", tags=["Orders"], response_model=OrderOut)
def detail(order_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return order_detail(db, orders.owned(db, user, order_id))


@router.post("/orders/{order_id}/cancel", tags=["Orders"], response_model=OrderOut)
def cancel(order_id: int, body: s.Reason | None = None, user: User = Depends(current_user),
           db: Session = Depends(get_db)):
    order = orders.owned(db, user, order_id)
    if order.user_id != user.id:
        raise NotFound("Order was not found.")
    order = payments.cancel_order(db, user, order_id, (body or s.Reason()).reason)
    db.commit()
    redis.invalidate_catalog()
    return order_detail(db, order)


@router.get("/orders/{order_id}/invoice", tags=["Orders"], response_class=Response,
            responses={200: {"content": {"application/pdf": {}}}})
def invoice(order_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    order = orders.owned(db, user, order_id)
    row = db.scalar(select(Invoice).where(Invoice.order_id == order.id))
    if not row:
        raise NotFound("No invoice exists for this order yet.")
    return Response(reports.invoice_pdf(db, order, row), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{row.number}.pdf"'})


@router.post("/orders/{order_id}/returns", status_code=201, tags=["Orders"])
def request_return(order_id: int, body: s.ReturnIn, user: User = Depends(current_user),
                   db: Session = Depends(get_db)):
    request = returns.create(db, user, order_id, body.reason, [(i.order_item_id, i.quantity) for i in body.items])
    db.commit()
    db.refresh(request)
    return returns.serialize(db, request)


@router.post("/payments/checkout", tags=["Payments"], response_model=PaymentOut)
def checkout(body: s.Checkout, user: User = Depends(current_user), db: Session = Depends(get_db)):
    payment = payments.checkout(db, user, body.order_id)
    db.commit()
    db.refresh(payment)
    return payments.serialize(payment)


@router.post("/payments/webhook", tags=["Payments"])
async def webhook(request: Request, db: Session = Depends(get_db), stripe_signature: str | None = Header(None)):
    """Stripe webhook. Authenticated by signature, not by user token."""
    if not settings.stripe_enabled or not settings.STRIPE_WEBHOOK_SECRET:
        raise Invalid("Stripe webhooks are not configured.", code="webhook_disabled")
    if not stripe_signature:
        raise Invalid("Missing signature.", code="invalid_signature")
    event = StripeGateway().parse_webhook(await request.body(), stripe_signature)
    result = payments.process_event(db, "stripe", event)
    db.commit()
    redis.wake_worker()
    return {"received": True, "result": result}


@router.get("/payments/{payment_id}", tags=["Payments"], response_model=PaymentOut)
def payment(payment_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    row = payments.owned(db, user, payment_id)
    return payments.serialize(payments.sync_status(db, row))


@router.post("/payments/{payment_id}/cancel", tags=["Payments"], response_model=PaymentOut)
def cancel_payment(payment_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    row = payments.cancel(db, user, payment_id)
    db.commit()
    return payments.serialize(row)


@router.post("/payments/mock/{payment_id}/complete", tags=["Payments"], response_model=PaymentOut)
def mock_complete(payment_id: int, body: s.MockOutcome, user: User = Depends(current_user),
                  db: Session = Depends(get_db)):
    """Mock adapter only: simulates the provider callback. Disabled for Stripe payments and in production."""
    row = payments.owned(db, user, payment_id)
    if row.provider != "mock" or settings.APP_ENV == "production" or db.get(Order, row.order_id).user_id != user.id:
        raise NotFound("Payment was not found.")
    attempt = row.status
    payments.process_event(db, "mock", {
        "id": f"mock_evt_{row.id}_{body.outcome}_{attempt}", "type": body.outcome, "session_ref": row.session_ref,
        "intent_ref": row.intent_ref, "amount": str(row.amount),
        "reason": "card_declined" if body.outcome == "failed" else None})
    db.commit()
    redis.wake_worker()
    redis.invalidate_catalog()
    db.refresh(row)
    return payments.serialize(row)
