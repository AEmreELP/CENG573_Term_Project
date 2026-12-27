from __future__ import annotations

import io
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy.orm import Session

from app.models.catalog import Inventory
from app.models.iam import User
from app.models.orders import Order
from app.tasks.maintenance_tasks import release_expired_order_reservations
from tests.conftest import (
    TEST_ADMIN_CRED,
    TEST_ALICE_CRED,
    TEST_BOB_CRED,
    login_headers,
    tc,
)


def _make_png_bytes() -> bytes:
    buf = io.BytesIO()
    img = Image.new("RGB", (64, 64), color=(79, 70, 229))
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_inventory_reservation_concurrency_conflict_and_expiration_release(
    client: TestClient,
    db_session: Session,
    seeded_accounts: dict[str, User],
    sample_catalog: dict[str, object],
) -> None:
    alice_headers = login_headers(client, "alice@nexacommerce.demo", TEST_ALICE_CRED)
    bob_headers = login_headers(client, "bob@nexacommerce.demo", TEST_BOB_CRED)
    book = sample_catalog["book"]
    inv_book: Inventory = sample_catalog["inv_book"]  # type: ignore[assignment]
    tc.assertEqual(inv_book.available_stock, 8)

    # Both Alice and Bob put 6 units in their carts while 8 are available
    tc.assertEqual(
        client.post(
            "/api/v1/cart/items",
            headers=alice_headers,
            json={"product_id": book.id, "quantity": 6},  # type: ignore[attr-defined]
        ).status_code,
        201,
    )
    tc.assertEqual(
        client.post(
            "/api/v1/cart/items",
            headers=bob_headers,
            json={"product_id": book.id, "quantity": 6},  # type: ignore[attr-defined]
        ).status_code,
        201,
    )

    alice_addr = client.get("/api/v1/users/me/addresses", headers=alice_headers).json()[0]["id"]
    bob_addr = client.get("/api/v1/users/me/addresses", headers=bob_headers).json()[0]["id"]

    # Alice checks out first -> reserves 6 units (available drops 8 -> 2, reserved 0 -> 6)
    ord_alice = client.post(
        "/api/v1/orders",
        headers=alice_headers,
        json={"shipping_address_id": alice_addr, "use_shipping_for_billing": True},
    )
    tc.assertEqual(ord_alice.status_code, 201)
    db_session.refresh(inv_book)
    tc.assertEqual(inv_book.available_stock, 2)
    tc.assertEqual(inv_book.reserved_stock, 6)

    # Bob concurrently attempts to check out 6 units -> conflict 409, zero negative stock, transaction rolled back cleanly!
    ord_bob = client.post(
        "/api/v1/orders",
        headers=bob_headers,
        json={"shipping_address_id": bob_addr, "use_shipping_for_billing": True},
    )
    tc.assertEqual(ord_bob.status_code, 409)
    tc.assertEqual(ord_bob.json()["error"]["code"], "INVENTORY_CONFLICT")
    db_session.refresh(inv_book)
    tc.assertEqual(inv_book.available_stock, 2)
    tc.assertEqual(inv_book.reserved_stock, 6)

    # Simulate reservation TTL expiration on Alice's unpaid order -> background task restores stock to 8
    alice_order_row = db_session.get(Order, ord_alice.json()["id"])
    tc.assertIsNotNone(alice_order_row)
    if alice_order_row is not None:
        alice_order_row.reservation_expires_at = datetime.now(timezone.utc) - timedelta(minutes=2)
    db_session.commit()

    released_count = release_expired_order_reservations(db_session)
    tc.assertEqual(released_count, 1)
    db_session.refresh(inv_book)
    tc.assertEqual(inv_book.available_stock, 8)
    tc.assertEqual(inv_book.reserved_stock, 0)


def test_invalid_order_state_transition_and_duplicate_sku_rollback(
    client: TestClient,
    seeded_accounts: dict[str, User],
    sample_catalog: dict[str, object],
) -> None:
    alice_headers = login_headers(client, "alice@nexacommerce.demo", TEST_ALICE_CRED)
    admin_headers = login_headers(client, "admin@nexacommerce.demo", TEST_ADMIN_CRED)
    book = sample_catalog["book"]

    client.post("/api/v1/cart/items", headers=alice_headers, json={"product_id": book.id, "quantity": 1})  # type: ignore[attr-defined]
    addr_id = client.get("/api/v1/users/me/addresses", headers=alice_headers).json()[0]["id"]
    ord_res = client.post("/api/v1/orders", headers=alice_headers, json={"shipping_address_id": addr_id})
    order_id = ord_res.json()["id"]

    # Cannot jump directly from pending_payment -> delivered
    bad_jump = client.patch(
        f"/api/v1/admin/orders/{order_id}/status",
        headers=admin_headers,
        json={"status": "delivered"},
    )
    tc.assertEqual(bad_jump.status_code, 422)
    tc.assertEqual(bad_jump.json()["error"]["code"], "INVALID_STATE_TRANSITION")

    # Duplicate SKU product creation rejected with 409 Conflict
    dup_sku = client.post(
        "/api/v1/admin/products",
        headers=admin_headers,
        json={
            "sku": "TST-BOK-01",
            "name": "Duplicate SKU Product",
            "short_description": "Should fail",
            "detailed_description": "Should fail with conflict error.",
            "brand": "NexaTech",
            "regular_price": "40.00",
        },
    )
    tc.assertEqual(dup_sku.status_code, 409)


def test_file_upload_validation_ownership_and_csv_import_export(
    client: TestClient,
    seeded_accounts: dict[str, User],
    sample_catalog: dict[str, object],
) -> None:
    alice_headers = login_headers(client, "alice@nexacommerce.demo", TEST_ALICE_CRED)
    bob_headers = login_headers(client, "bob@nexacommerce.demo", TEST_BOB_CRED)
    admin_headers = login_headers(client, "admin@nexacommerce.demo", TEST_ADMIN_CRED)

    # 1. Reject executable / disallowed file upload (.exe / .sh)
    bad_file = client.post(
        "/api/v1/files/upload",
        headers=alice_headers,
        files={"file": ("malware.exe", b"MZ-fake-binary", "application/octet-stream")},
        data={"purpose": "support_attachment"},
    )
    tc.assertEqual(bad_file.status_code, 400)
    tc.assertEqual(bad_file.json()["error"]["code"], "INVALID_FILE_TYPE")

    # 2. Reject corrupt image masquerading as .png
    corrupt_img = client.post(
        "/api/v1/files/upload",
        headers=alice_headers,
        files={"file": ("broken.png", b"not-a-real-png-header", "image/png")},
        data={"purpose": "profile_image"},
    )
    tc.assertEqual(corrupt_img.status_code, 400)
    tc.assertEqual(corrupt_img.json()["error"]["code"], "CORRUPT_IMAGE")

    # 3. Valid private profile image upload & ownership enforcement
    png_bytes = _make_png_bytes()
    priv_up = client.post(
        "/api/v1/files/upload",
        headers=alice_headers,
        files={"file": ("avatar.png", png_bytes, "image/png")},
        data={"purpose": "profile_image"},
    )
    tc.assertEqual(priv_up.status_code, 201)
    priv_id = priv_up.json()["id"]
    tc.assertEqual(priv_up.json()["visibility"], "private")

    # Owner (Alice) and Staff (Admin) can retrieve private file; unauthenticated & Bob get 403
    tc.assertEqual(client.get(f"/api/v1/files/{priv_id}").status_code, 403)
    tc.assertEqual(client.get(f"/api/v1/files/{priv_id}", headers=bob_headers).status_code, 403)
    tc.assertEqual(client.get(f"/api/v1/files/{priv_id}", headers=alice_headers).status_code, 200)
    tc.assertEqual(client.get(f"/api/v1/files/{priv_id}", headers=admin_headers).status_code, 200)

    # 4. Public product image uploaded by admin is accessible without authentication
    pub_up = client.post(
        "/api/v1/files/upload",
        headers=admin_headers,
        files={"file": ("product_hero.png", png_bytes, "image/png")},
        data={"purpose": "product_image"},
    )
    tc.assertEqual(pub_up.status_code, 201)
    pub_id = pub_up.json()["id"]
    tc.assertEqual(pub_up.json()["visibility"], "public")
    tc.assertEqual(client.get(f"/api/v1/files/{pub_id}").status_code, 200)

    # 5. CSV Product Import with row-level error reporting + CSV/JSON Exports
    csv_content = (
        "sku,name,brand,category,regular_price,discount_price,stock\n"
        "IMP-001,Imported Wireless Charger,VoltEdge,Electronics,49.00,39.00,30\n"
        "IMP-BAD,Invalid Negative Price Item,VoltEdge,Electronics,-15.00,,10\n"
    ).encode("utf-8")
    imp_res = client.post(
        "/api/v1/admin/import/products",
        headers=admin_headers,
        files={"file": ("import.csv", csv_content, "text/csv")},
    )
    tc.assertEqual(imp_res.status_code, 200)
    imp_body = imp_res.json()
    tc.assertEqual(imp_body["created_count"], 1)
    tc.assertEqual(imp_body["error_count"], 1)
    tc.assertEqual(imp_body["row_errors"][0]["row"], 3)

    exp_prod = client.get("/api/v1/admin/export/products", headers=admin_headers)
    tc.assertEqual(exp_prod.status_code, 200)
    tc.assertIn("IMP-001", exp_prod.text)

    exp_json = client.get("/api/v1/admin/export/sales-json", headers=admin_headers)
    tc.assertEqual(exp_json.status_code, 200)
    tc.assertIn("summary", exp_json.json())
