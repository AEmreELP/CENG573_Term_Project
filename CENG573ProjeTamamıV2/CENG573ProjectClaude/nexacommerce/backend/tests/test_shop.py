"""Catalog, cart, coupons and checkout totals."""
from datetime import timedelta
from decimal import Decimal

from app.core.security import now
from app.models import Coupon
from tests.conftest import make_product, stock


def add_coupon(db, **kw):
    values = {"code": "TEN", "kind": "percent", "value": Decimal("10"), "product_ids": [], "category_ids": []}
    db.add(Coupon(**{**values, **kw}))
    db.commit()


def test_product_create_update_delete(admin, client):
    product = admin.post("/admin/products", {"sku": "A-1", "name": "Alpha Lamp", "price": "20.00", "status": "active",
                                             "initial_stock": 4}, 201)
    assert product["slug"] == "alpha-lamp" and product["stock"] == 4
    admin.post("/admin/products", {"sku": "A-1", "name": "Again", "price": "1.00"}, 409)
    updated = admin.patch(f"/admin/products/{product['id']}", {"price": "30.00", "discount_price": "25.00"})
    assert updated["price"] == "25.00"
    admin.patch(f"/admin/products/{product['id']}", {"discount_price": "99.00"}, 422)
    admin.call("DELETE", f"/admin/products/{product['id']}", 204)
    assert client.get(f"/api/v1/products/{product['id']}").status_code == 404


def test_search_filter_sort_paginate(client, admin):
    make_product("S-1", "10.00", name="Blue Kettle", brand="Orbit")
    make_product("S-2", "30.00", name="Red Kettle", brand="Nexa", discount_price=Decimal("20.00"))
    make_product("S-3", "50.00", name="Desk", brand="Nexa", stock=0)

    def names(query):
        return [p["name"] for p in client.get(f"/api/v1/products{query}").json()["items"]]

    assert set(names("?q=kettle")) == {"Blue Kettle", "Red Kettle"}
    assert names("?q=kettle&brand=Nexa") == ["Red Kettle"]
    assert names("?sort=price_asc") == ["Blue Kettle", "Red Kettle", "Desk"]
    assert names("?min_price=15&max_price=25") == ["Red Kettle"]
    assert names("?in_stock=false") == ["Desk"]
    assert names("?discounted=true") == ["Red Kettle"]
    assert names("?category=books&sort=price_desc")[0] == "Desk"
    page = client.get("/api/v1/products/search?page_size=2&page=2").json()
    assert (page["total"], page["pages"], len(page["items"])) == (3, 2, 1)
    assert names("?q=S-1") == [] and [p["sku"] for p in admin.get("/products?q=S-1")["items"]] == ["S-1"]
    assert names("?q=%25") == []  # wildcard characters are literal
    assert client.get("/api/v1/products?page_size=1000").status_code == 422
    assert client.get("/api/v1/products?sort=evil").status_code == 422


def test_guest_cart_merges_on_login(client, customer):
    product = make_product()
    added = client.post("/api/v1/cart/items", json={"product_id": product, "quantity": 2})
    token = added.headers["X-Cart-Token"]
    assert client.get("/api/v1/cart").json()["items"] == []  # no token, no cart
    client.post("/api/v1/auth/login", json={"email": customer.email, "password": "TestPass123!"},
                headers={"X-Cart-Token": token})
    assert customer.get("/cart")["items"][0]["quantity"] == 2


def test_cart_updates_and_stock_limit(customer):
    product = make_product(stock=3)
    cart = customer.post("/cart/items", {"product_id": product, "quantity": 2}, 201)
    item = cart["items"][0]["id"]
    customer.post("/cart/items", {"product_id": product, "quantity": 2}, 409)
    assert customer.patch(f"/cart/items/{item}", {"quantity": 3})["items"][0]["quantity"] == 3
    customer.patch(f"/cart/items/{item}", {"quantity": 4}, 409)
    customer.patch(f"/cart/items/{item}", {"quantity": 0}, 422)
    assert customer.call("DELETE", f"/cart/items/{item}", 200).json()["total"] == "0.00"


def test_totals_with_coupon_tax_and_shipping(customer, db):
    add_coupon(db)
    product = make_product(price="33.33")
    customer.post("/cart/items", {"product_id": product, "quantity": 2}, 201)
    cart = customer.post("/cart/coupon", {"code": "ten"})
    # 66.66 - 6.67 = 59.99; tax 20% = 12.00; shipping 5.00
    assert (cart["subtotal"], cart["discount"], cart["tax"], cart["shipping"], cart["total"]) == (
        "66.66", "6.67", "12.00", "5.00", "76.99")
    free = customer.post("/cart/items", {"product_id": product, "quantity": 2}, 201)
    assert free["shipping"] == "0.00"
    assert customer.call("DELETE", "/cart/coupon", 200).json()["discount"] == "0.00"


def test_coupon_rules(customer, db):
    add_coupon(db, code="OLD", expires_at=now() - timedelta(minutes=1))
    add_coupon(db, code="SOON", starts_at=now() + timedelta(days=1))
    add_coupon(db, code="BIG", min_order_amount=Decimal("500"))
    add_coupon(db, code="CAP", value=Decimal("90"), max_discount_amount=Decimal("5"))
    add_coupon(db, code="OTHER", product_ids=[999999])
    add_coupon(db, code="ONCE", per_customer_limit=1)
    product = make_product()
    customer.post("/cart/items", {"product_id": product}, 201)
    for code in ("OLD", "SOON", "BIG", "OTHER"):
        customer.post("/cart/coupon", {"code": code}, 422)
    customer.post("/cart/coupon", {"code": "NOPE"}, 404)
    assert customer.post("/cart/coupon", {"code": "CAP"})["discount"] == "5.00"
    customer.call("DELETE", f"/cart/items/{customer.get('/cart')['items'][0]['id']}", 200)
    customer.order(product, key="first-order", coupon="ONCE")
    customer.post("/cart/items", {"product_id": product}, 201)
    customer.post("/cart/coupon", {"code": "ONCE"}, 422)


def test_checkout_creates_snapshot_and_reserves(customer, admin):
    product = make_product(stock=5)
    order = customer.order(product, 2)
    assert order["status"] == "pending_payment" and order["total"] == "101.00"
    assert (stock(product).on_hand, stock(product).reserved) == (5, 2)
    assert customer.get("/cart")["items"] == []
    admin.patch(f"/admin/products/{product}", {"price": "99.00"})
    assert customer.get(f"/orders/{order['id']}")["items"][0]["unit_price"] == "40.00"


def test_checkout_errors_and_duplicates(customer):
    product = make_product()
    shipping, billing = customer.addresses()
    body = {"shipping_address_id": shipping, "billing_address_id": billing, "shipping_method": "standard",
            "idempotency_key": "same-key-123"}
    customer.post("/orders", body, 422)  # empty cart
    customer.post("/cart/items", {"product_id": product}, 201)
    customer.post("/orders", {**body, "shipping_address_id": billing}, 422)
    customer.post("/orders", {**body, "shipping_method": "teleport"}, 422)
    customer.post("/orders", {**body, "expected_total": "1.00"}, 409)
    first = customer.post("/orders", body, 201)
    assert customer.post("/orders", body, 201)["id"] == first["id"]
    assert stock(product).reserved == 1
