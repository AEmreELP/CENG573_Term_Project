import hashlib
import hmac
import json
from tests.conftest import auth_headers_for


def _sign_webhook(payload_dict: dict, secret: str = "whsec_test_local_secret_12345") -> tuple[bytes, str]:
    raw = json.dumps(payload_dict).encode("utf-8")
    sig = hmac.new(secret.encode("utf-8"), raw, hashlib.sha256).hexdigest()
    return raw, sig


def test_stripe_webhook_idempotency_fulfillment_return_and_partial_full_refunds(test_env):
    client, _ = test_env
    cust_hdrs = auth_headers_for(client, "customer5@nexacommerce.local", "DemoCustomer123!")
    admin_hdrs = auth_headers_for(client, "admin.ops@nexacommerce.local", "DemoAdmin123!")

    # 1. Create order for customer5
    prod = client.get("/api/v1/products?page_size=3").json()["items"][1]
    client.post("/api/v1/cart/items", json={"product_id": prod["id"], "quantity": 2}, headers=cust_hdrs)
    addrs = client.get("/api/v1/users/me/addresses", headers=cust_hdrs).json()

    ord_res = client.post(
        "/api/v1/orders",
        json={"shipping_address_id": addrs[0]["id"], "use_shipping_for_billing": True},
        headers=cust_hdrs,
    )
    assert ord_res.status_code == 201
    order = ord_res.json()

    # 2. Initialize payment checkout session
    pay_res = client.post("/api/v1/payments/checkout", json={"order_id": order["id"]}, headers=cust_hdrs)
    assert pay_res.status_code == 201
    payment = pay_res.json()
    assert payment["status"] == "pending"

    # 3. Invalid webhook signature rejected with 400
    bad_wh = client.post(
        "/api/v1/payments/webhook",
        content=b'{"id":"evt_bad","type":"checkout.session.completed"}',
        headers={"Stripe-Signature": "invalid_sig"},
    )
    assert bad_wh.status_code == 400

    # 4. Valid signed webhook marks payment=succeeded and order=paid
    event_payload = {
        "id": "evt_live_test_9001",
        "type": "checkout.session.completed",
        "data": {
            "object": {
                "id": payment["provider_session_id"],
                "payment_intent": payment["provider_payment_intent_id"],
            }
        },
    }
    raw_bytes, valid_sig = _sign_webhook(event_payload)
    wh_res = client.post(
        "/api/v1/payments/webhook",
        content=raw_bytes,
        headers={"Stripe-Signature": valid_sig},
    )
    assert wh_res.status_code == 200
    assert wh_res.json()["duplicate"] is False

    # Replay exact same webhook -> idempotently flagged as duplicate
    wh_dup = client.post(
        "/api/v1/payments/webhook",
        content=raw_bytes,
        headers={"Stripe-Signature": valid_sig},
    )
    assert wh_dup.status_code == 200
    assert wh_dup.json()["duplicate"] is True

    # Verify order is now paid
    paid_order = client.get(f"/api/v1/orders/{order['id']}", headers=cust_hdrs).json()
    assert paid_order["status"] == "paid"

    # 5. Invalid order state jump (paid -> delivered directly) rejected with 409
    bad_jump = client.patch(
        f"/api/v1/admin/orders/{order['id']}/status",
        json={"status": "delivered"},
        headers=admin_hdrs,
    )
    assert bad_jump.status_code == 409

    # Valid progression: paid -> processing -> shipped -> delivered
    for next_st in ("processing", "shipped", "delivered"):
        st_res = client.patch(
            f"/api/v1/admin/orders/{order['id']}/status",
            json={"status": next_st, "note": f"Moving to {next_st}"},
            headers=admin_hdrs,
        )
        assert st_res.status_code == 200
        assert st_res.json()["status"] == next_st

    delivered_order = client.get(f"/api/v1/orders/{order['id']}", headers=cust_hdrs).json()
    assert delivered_order["shipment"] is not None
    assert delivered_order["shipment"]["tracking_number"].startswith("NX-")

    # 6. Customer submits return request for 1 unit
    oi_id = delivered_order["items"][0]["id"]
    ret_res = client.post(
        f"/api/v1/orders/{order['id']}/returns",
        json={
            "reason": "Returning one extra unit",
            "items": [{"order_item_id": oi_id, "quantity": 1, "reason": "Extra unit"}],
        },
        headers=cust_hdrs,
    )
    assert ret_res.status_code == 201
    ret_id = ret_res.json()["id"]

    # Admin approves return
    app_res = client.patch(
        f"/api/v1/admin/returns/{ret_id}",
        json={"status": "approved", "inspection_notes": "Item sealed, restocked."},
        headers=admin_hdrs,
    )
    assert app_res.status_code == 200

    # 7. Admin issues partial refund ($20.00), then remaining balance refund
    part_ref = client.post(
        "/api/v1/admin/refunds",
        json={
            "order_id": order["id"],
            "return_request_id": ret_id,
            "amount": "20.00",
            "reason": "Partial return refund",
        },
        headers=admin_hdrs,
    )
    assert part_ref.status_code == 201
    assert client.get(f"/api/v1/orders/{order['id']}", headers=cust_hdrs).json()["status"] == "partially_refunded"

    # Over-refund attempt rejected with 400
    over_ref = client.post(
        "/api/v1/admin/refunds",
        json={"order_id": order["id"], "amount": "999999.00", "reason": "Excessive"},
        headers=admin_hdrs,
    )
    assert over_ref.status_code == 400

    # Full remaining balance refund (amount=None defaults to exact remaining balance)
    full_ref = client.post(
        "/api/v1/admin/refunds",
        json={"order_id": order["id"], "reason": "Settle remaining balance"},
        headers=admin_hdrs,
    )
    assert full_ref.status_code == 201
    assert client.get(f"/api/v1/orders/{order['id']}", headers=cust_hdrs).json()["status"] == "refunded"
