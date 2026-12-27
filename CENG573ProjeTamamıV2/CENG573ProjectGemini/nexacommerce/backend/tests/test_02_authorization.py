from __future__ import annotations

from fastapi.testclient import TestClient

from app.models.iam import User
from tests.conftest import login_headers


def test_role_boundaries_customer_admin_superadmin(
    client: TestClient, seeded_accounts: dict[str, User]
) -> None:
    cust_headers = login_headers(client, "alice@nexacommerce.demo", "AlicePass123!")
    admin_headers = login_headers(client, "admin@nexacommerce.demo", "AdminPass123!")
    super_headers = login_headers(client, "root@nexacommerce.demo", "RootPass123!")

    # Customer cannot access admin or superadmin routes
    assert client.get("/api/v1/admin/dashboard", headers=cust_headers).status_code == 403
    assert client.get("/api/v1/superadmin/dashboard", headers=cust_headers).status_code == 403

    # Administrator can access admin routes, CANNOT access superadmin routes
    assert client.get("/api/v1/admin/dashboard", headers=admin_headers).status_code == 200
    assert client.get("/api/v1/superadmin/dashboard", headers=admin_headers).status_code == 403
    assert client.get("/api/v1/superadmin/settings", headers=admin_headers).status_code == 403

    # Administrator cannot modify superadmin account via /admin/users/{id}
    super_id = seeded_accounts["superadmin"].id
    escalate_attempt = client.patch(
        f"/api/v1/admin/users/{super_id}",
        headers=admin_headers,
        json={"is_active": False},
    )
    assert escalate_attempt.status_code == 403

    # Super Administrator has access to both admin and superadmin routes
    assert client.get("/api/v1/admin/dashboard", headers=super_headers).status_code == 200
    assert client.get("/api/v1/superadmin/dashboard", headers=super_headers).status_code == 200


def test_resource_ownership_enforcement(
    client: TestClient,
    seeded_accounts: dict[str, User],
    sample_catalog: dict[str, object],
) -> None:
    alice_headers = login_headers(client, "alice@nexacommerce.demo", "AlicePass123!")
    bob_headers = login_headers(client, "bob@nexacommerce.demo", "BobPass123!")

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
    assert t_res.status_code == 201
    ticket_id = t_res.json()["id"]

    # Bob cannot read or reply to Alice's support ticket
    assert client.get(f"/api/v1/support/tickets/{ticket_id}", headers=bob_headers).status_code == 403
    assert (
        client.post(
            f"/api/v1/support/tickets/{ticket_id}/messages",
            headers=bob_headers,
            json={"message": "Unauthorized snooping"},
        ).status_code
        == 403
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
    assert ord_res.status_code == 201
    order_id = ord_res.json()["id"]

    # Bob cannot view or cancel Alice's order
    assert client.get(f"/api/v1/orders/{order_id}", headers=bob_headers).status_code == 403
    assert client.post(f"/api/v1/orders/{order_id}/cancel", headers=bob_headers, json={"reason": "hack"}).status_code == 403


def test_dynamic_permission_enforcement_and_secret_masking(
    client: TestClient, seeded_accounts: dict[str, User]
) -> None:
    super_headers = login_headers(client, "root@nexacommerce.demo", "RootPass123!")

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
    assert role_res.status_code == 201
    role_id = role_res.json()["id"]

    staff_res = client.post(
        "/api/v1/superadmin/admins",
        headers=super_headers,
        json={
            "first_name": "auditor",
            "last_name": "Staff",
            "email": "auditor@nexacommerce.demo",
            "password": "AuditorPass123!",
            "role_name": "warehouse_auditor",
        },
    )
    assert staff_res.status_code == 201

    auditor_headers = login_headers(client, "auditor@nexacommerce.demo", "AuditorPass123!")
    assert client.get("/api/v1/admin/inventory", headers=auditor_headers).status_code == 200
    assert client.get("/api/v1/admin/coupons", headers=auditor_headers).status_code == 403

    # Grant coupons:manage dynamically -> immediately succeeds
    upd_role = client.patch(
        f"/api/v1/superadmin/roles/{role_id}",
        headers=super_headers,
        json={"permission_codes": ["inventory:read", "coupons:manage"]},
    )
    assert upd_role.status_code == 200
    assert client.get("/api/v1/admin/coupons", headers=auditor_headers).status_code == 200

    # Verify SuperAdmin settings mask secret values
    client.patch(
        "/api/v1/superadmin/settings",
        headers=super_headers,
        json={
            "settings": [
                {
                    "key": "webhook_signing_secret",
                    "category": "payment",
                    "value_json": "whsec_super_sensitive_sandbox_secret_12345",
                    "is_secret": True,
                }
            ]
        },
    )
    settings_res = client.get("/api/v1/superadmin/settings", headers=super_headers)
    assert settings_res.status_code == 200
    secret_entry = next(s for s in settings_res.json() if s["key"] == "webhook_signing_secret")
    assert "super_sensitive" not in str(secret_entry["value_json"])
    assert "..." in str(secret_entry["value_json"])
