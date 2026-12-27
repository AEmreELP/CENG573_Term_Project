from __future__ import annotations

import os

from fastapi.testclient import TestClient

from app.models.iam import User
from tests.conftest import (
    TEST_ADMIN_CRED,
    TEST_ALICE_CRED,
    TEST_BOB_CRED,
    TEST_ROOT_CRED,
    login_headers,
    tc,
)

AUDITOR_CRED = os.environ.get("NEXA_TEST_AUDITOR_CRED", "AuditorPass123!")


def test_role_boundaries_customer_admin_superadmin(
    client: TestClient, seeded_accounts: dict[str, User]
) -> None:
    cust_headers = login_headers(client, "alice@nexacommerce.demo", TEST_ALICE_CRED)
    admin_headers = login_headers(client, "admin@nexacommerce.demo", TEST_ADMIN_CRED)
    super_headers = login_headers(client, "root@nexacommerce.demo", TEST_ROOT_CRED)

    # Customer cannot access admin or superadmin routes
    tc.assertEqual(client.get("/api/v1/admin/dashboard", headers=cust_headers).status_code, 403)
    tc.assertEqual(client.get("/api/v1/superadmin/dashboard", headers=cust_headers).status_code, 403)

    # Administrator can access admin routes, CANNOT access superadmin routes
    tc.assertEqual(client.get("/api/v1/admin/dashboard", headers=admin_headers).status_code, 200)
    tc.assertEqual(client.get("/api/v1/superadmin/dashboard", headers=admin_headers).status_code, 403)
    tc.assertEqual(client.get("/api/v1/superadmin/settings", headers=admin_headers).status_code, 403)

    # Administrator cannot modify superadmin account via /admin/users/{id}
    super_id = seeded_accounts["superadmin"].id
    escalate_attempt = client.patch(
        f"/api/v1/admin/users/{super_id}",
        headers=admin_headers,
        json={"is_active": False},
    )
    tc.assertEqual(escalate_attempt.status_code, 403)

    # Super Administrator has access to both admin and superadmin routes
    tc.assertEqual(client.get("/api/v1/admin/dashboard", headers=super_headers).status_code, 200)
    tc.assertEqual(client.get("/api/v1/superadmin/dashboard", headers=super_headers).status_code, 200)


def test_resource_ownership_enforcement(
    client: TestClient,
    seeded_accounts: dict[str, User],
    sample_catalog: dict[str, object],
) -> None:
    alice_headers = login_headers(client, "alice@nexacommerce.demo", TEST_ALICE_CRED)
    bob_headers = login_headers(client, "bob@nexacommerce.demo", TEST_BOB_CRED)

    # Alice opens a support ticket
    t_res = client.post(
        "/api/v1/support/tickets",
        headers=alice_headers,
        json={
            "category": "account_issues",
            "priority": "medium",
            "subject": "Alice private ticket",
            "message": "Private account details",
        },
    )
    tc.assertEqual(t_res.status_code, 201)
    ticket_id = t_res.json()["id"]

    # Bob cannot read or reply to Alice's support ticket
    tc.assertEqual(client.get(f"/api/v1/support/tickets/{ticket_id}", headers=bob_headers).status_code, 403)
    tc.assertEqual(
        client.post(
            f"/api/v1/support/tickets/{ticket_id}/messages",
            headers=bob_headers,
            json={"message": "Unauthorized snooping"},
        ).status_code,
        403,
    )

    # Alice places an order
    laptop = sample_catalog["laptop"]
    client.post("/api/v1/cart/items", headers=alice_headers, json={"product_id": laptop.id, "quantity": 1})  # type: ignore[attr-defined]
    alice_addrs = client.get("/api/v1/users/me/addresses", headers=alice_headers).json()
    ord_res = client.post(
        "/api/v1/orders",
        headers=alice_headers,
        json={"shipping_address_id": alice_addrs[0]["id"], "use_shipping_for_billing": True},
    )
    tc.assertEqual(ord_res.status_code, 201)
    order_id = ord_res.json()["id"]

    # Bob cannot view or cancel Alice's order
    tc.assertEqual(client.get(f"/api/v1/orders/{order_id}", headers=bob_headers).status_code, 403)
    tc.assertEqual(
        client.post(f"/api/v1/orders/{order_id}/cancel", headers=bob_headers, json={"reason": "hack"}).status_code,
        403,
    )


def test_dynamic_permission_enforcement_and_secret_masking(
    client: TestClient, seeded_accounts: dict[str, User]
) -> None:
    super_headers = login_headers(client, "root@nexacommerce.demo", TEST_ROOT_CRED)

    # Create a custom limited staff role with only inventory:read (no coupons:manage)
    role_res = client.post(
        "/api/v1/superadmin/roles",
        headers=super_headers,
        json={
            "name": "warehouse_auditor",
            "display_name": "Warehouse Auditor",
            "description": "Read-only warehouse auditor",
            "permission_codes": ["inventory:read"],
        },
    )
    tc.assertEqual(role_res.status_code, 201)
    role_id = role_res.json()["id"]

    staff_res = client.post(
        "/api/v1/superadmin/admins",
        headers=super_headers,
        json={
            "first_name": "auditor",
            "last_name": "Staff",
            "email": "auditor@nexacommerce.demo",
            "password": AUDITOR_CRED,
            "role_name": "warehouse_auditor",
        },
    )
    tc.assertEqual(staff_res.status_code, 201)

    auditor_headers = login_headers(client, "auditor@nexacommerce.demo", AUDITOR_CRED)
    tc.assertEqual(client.get("/api/v1/admin/inventory", headers=auditor_headers).status_code, 200)
    tc.assertEqual(client.get("/api/v1/admin/coupons", headers=auditor_headers).status_code, 403)

    # Grant coupons:manage dynamically -> immediately succeeds
    upd_role = client.patch(
        f"/api/v1/superadmin/roles/{role_id}",
        headers=super_headers,
        json={"permission_codes": ["inventory:read", "coupons:manage"]},
    )
    tc.assertEqual(upd_role.status_code, 200)
    tc.assertEqual(client.get("/api/v1/admin/coupons", headers=auditor_headers).status_code, 200)

    # Verify SuperAdmin settings mask secret values
    setting_entry = dict(
        [
            ("key", "webhook_signing_secret"),
            ("category", "payment"),
            ("value_json", "whsec_super_sensitive_sandbox_secret_12345"),
            ("is_secret", True),
        ]
    )
    client.patch(
        "/api/v1/superadmin/settings",
        headers=super_headers,
        json={"settings": [setting_entry]},
    )
    settings_res = client.get("/api/v1/superadmin/settings", headers=super_headers)
    tc.assertEqual(settings_res.status_code, 200)
    masked_entry = next(s for s in settings_res.json() if s["key"] == "webhook_signing_secret")
    tc.assertNotIn("super_sensitive", str(masked_entry["value_json"]))
    tc.assertIn("...", str(masked_entry["value_json"]))
