from __future__ import annotations

import hashlib
import hmac
import json

from fastapi.testclient import TestClient

from app.core.config import settings
from app.models.iam import User
from tests.conftest import login_headers


def _create_pending_order(client: TestClient, headers: dict[str, str], product_id: int) -> dict[str, object]:
    client.post("/api/v1/cart/items", headers=headers, json={"product_id": product_id, "quantity": 2})
    addrs = client.get("/api/v1/users/me/addresses", headers=headers).json()
    ord_res = client.post(
        "/api/v1/orders",
        headers=headers,
        json={"shipping_address_id": addrs[0]["id"], "use_shipping_for_billing": True},
    )
    assert ord_res.status_code == 201
    return ord_res.json()


def test_payment_initialization_webhook_signature_and_idempotent_deduplication(
    client: TestClient,
    seeded_accounts: dict[str, User],
    sample_catalog: dict[str, object],
) -> None:
    alice_headers = login_headers(client, "alice@nexacommerce.demo", "AlicePass123!")
    book = sample_catalog["book"]
    order = _create_pending_order(client, alice_headers, book.id)  # type: ignore[attr-defined]

    # Initialize sandbox payment session in pending state
    init_res = client.post(
        "/api/v1/payments/checkout",
        headers=alice_headers,
        json={"order_id": order["id"]},
    )
    assert init_res.status_code == 201
    payment = init_res.json()
    assert payment["status"] == "pending"

    # Construct signed webhook event
    webhook_payload = {
        "id": "evt_test_unique_webhook_001",
        "type": "payment_intent.succeeded",
        "data": {
            "object": {
                "id": payment["provider_payment_intent_id"],
                "metadata": {"payment_reference": payment["payment_reference"]},
            }
        },
    }
    raw_bytes = json.dumps(webhook_payload).encode("utf-8")

    # Invalid HMAC signature must be rejected
    bad_sig = client.post(
        "/api/v1/payments/webhook",
        content=raw_bytes,
        headers={"Stripe-Signature": "sha256=deadbeef0000", "Content-Type": "application/json"},
    )
    assert bad_sig.status_code == 400

    # Valid HMAC signature processes payment & transitions order -> paid
    good_hmac = "sha256=" + hmac.new(
        settings.STRIPE_WEBHOOK_SECRET.encode("utf-8"),
        raw_bytes,
        hashlib.sha256,
    ).hexdigest()
    wh1 = client.post(
        "/api/v1/payments/webhook",
        content=raw_bytes,
        headers={"Stripe-Signature": good_hmac, "Content-Type": "application/json"},
    )
    assert wh1.status_code == 200
    assert wh1.json()["duplicate"] is False
    assert wh1.json()["payment_status"] == "succeeded"

    # Duplicate webhook delivery is handled idempotently
    wh2 = client.post(
        "/api/v1/payments/webhook",
        content=raw_bytes,
        headers={"Stripe-Signature": good_hmac, "Content-Type": "application/json"},
    )
    assert wh2.status_code == 200
    assert wh2.json()["duplicate"] is True

    # Verify order status reconciled to paid
    ord_after = client.get(f"/api/v1/orders/{order['id']}", headers=alice_headers).json()
    assert ord_after["status"] == "paid"


def test_payment_failure_and_return_partial_and_full_refund_calculations(
    client: TestClient,
    seeded_accounts: dict[str, User],
    sample_catalog: dict[str, object],
) -> None:
    alice_headers = login_headers(client, "alice@nexacommerce.demo", "AlicePass123!")
    admin_headers = login_headers(client, "admin@nexacommerce.demo", "AdminPass123!")
    book = sample_catalog["book"]

    order = _create_pending_order(client, alice_headers, book.id)  # type: ignore[attr-defined]

    # First payment attempt fails -> order remains pending_payment so customer can retry
    fail_pay = client.post(
        "/api/v1/payments/checkout",
        headers=alice_headers,
        json={"order_id": order["id"], "simulate_outcome": "failed"},
    )
    assert fail_pay.status_code == 201
    assert fail_pay.json()["status"] == "failed"

    # Second payment attempt succeeds
    ok_pay = client.post(
        "/api/v1/payments/checkout",
        headers=alice_headers,
        json={"order_id": order["id"], "simulate_outcome": "succeeded"},
    )
    assert ok_pay.status_code == 201
    payment_id = ok_pay.json()["id"]
    total_paid = ok_pay.json()["amount"]

    # Admin ships and delivers order
    assert client.patch(f"/api/v1/admin/orders/{order['id']}/status", headers=admin_headers, json={"status": "shipped"}).status_code == 200
    assert client.patch(f"/api/v1/admin/orders/{order['id']}/status", headers=admin_headers, json={"status": "delivered"}).status_code == 200

    # Customer submits return request for 1 of the 2 books -> partial refund
    ord_detail = client.get(f"/api/v1/orders/{order['id']}", headers=alice_headers).json()
    oi_id = ord_detail["items"][0]["id"]

    ret_res = client.post(
        f"/api/v1/orders/{order['id']}/returns",
        headers=alice_headers,
        json={
            "reason": "One book cover bent during transit",
            "items": [{"order_item_id": oi_id, "quantity": 1}],
        },
    )
    assert ret_res.status_code == 201
    return_id = ret_res.json()["id"]

    # Admin approves return & triggers partial refund automatically
    appr = client.patch(
        f"/api/v1/admin/returns/{return_id}",
        headers=admin_headers,
        json={"status": "approved", "restock_items": True, "issue_refund_now": True},
    )
    assert appr.status_code == 200
    assert appr.json()["status"] == "refunded"

    pay_after_partial = client.get(f"/api/v1/payments/{payment_id}", headers=alice_headers).json()
    assert pay_after_partial["status"] == "partially_refunded"

    # Over-refunding beyond remaining balance is rejected
    over_ref = client.post(
        "/api/v1/admin/refunds",
        headers=admin_headers,
        json={"payment_id": payment_id, "amount": total_paid, "reason": "Excessive refund attempt"},
    )
    assert over_ref.status_code == 400
    assert over_ref.json()["error"]["code"] == "REFUND_EXCEEDS_BALANCE"

    # Refunding remaining balance transitions payment & order to fully refunded
    rem_res = client.post(
        "/api/v1/admin/refunds",
        headers=admin_headers,
        json={"payment_id": payment_id, "reason": "Settle remaining balance"},
    )
    assert rem_res.status_code == 201

    pay_final = client.get(f"/api/v1/payments/{payment_id}", headers=alice_headers).json()
    assert pay_final["status"] == "refunded"
    ord_final = client.get(f"/api/v1/orders/{order['id']}", headers=alice_headers).json()
    assert ord_final["status"] == "refunded"
