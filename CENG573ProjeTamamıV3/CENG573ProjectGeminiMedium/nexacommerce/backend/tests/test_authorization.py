from tests.conftest import auth_headers_for, demo_cred, ensure


def test_role_boundaries_security_headers_and_privilege_escalation_prevention(test_env):
    client, _ = test_env

    # Verify hardened security headers on API responses
    health_res = client.get("/health")
    ensure(health_res.status_code == 200)
    for hdr in (
        "content-security-policy",
        "cross-origin-embedder-policy",
        "cross-origin-opener-policy",
        "cross-origin-resource-policy",
        "permissions-policy",
        "x-frame-options",
        "x-content-type-options",
    ):
        ensure(hdr in health_res.headers, f"Missing security header: {hdr}")

    ensure(client.get("/api/v1/users/me").status_code == 401)
    ensure(client.get("/api/v1/admin/dashboard").status_code == 401)
    ensure(client.get("/api/v1/superadmin/dashboard").status_code == 401)

    cust_hdrs = auth_headers_for(client, "customer1@nexacommerce.local", demo_cred("Customer"))
    admin_hdrs = auth_headers_for(client, "admin.ops@nexacommerce.local", demo_cred("Admin"))
    super_hdrs = auth_headers_for(client, "superadmin@nexacommerce.local", demo_cred("SuperAdmin"))

    ensure(client.get("/api/v1/admin/dashboard", headers=cust_hdrs).status_code == 403)
    ensure(client.get("/api/v1/superadmin/dashboard", headers=cust_hdrs).status_code == 403)

    ensure(client.get("/api/v1/admin/dashboard", headers=admin_hdrs).status_code == 200)
    ensure(client.get("/api/v1/superadmin/dashboard", headers=admin_hdrs).status_code == 403)

    esc_res = client.patch(
        "/api/v1/admin/users/1",
        json={"is_active": False},
        headers=admin_hdrs,
    )
    ensure(esc_res.status_code == 403)

    sa_dash = client.get("/api/v1/superadmin/dashboard", headers=super_hdrs)
    ensure(sa_dash.status_code == 200)

    integ_res = client.get("/api/v1/superadmin/integrations", headers=super_hdrs)
    ensure(integ_res.status_code == 200)
    for integ in integ_res.json():
        ensure("****" in integ["secret_masked"])


def test_resource_ownership_and_maintenance_mode(test_env):
    client, _ = test_env
    cust1_hdrs = auth_headers_for(client, "customer1@nexacommerce.local", demo_cred("Customer"))
    cust2_hdrs = auth_headers_for(client, "customer2@nexacommerce.local", demo_cred("Customer"))
    super_hdrs = auth_headers_for(client, "superadmin@nexacommerce.local", demo_cred("SuperAdmin"))

    c1_orders = client.get("/api/v1/orders", headers=cust1_hdrs).json()["items"]
    ensure(len(c1_orders) >= 1)
    target_order_id = c1_orders[0]["id"]

    ensure(client.get(f"/api/v1/orders/{target_order_id}", headers=cust1_hdrs).status_code == 200)
    ensure(client.get(f"/api/v1/orders/{target_order_id}", headers=cust2_hdrs).status_code == 403)
    ensure(client.get(f"/api/v1/orders/{target_order_id}/invoice", headers=cust2_hdrs).status_code == 403)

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
    ensure(on_res.status_code == 200)

    ensure(client.get("/api/v1/products", headers=cust1_hdrs).status_code == 503)
    ensure(client.get("/api/v1/products", headers=super_hdrs).status_code == 200)
    ensure(client.get("/health").status_code == 200)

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
    ensure(client.get("/api/v1/products").status_code == 200)
