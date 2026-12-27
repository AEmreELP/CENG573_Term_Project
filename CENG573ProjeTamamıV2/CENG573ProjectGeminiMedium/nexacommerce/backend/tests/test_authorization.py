from tests.conftest import auth_headers_for


def test_role_boundaries_and_privilege_escalation_prevention(test_env):
    client, _ = test_env

    # Guest rejected from protected routes
    assert client.get("/api/v1/users/me").status_code == 401
    assert client.get("/api/v1/admin/dashboard").status_code == 401
    assert client.get("/api/v1/superadmin/dashboard").status_code == 401

    cust_hdrs = auth_headers_for(client, "customer1@nexacommerce.local", "DemoCustomer123!")
    admin_hdrs = auth_headers_for(client, "admin.ops@nexacommerce.local", "DemoAdmin123!")
    super_hdrs = auth_headers_for(client, "superadmin@nexacommerce.local", "DemoSuperAdmin123!")

    # Customer cannot access Admin or Superadmin
    assert client.get("/api/v1/admin/dashboard", headers=cust_hdrs).status_code == 403
    assert client.get("/api/v1/superadmin/dashboard", headers=cust_hdrs).status_code == 403

    # Admin can access Admin dashboard, but strictly blocked from Superadmin
    assert client.get("/api/v1/admin/dashboard", headers=admin_hdrs).status_code == 200
    assert client.get("/api/v1/superadmin/dashboard", headers=admin_hdrs).status_code == 403

    # Admin cannot modify Superadmin account (user_id=1)
    esc_res = client.patch(
        "/api/v1/admin/users/1",
        json={"is_active": False},
        headers=admin_hdrs,
    )
    assert esc_res.status_code == 403

    # Superadmin accesses superadmin dashboard and sees masked integration secrets
    sa_dash = client.get("/api/v1/superadmin/dashboard", headers=super_hdrs)
    assert sa_dash.status_code == 200

    integ_res = client.get("/api/v1/superadmin/integrations", headers=super_hdrs)
    assert integ_res.status_code == 200
    for integ in integ_res.json():
        assert "****" in integ["secret_masked"]


def test_resource_ownership_and_maintenance_mode(test_env):
    client, _ = test_env
    cust1_hdrs = auth_headers_for(client, "customer1@nexacommerce.local", "DemoCustomer123!")
    cust2_hdrs = auth_headers_for(client, "customer2@nexacommerce.local", "DemoCustomer123!")
    super_hdrs = auth_headers_for(client, "superadmin@nexacommerce.local", "DemoSuperAdmin123!")

    # Customer 1 owns order #1; Customer 2 must receive 403
    c1_orders = client.get("/api/v1/orders", headers=cust1_hdrs).json()["items"]
    assert len(c1_orders) >= 1
    target_order_id = c1_orders[0]["id"]

    assert client.get(f"/api/v1/orders/{target_order_id}", headers=cust1_hdrs).status_code == 200
    assert client.get(f"/api/v1/orders/{target_order_id}", headers=cust2_hdrs).status_code == 403
    assert client.get(f"/api/v1/orders/{target_order_id}/invoice", headers=cust2_hdrs).status_code == 403

    # Enable maintenance mode via Super Admin
    on_res = client.patch(
        "/api/v1/superadmin/settings",
        json={
            "settings": [
                {
                    "key": "maintenance_mode",
                    "category": "maintenance",
                    "value_json": {"enabled": True},
                }
            ]
        },
        headers=super_hdrs,
    )
    assert on_res.status_code == 200

    # Customer storefront call returns 503 during maintenance, while Super Admin still passes
    assert client.get("/api/v1/products", headers=cust1_hdrs).status_code == 503
    assert client.get("/api/v1/products", headers=super_hdrs).status_code == 200
    assert client.get("/health").status_code == 200

    # Turn maintenance mode back off
    client.patch(
        "/api/v1/superadmin/settings",
        json={
            "settings": [
                {
                    "key": "maintenance_mode",
                    "category": "maintenance",
                    "value_json": {"enabled": False},
                }
            ]
        },
        headers=super_hdrs,
    )
    assert client.get("/api/v1/products").status_code == 200
