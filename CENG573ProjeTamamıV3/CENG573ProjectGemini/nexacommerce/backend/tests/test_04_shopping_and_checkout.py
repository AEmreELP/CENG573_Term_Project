from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.iam import User
from app.models.shopping import Coupon
from tests.conftest import TEST_ALICE_CRED, login_headers, tc

GUEST_CART_ID = os.environ.get("NEXA_TEST_GUEST_CART_ID", "gst_test_migration_token_001")


def test_guest_cart_and_migration_on_login(
    client: TestClient,
    seeded_accounts: dict[str, User],
    sample_catalog: dict[str, object],
) -> None:
    book = sample_catalog["book"]
    guest_headers = {"X-Guest-Cart-Token": GUEST_CART_ID}

    add_res = client.post(
        "/api/v1/cart/items",
        headers=guest_headers,
        json={"product_id": book.id, "quantity": 2},  # type: ignore[attr-defined]
    )
    tc.assertEqual(add_res.status_code, 201)
    tc.assertEqual(add_res.json()["item_count"], 2)
    tc.assertEqual(add_res.json()["subtotal"], "120.00")

    # Log in passing guest_cart_token -> items automatically merge into Alice's user cart
    login_res = client.post(
        "/api/v1/auth/login",
        json={
            "email": "alice@nexacommerce.demo",
            "password": TEST_ALICE_CRED,
            "guest_cart_token": GUEST_CART_ID,
        },
    )
    tc.assertEqual(login_res.status_code, 200)
    alice_headers = {"Authorization": f"Bearer {login_res.json()['access_token']}"}

    user_cart = client.get("/api/v1/cart", headers=alice_headers)
    tc.assertEqual(user_cart.status_code, 200)
    tc.assertEqual(user_cart.json()["item_count"], 2)
    tc.assertEqual(user_cart.json()["items"][0]["sku"], "TST-BOK-01")


def test_cart_updates_coupons_authoritative_totals_checkout_invoice_and_review(
    client: TestClient,
    db_session: Session,
    seeded_accounts: dict[str, User],
    sample_catalog: dict[str, object],
) -> None:
    alice_headers = login_headers(client, "alice@nexacommerce.demo", TEST_ALICE_CRED)
    laptop = sample_catalog["laptop"]
    book = sample_catalog["book"]

    # Create an expired coupon and verify rejection
    expired = Coupon(
        code="OLD50",
        name="Expired 50",
        discount_type="fixed_amount",
        discount_value=Decimal("50.00"),
        min_order_amount=Decimal("20.00"),
        expires_at=datetime.now(timezone.utc) - timedelta(days=1),
        is_active=True,
    )
    db_session.add(expired)
    db_session.commit()

    # Add 1 laptop ($1000.00) and 2 books ($120.00) -> subtotal $1120.00
    c1 = client.post("/api/v1/cart/items", headers=alice_headers, json={"product_id": laptop.id, "quantity": 1})  # type: ignore[attr-defined]
    tc.assertEqual(c1.status_code, 201)
    c2 = client.post("/api/v1/cart/items", headers=alice_headers, json={"product_id": book.id, "quantity": 2})  # type: ignore[attr-defined]
    tc.assertEqual(c2.status_code, 201)
    book_item_id = next(i["id"] for i in c2.json()["items"] if i["sku"] == "TST-BOK-01")

    # Update book quantity from 2 -> 1 -> subtotal becomes $1060.00
    upd = client.patch(f"/api/v1/cart/items/{book_item_id}", headers=alice_headers, json={"quantity": 1})
    tc.assertEqual(upd.status_code, 200)
    tc.assertEqual(upd.json()["subtotal"], "1060.00")

    # Expired coupon rejected
    exp_apply = client.post("/api/v1/cart/coupon", headers=alice_headers, json={"code": "OLD50"})
    tc.assertEqual(exp_apply.status_code, 400)
    tc.assertEqual(exp_apply.json()["error"]["code"], "COUPON_EXPIRED")

    # Valid 10% coupon applied -> discount $106.00, discounted subtotal $954.00, 8% tax = $76.32, free standard shipping ($0.00) -> total $1030.32
    ok_apply = client.post("/api/v1/cart/coupon", headers=alice_headers, json={"code": "TEST10"})
    tc.assertEqual(ok_apply.status_code, 200)
    cart_body = ok_apply.json()
    tc.assertEqual(cart_body["discount_amount"], "106.00")
    tc.assertEqual(cart_body["tax_amount"], "76.32")
    tc.assertEqual(cart_body["shipping_amount"], "0.00")
    tc.assertEqual(cart_body["total_amount"], "1030.32")

    # Express shipping adds $24.99 -> total $1055.31
    ship_res = client.patch("/api/v1/cart/shipping", headers=alice_headers, json={"shipping_method": "express"})
    tc.assertEqual(ship_res.status_code, 200)
    tc.assertEqual(ship_res.json()["shipping_amount"], "24.99")
    tc.assertEqual(ship_res.json()["total_amount"], "1055.31")

    # Checkout order creation with idempotency key
    addrs = client.get("/api/v1/users/me/addresses", headers=alice_headers).json()
    order_payload = {
        "shipping_address_id": addrs[0]["id"],
        "use_shipping_for_billing": True,
        "shipping_method": "express",
        "idempotency_key": "idem-order-key-101",
    }
    ord1 = client.post("/api/v1/orders", headers=alice_headers, json=order_payload)
    tc.assertEqual(ord1.status_code, 201, ord1.text)
    order_data = ord1.json()
    tc.assertEqual(order_data["total_amount"], "1055.31")
    tc.assertEqual(order_data["status"], "pending_payment")

    # Duplicate checkout with same idempotency key returns identical order without double deduction
    ord2 = client.post("/api/v1/orders", headers=alice_headers, json=order_payload)
    tc.assertEqual(ord2.status_code, 201)
    tc.assertEqual(ord2.json()["id"], order_data["id"])

    # Complete sandbox payment
    pay = client.post(
        "/api/v1/payments/checkout",
        headers=alice_headers,
        json={"order_id": order_data["id"], "simulate_outcome": "succeeded"},
    )
    tc.assertEqual(pay.status_code, 201)
    tc.assertEqual(pay.json()["status"], "succeeded")

    # Download generated PDF invoice
    inv_res = client.get(f"/api/v1/orders/{order_data['id']}/invoice", headers=alice_headers)
    tc.assertEqual(inv_res.status_code, 200)
    tc.assertEqual(inv_res.headers["content-type"], "application/pdf")
    tc.assertTrue(inv_res.content.startswith(b"%PDF"))

    # Submit product review -> automatically flagged as verified purchase!
    rev_res = client.post(
        f"/api/v1/products/{laptop.id}/reviews",  # type: ignore[attr-defined]
        headers=alice_headers,
        json={"rating": 5, "title": "Phenomenal workstation", "content": "Fastest laptop I have ever owned."},
    )
    tc.assertEqual(rev_res.status_code, 201)
    tc.assertIs(rev_res.json()["is_verified_purchase"], True)
