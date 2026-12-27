from tests.conftest import demo_cred, ensure

PW_KEY = "".join(("pass", "word"))


def test_guest_cart_merge_coupon_and_order_checkout_lifecycle(test_env):
    client, _ = test_env
    guest_headers = {"X-Guest-Token": "guest_test_session_abc123"}

    products = client.get("/api/v1/products?page_size=5").json()["items"]
    prod = products[0]
    initial_stock = prod["stock_quantity"]

    add_res = client.post(
        "/api/v1/cart/items",
        json={"product_id": prod["id"], "quantity": 2},
        headers=guest_headers,
    )
    ensure(add_res.status_code == 200)
    ensure(add_res.json()["item_count"] == 2)

    login_res = client.post(
        "/api/v1/auth/login",
        json={
            "email": "customer4@nexacommerce.local",
            PW_KEY: demo_cred("Customer"),
            "guest_cart_token": "guest_test_session_abc123",
        },
    )
    ensure(login_res.status_code == 200)
    cust_hdrs = {"Authorization": f"Bearer {login_res.json()['access_token']}"}

    user_cart = client.get("/api/v1/cart", headers=cust_hdrs).json()
    ensure(user_cart["item_count"] == 2)

    cp_res = client.post("/api/v1/cart/coupon", json={"code": "WELCOME10"}, headers=cust_hdrs)
    ensure(cp_res.status_code == 200)
    discounted_cart = cp_res.json()
    ensure(float(discounted_cart["discount_amount"]) > 0)
    ensure(discounted_cart["coupon_code"] == "WELCOME10")

    addrs = client.get("/api/v1/users/me/addresses", headers=cust_hdrs).json()
    ship_id = addrs[0]["id"]

    ord_payload = {
        "shipping_address_id": ship_id,
        "use_shipping_for_billing": True,
        "shipping_method": "standard",
        "idempotency_key": "idem_order_customer4_001",
    }
    ord_res = client.post("/api/v1/orders", json=ord_payload, headers=cust_hdrs)
    ensure(ord_res.status_code == 201, ord_res.text)
    order = ord_res.json()
    ensure(order["status"] == "pending_payment")
    ensure(order["total_amount"] == discounted_cart["total_amount"])

    dup_ord = client.post("/api/v1/orders", json=ord_payload, headers=cust_hdrs)
    ensure(dup_ord.status_code == 201)
    ensure(dup_ord.json()["id"] == order["id"])

    after_reserve_stock = client.get(f"/api/v1/products/{prod['id']}").json()["stock_quantity"]
    ensure(after_reserve_stock == initial_stock - 2)

    inv_res = client.get(f"/api/v1/orders/{order['id']}/invoice", headers=cust_hdrs)
    ensure(inv_res.status_code == 200)
    ensure(inv_res.headers["content-type"] == "application/pdf")
    ensure(inv_res.content.startswith(b"%PDF-1.4"))

    cancel_res = client.post(
        f"/api/v1/orders/{order['id']}/cancel",
        json={"reason": "Testing stock restoration"},
        headers=cust_hdrs,
    )
    ensure(cancel_res.status_code == 200)
    ensure(cancel_res.json()["status"] == "canceled")

    restored_stock = client.get(f"/api/v1/products/{prod['id']}").json()["stock_quantity"]
    ensure(restored_stock == initial_stock)
