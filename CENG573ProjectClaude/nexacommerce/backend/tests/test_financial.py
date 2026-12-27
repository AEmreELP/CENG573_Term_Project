"""Payments, webhooks, order states, returns and refunds."""
import hashlib
import hmac
import json
import time
from datetime import timedelta

import pytest
from sqlalchemy import func, select, update

from app.core.config import settings
from app.core.security import now
from app.models import Notification, Order, PaymentEvent
from app.services import payments
from app.tasks.worker import expire_orders
from tests.conftest import make_product, stock


def paid_order(customer, admin=None, quantity=2, deliver=False, key="paid-order-1"):
    product = make_product(sku=key.upper(), price="33.33", stock=10)
    order = customer.order(product, quantity, key=key)
    customer.pay(order["id"])
    if deliver:
        for status in ("processing", "shipped", "delivered"):
            admin.patch(f"/admin/orders/{order['id']}/status", {"status": status})
    return product, customer.get(f"/orders/{order['id']}")


def test_successful_payment(customer, db):
    product, order = paid_order(customer)
    assert order["status"] == "paid" and order["payments"][0]["status"] == "succeeded"
    assert (stock(product).on_hand, stock(product).reserved, stock(product).sold) == (8, 0, 2)
    kinds = set(db.scalars(select(Notification.kind)))
    assert {"order_confirmation", "payment_confirmation"} <= kinds
    response = customer.call("GET", f"/orders/{order['id']}/invoice", 200)
    assert response.content.startswith(b"%PDF")


def test_checkout_is_idempotent_and_failure_can_retry(customer):
    order = customer.order(make_product())
    first = customer.post("/payments/checkout", {"order_id": order["id"]})
    assert customer.post("/payments/checkout", {"order_id": order["id"]})["id"] == first["id"]
    assert customer.pay(order["id"], "failed")["status"] == "failed"
    assert customer.get(f"/orders/{order['id']}")["status"] == "pending_payment"
    assert customer.pay(order["id"])["status"] == "succeeded"


def test_cancel_payment_releases_stock(customer):
    product = make_product(stock=2)
    order = customer.order(product, 2)
    payment = customer.post("/payments/checkout", {"order_id": order["id"]})
    assert customer.post(f"/payments/{payment['id']}/cancel")["status"] == "canceled"
    assert customer.get(f"/orders/{order['id']}")["status"] == "canceled"
    assert stock(product).reserved == 0


def test_duplicate_and_out_of_order_events(customer, db):
    product, order = paid_order(customer)
    payment = order["payments"][0]
    session = db.scalar(select(PaymentEvent.payload))["session_ref"]
    event = {"id": "evt_1", "type": "succeeded", "session_ref": session, "amount": payment["amount"]}
    assert payments.process_event(db, "mock", event) == "ignored"  # already succeeded
    assert payments.process_event(db, "mock", event) == "duplicate"
    assert payments.process_event(db, "mock", {"id": "evt_2", "type": "failed", "session_ref": session}) == "ignored"
    db.commit()
    assert stock(product).sold == 2


def test_amount_mismatch_is_not_accepted(customer, db):
    order = customer.order(make_product())
    customer.post("/payments/checkout", {"order_id": order["id"]})
    from app.models import Payment
    ref = db.scalar(select(Payment.session_ref))
    result = payments.process_event(db, "mock", {"id": "e", "type": "succeeded", "session_ref": ref, "amount": "0.01"})
    db.commit()
    assert result == "amount_mismatch" and db.get(Order, order["id"]).status == "pending_payment"


def test_late_payment_on_expired_order_is_refunded(customer, db):
    product = make_product()
    order = customer.order(product)
    payment = customer.post("/payments/checkout", {"order_id": order["id"]})
    db.execute(update(Order).values(expires_at=now() - timedelta(minutes=1)))
    db.commit()
    assert expire_orders(db) == 1
    assert stock(product).reserved == 0
    result = customer.post(f"/payments/mock/{payment['id']}/complete", {"outcome": "succeeded"})
    assert result["status"] == "refunded"
    assert customer.get(f"/orders/{order['id']}")["status"] == "refunded"
    assert stock(product).on_hand == 10


def test_stripe_webhook_signature_and_processing(customer, client, monkeypatch, db):
    order = customer.order(make_product())
    payment = customer.post("/payments/checkout", {"order_id": order["id"]})
    from app.models import Payment
    row = db.get(Payment, payment["id"])
    row.provider = "stripe"
    db.commit()
    monkeypatch.setattr(settings, "STRIPE_SECRET_KEY", "sk_test_unit")
    monkeypatch.setattr(settings, "STRIPE_WEBHOOK_SECRET", "whsec_unit")
    body = json.dumps({"id": "evt_stripe", "object": "event", "type": "checkout.session.completed", "data": {"object": {
        "id": row.session_ref, "object": "checkout.session", "payment_status": "paid", "payment_intent": "pi_1",
        "amount_total": int(row.amount * 100), "metadata": {}}}}).encode()
    stamp = int(time.time())
    signature = hmac.new(b"whsec_unit", f"{stamp}.".encode() + body, hashlib.sha256).hexdigest()

    def send(header):
        return client.post("/api/v1/payments/webhook", content=body, headers={"Stripe-Signature": header})

    assert send(f"t={stamp},v1=bad").status_code == 422
    good = f"t={stamp},v1={signature}"
    assert send(good).json()["result"] == "processed"
    assert send(good).json()["result"] == "duplicate"
    db.expire_all()
    assert db.get(Order, order["id"]).status == "paid"
    assert db.scalar(select(func.count()).select_from(PaymentEvent)) == 1


def test_live_keys_are_refused(monkeypatch):
    monkeypatch.setattr(settings, "STRIPE_SECRET_KEY", "sk_live_x")
    with pytest.raises(RuntimeError):
        settings.validate_runtime()


def test_order_state_transitions(customer, admin):
    order = customer.order(make_product())
    admin.patch(f"/admin/orders/{order['id']}/status", {"status": "shipped"}, 409)
    customer.pay(order["id"])
    admin.patch(f"/admin/orders/{order['id']}/status", {"status": "delivered"}, 409)
    admin.patch(f"/admin/orders/{order['id']}/status", {"status": "processing"})
    shipped = admin.patch(f"/admin/orders/{order['id']}/status", {"status": "shipped"})
    assert shipped["shipments"][0]["tracking_number"].startswith("NX")
    customer.post(f"/orders/{order['id']}/cancel", {}, 409)


def test_cancel_paid_order_refunds_and_restocks(customer):
    product, order = paid_order(customer)
    result = customer.post(f"/orders/{order['id']}/cancel", {"reason": "Changed my mind"})
    assert result["status"] == "refunded" and result["payments"][0]["refunded_amount"] == order["total"]
    assert (stock(product).on_hand, stock(product).sold) == (10, 0)


def test_partial_and_full_refunds(customer, admin):
    _, order = paid_order(customer)
    body = {"order_id": order["id"], "reason": "Goodwill"}
    admin.post("/admin/refunds", {**body, "amount": "0.00"}, 422)
    admin.post("/admin/refunds", {**body, "amount": "9999.00"}, 422)
    admin.post("/admin/refunds", {**body, "amount": "10.00"}, 201)
    assert customer.get(f"/orders/{order['id']}")["status"] == "partially_refunded"
    rest = admin.post("/admin/refunds", body, 201)
    assert float(rest["amount"]) == float(order["total"]) - 10
    assert customer.get(f"/orders/{order['id']}")["status"] == "refunded"
    admin.post("/admin/refunds", {**body, "amount": "0.01"}, 422)


def test_return_workflow(customer, admin):
    product, order = paid_order(customer, admin, quantity=3, deliver=True)
    item = order["items"][0]
    line = float(item["line_total"])
    path = f"/orders/{order['id']}/returns"
    customer.post(path, {"reason": "Too many", "items": [{"order_item_id": item["id"], "quantity": 4}]}, 422)

    def process(quantity):
        request = customer.post(path, {"reason": "Wrong size", "items": [
            {"order_item_id": item["id"], "quantity": quantity}]}, 201)
        url = f"/admin/returns/{request['id']}/actions"
        admin.post(url, {"action": "refund"}, expect=409)
        for action in ("approve", "receive", "refund"):
            done = admin.post(url, {"action": action, "notes": "ok"})
        return float(done["refund_amount"])

    first = process(1)
    assert customer.get(f"/orders/{order['id']}")["status"] == "partially_refunded"
    second = process(2)
    assert round(first + second, 2) == line  # no penny drift, shipping not refunded
    assert stock(product).on_hand == 10


def test_rejected_return_restores_status(customer, admin):
    _, order = paid_order(customer, admin, deliver=True)
    request = customer.post(f"/orders/{order['id']}/returns", {"reason": "No reason", "items": [
        {"order_item_id": order["items"][0]["id"], "quantity": 1}]}, 201)
    admin.post(f"/admin/returns/{request['id']}/actions", {"action": "reject", "notes": "Used"})
    assert customer.get(f"/orders/{order['id']}")["status"] == "delivered"


def test_refund_does_not_rewind_fulfilment(customer, admin):
    _, order = paid_order(customer)
    url = f"/admin/orders/{order['id']}/status"
    for status in ("processing", "shipped"):
        admin.patch(url, {"status": status})
    admin.post("/admin/refunds", {"order_id": order["id"], "amount": "1.00", "reason": "Goodwill"}, 201)
    admin.patch(url, {"status": "processing"}, 409)
    admin.patch(url, {"status": "shipped"}, 409)
    assert admin.patch(url, {"status": "delivered"})["status"] == "delivered"


def test_full_refund_before_shipment_restocks(customer, admin):
    product, order = paid_order(customer)
    admin.post("/admin/refunds", {"order_id": order["id"], "reason": "Cannot fulfil"}, 201)
    assert (stock(product).on_hand, stock(product).sold) == (10, 0)
