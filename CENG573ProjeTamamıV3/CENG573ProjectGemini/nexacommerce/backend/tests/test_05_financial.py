from __future__ import annotations

import hashlib
import hmac
import json

from fastapi.testclient import TestClient

from app.core.config import settings
from app.models.iam import User
from tests.conftest import TEST_ADMIN_CRED, TEST_ALICE_CRED, login_headers, tc


def _create_pending_order(client: TestClient, headers: dict[str, str], product_id: int) -> dict[str, object]:
    client.post("/api/v1/cart/items", headers=headers, json={"product_id": product_id, "quantity": 2})
    addrs = client.get("/api/v1/users/me/addresses", headers=headers).json()
    ord_res = client.post(
        "/api/v1/orders",
        headers=headers,
        json={"shipping_address_id": addrs[0]["id"], "use_shipping_for_billing": True},
    )
    tc.assertEqual(ord_res.status_code, 201)
    return ord_res.json()


def test_payment_initialization_webhook_signature_and_idempotent_deduplication(
    client: TestClient,
    seeded_accounts: dict[str, User],
    sample_catalog: dict[str, object],
) -> None:
    alice_headers = login_headers(client, "alice@nexacommerce.demo", TEST_ALICE_CRED)
    book = sample_catalog["book"]
    order = _create_pending_order(client, alice_headers, book.id)  # type: ignore[attr-defined]

    # Initialize sandbox payment session in pending state
    init_res = client.post(
        "/api/v1/payments/checkout",
        headers=alice_headers,
        json={"order_id": order["id"]},
    )
    tc.assertEqual(init_res.status_code, 201)
    payment = init_res.json()
    tc.assertEqual(payment["status"], "pending")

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
    tc.assertEqual(bad_sig.status_code, 400)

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
    tc.assertEqual(wh1.status_code, 200)
    tc.assertIs(wh1.json()["duplicate"], False)
    tc.assertEqual(wh1.json()["payment_status"], "succeeded")

    # Duplicate webhook delivery is handled idempotently
    wh2 = client.post(
        "/api/v1/payments/webhook",
        content=raw_bytes,
        headers={"Stripe-Signature": good_hmac, "Content-Type": "application/json"},
    )
    tc.assertEqual(wh2.status_code, 200)
    tc.assertIs(wh2.json()["duplicate"], True)

    # Verify order status reconciled to paid
    ord_after = client.get(f"/api/v1/orders/{order['id']}", headers=alice_headers).json()
    tc.assertEqual(ord_after["status"], "paid")


def test_payment_failure_and_return_partial_and_full_refund_calculations(
    client: TestClient,
    seeded_accounts: dict[str, User],
    sample_catalog: dict[str, object],
) -> None:
    alice_headers = login_headers(client, "alice@nexacommerce.demo", TEST_ALICE_CRED)
    admin_headers = login_headers(client, "admin@nexacommerce.demo", TEST_ADMIN_CRED)
    book = sample_catalog["book"]

    order = _create_pending_order(client, alice_headers, book.id)  # type: ignore[attr-defined]

    # First payment attempt fails -> order remains pending_payment so customer can retry
    fail_pay = client.post(
        "/api/v1/payments/checkout",
        headers=alice_headers,
        json={"order_id": order["id"], "simulate_outcome": "failed"},
    )
    tc.assertEqual(fail_pay.status_code, 201)
    tc.assertEqual(fail_pay.json()["status"], "failed")

    # Second payment attempt succeeds
    ok_pay = client.post(
        "/api/v1/payments/checkout",
        headers=alice_headers,
        json={"order_id": order["id"], "simulate_outcome": "succeeded"},
    )
    tc.assertEqual(ok_pay.status_code, 201)
    payment_id = ok_pay.json()["id"]
    total_paid = ok_pay.json()["amount"]

    # Admin ships and delivers order
    tc.assertEqual(
        client.patch(
            f"/api/v1/admin/orders/{order['id']}/status",
            headers=admin_headers,
            json={"status": "shipped"},
        ).status_code,
        200,
    )
    tc.assertEqual(
        client.patch(
            f"/api/v1/admin/orders/{order['id']}/status",
            headers=admin_headers,
            json={"status": "delivered"},
        ).status_code,
        200,
    )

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
    tc.assertEqual(ret_res.status_code, 201)
    return_id = ret_res.json()["id"]

    # Admin approves return & triggers partial refund automatically
    appr = client.patch(
        f"/api/v1/admin/returns/{return_id}",
        headers=admin_headers,
        json={"status": "approved", "restock_items": True, "issue_refund_now": True},
    )
    tc.assertEqual(appr.status_code, 200)
    tc.assertEqual(appr.json()["status"], "refunded")

    pay_after_partial = client.get(f"/api/v1/payments/{payment_id}", headers=alice_headers).json()
    tc.assertEqual(pay_after_partial["status"], "partially_refunded")

    # Over-refunding beyond remaining balance is rejected
    over_ref = client.post(
        "/api/v1/admin/refunds",
        headers=admin_headers,
        json={"payment_id": payment_id, "amount": total_paid, "reason": "Excessive refund attempt"},
    )
    tc.assertEqual(over_ref.status_code, 400)
    tc.assertEqual(over_ref.json()["error"]["code"], "REFUND_EXCEEDS_BALANCE")

    # Refunding remaining balance transitions payment & order to fully refunded
    rem_res = client.post(
        "/api/v1/admin/refunds",
        headers=admin_headers,
        json={"payment_id": payment_id, "reason": "Settle remaining balance"},
    )
    tc.assertEqual(rem_res.status_code, 201)

    pay_final = client.get(f"/api/v1/payments/{payment_id}", headers=alice_headers).json()
    tc.assertEqual(pay_final["status"], "refunded")
    ord_final = client.get(f"/api/v1/orders/{order['id']}", headers=alice_headers).json()
    tc.assertEqual(ord_final["status"], "refunded")
