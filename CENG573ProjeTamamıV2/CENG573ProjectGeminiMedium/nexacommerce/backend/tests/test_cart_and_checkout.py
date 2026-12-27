from tests.conftest import auth_headers_for


def test_guest_cart_merge_coupon_and_order_checkout_lifecycle(test_env):
    client, _ = test_env
    guest_headers = {"X-Guest-Token": "guest_test_session_abc123"}

    # 1. Guest adds item to cart
    products = client.get("/api/v1/products?page_size=5").json()["items"]
    prod = products[0]
    initial_stock = prod["stock_quantity"]

    add_res = client.post(
        "/api/v1/cart/items",
        json={"product_id": prod["id"], "quantity": 2},
        headers=guest_headers,
    )
    assert add_res.status_code == 200
    assert add_res.json()["item_count"] == 2

    # 2. Customer logs in with guest_cart_token -> guest cart merges into authenticated cart
    login_res = client.post(
        "/api/v1/auth/login",
        json={
            "email": "customer4@nexacommerce.local",
            "password": "DemoCustomer123!",
            "guest_cart_token": "guest_test_session_abc123",
        },
    )
    assert login_res.status_code == 200
    cust_hdrs = {"Authorization": f"Bearer {login_res.json()['access_token']}"}

    user_cart = client.get("/api/v1/cart", headers=cust_hdrs).json()
    assert user_cart["item_count"] == 2

    # 3. Apply WELCOME10 coupon
    cp_res = client.post("/api/v1/cart/coupon", json={"code": "WELCOME10"}, headers=cust_hdrs)
    assert cp_res.status_code == 200
    discounted_cart = cp_res.json()
    assert float(discounted_cart["discount_amount"]) > 0
    assert discounted_cart["coupon_code"] == "WELCOME10"

    # 4. Fetch customer saved shipping address and place order with idempotency_key
    addrs = client.get("/api/v1/users/me/addresses", headers=cust_hdrs).json()
    ship_id = addrs[0]["id"]

    ord_payload = {
        "shipping_address_id": ship_id,
        "use_shipping_for_billing": True,
        "shipping_method": "standard",
        "idempotency_key": "idem_order_customer4_001",
    }
    ord_res = client.post("/api/v1/orders", json=ord_payload, headers=cust_hdrs)
    assert ord_res.status_code == 201, ord_res.text
    order = ord_res.json()
    assert order["status"] == "pending_payment"
    assert order["total_amount"] == discounted_cart["total_amount"]

    # Duplicate submission with same idempotency_key returns exact same order without double-charging/reserving
    dup_ord = client.post("/api/v1/orders", json=ord_payload, headers=cust_hdrs)
    assert dup_ord.status_code == 201
    assert dup_ord.json()["id"] == order["id"]

    # Stock decreased by 2 due to reservation
    after_reserve_stock = client.get(f"/api/v1/products/{prod['id']}").json()["stock_quantity"]
    assert after_reserve_stock == initial_stock - 2

    # 5. Download generated PDF invoice
    inv_res = client.get(f"/api/v1/orders/{order['id']}/invoice", headers=cust_hdrs)
    assert inv_res.status_code == 200
    assert inv_res.headers["content-type"] == "application/pdf"
    assert inv_res.content.startswith(b"%PDF-1.4")

    # 6. Cancel order -> stock restored back to initial_stock
    cancel_res = client.post(
        f"/api/v1/orders/{order['id']}/cancel",
        json={"reason": "Testing stock restoration"},
        headers=cust_hdrs,
    )
    assert cancel_res.status_code == 200
    assert cancel_res.json()["status"] == "canceled"

    restored_stock = client.get(f"/api/v1/products/{prod['id']}").json()["stock_quantity"]
    assert restored_stock == initial_stock
