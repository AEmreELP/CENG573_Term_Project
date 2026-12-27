import hashlib
import hmac
import json
from app.core.config import get_settings
from tests.conftest import auth_headers_for, demo_cred, ensure, webhook_test_key


def _sign_webhook(payload_dict: dict) -> tuple[bytes, str]:
    signing_key = webhook_test_key()
    raw = json.dumps(payload_dict).encode("utf-8")
    sig = hmac.new(signing_key.encode("utf-8"), raw, hashlib.sha256).hexdigest()
    return raw, sig


def test_stripe_webhook_idempotency_environment_guards_return_and_refunds(test_env, monkeypatch):
    client, _ = test_env
    cust_hdrs = auth_headers_for(client, "customer5@nexacommerce.local", demo_cred("Customer"))
    admin_hdrs = auth_headers_for(client, "admin.ops@nexacommerce.local", demo_cred("Admin"))

    prod = client.get("/api/v1/products?page_size=3").json()["items"][1]
    client.post("/api/v1/cart/items", json={"product_id": prod["id"], "quantity": 2}, headers=cust_hdrs)
    addrs = client.get("/api/v1/users/me/addresses", headers=cust_hdrs).json()

    ord_res = client.post(
        "/api/v1/orders",
        json={"shipping_address_id": addrs[0]["id"], "use_shipping_for_billing": True},
        headers=cust_hdrs,
    )
    ensure(ord_res.status_code == 201)
    order = ord_res.json()

    pay_res = client.post("/api/v1/payments/checkout", json={"order_id": order["id"]}, headers=cust_hdrs)
    ensure(pay_res.status_code == 201)
    payment = pay_res.json()
    ensure(payment["status"] == "pending")

    # Verify interactive sandbox confirm is strictly blocked (403) when APP_ENV == "production"
    monkeypatch.setenv("APP_ENV", "production")
    get_settings.cache_clear()
    blocked_confirm = client.post(f"/api/v1/payments/{payment['id']}/confirm", headers=cust_hdrs)
    ensure(blocked_confirm.status_code == 403)
    monkeypatch.setenv("APP_ENV", "testing")
    get_settings.cache_clear()

    bad_wh = client.post(
        "/api/v1/payments/webhook",
        content=b'{"id":"evt_bad","type":"checkout.session.completed"}',
        headers={"Stripe-Signature": "invalid_sig"},
    )
    ensure(bad_wh.status_code == 400)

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
    ensure(wh_res.status_code == 200)
    ensure(wh_res.json()["duplicate"] is False)

    wh_dup = client.post(
        "/api/v1/payments/webhook",
        content=raw_bytes,
        headers={"Stripe-Signature": valid_sig},
    )
    ensure(wh_dup.status_code == 200)
    ensure(wh_dup.json()["duplicate"] is True)

    paid_order = client.get(f"/api/v1/orders/{order['id']}", headers=cust_hdrs).json()
    ensure(paid_order["status"] == "paid")

    bad_jump = client.patch(
        f"/api/v1/admin/orders/{order['id']}/status",
        json={"status": "delivered"},
        headers=admin_hdrs,
    )
    ensure(bad_jump.status_code == 409)

    for next_st in ("processing", "shipped", "delivered"):
        st_res = client.patch(
            f"/api/v1/admin/orders/{order['id']}/status",
            json={"status": next_st, "note": f"Moving to {next_st}"},
            headers=admin_hdrs,
        )
        ensure(st_res.status_code == 200)
        ensure(st_res.json()["status"] == next_st)

    delivered_order = client.get(f"/api/v1/orders/{order['id']}", headers=cust_hdrs).json()
    ensure(delivered_order["shipment"] is not None)
    ensure(delivered_order["shipment"]["tracking_number"].startswith("NX-"))

    oi_id = delivered_order["items"][0]["id"]
    ret_res = client.post(
        f"/api/v1/orders/{order['id']}/returns",
        json={
            "reason": "Returning one extra unit",
            "items": [{"order_item_id": oi_id, "quantity": 1, "reason": "Extra unit"}],
        },
        headers=cust_hdrs,
    )
    ensure(ret_res.status_code == 201)
    ret_id = ret_res.json()["id"]

    app_res = client.patch(
        f"/api/v1/admin/returns/{ret_id}",
        json={"status": "approved", "inspection_notes": "Item sealed, restocked."},
        headers=admin_hdrs,
    )
    ensure(app_res.status_code == 200)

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
    ensure(part_ref.status_code == 201)
    ensure(client.get(f"/api/v1/orders/{order['id']}", headers=cust_hdrs).json()["status"] == "partially_refunded")

    over_ref = client.post(
        "/api/v1/admin/refunds",
        json={"order_id": order["id"], "amount": "999999.00", "reason": "Excessive"},
        headers=admin_hdrs,
    )
    ensure(over_ref.status_code == 400)

    full_ref = client.post(
        "/api/v1/admin/refunds",
        json={"order_id": order["id"], "reason": "Settle remaining balance"},
        headers=admin_hdrs,
    )
    ensure(full_ref.status_code == 201)
    ensure(client.get(f"/api/v1/orders/{order['id']}", headers=cust_hdrs).json()["status"] == "refunded")
