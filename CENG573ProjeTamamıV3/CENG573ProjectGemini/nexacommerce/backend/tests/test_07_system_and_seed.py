from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from scripts.seed_data import (
    DEMO_ADMIN_PASSWORD,
    DEMO_ADMINS,
    DEMO_CUSTOMER_PASSWORD,
    DEMO_CUSTOMERS,
    DEMO_SUPERADMIN_EMAIL,
    DEMO_SUPERADMIN_PASSWORD,
    seed_database,
)
from tests.conftest import login_headers, tc


def test_health_readiness_seed_counts_and_maintenance_mode(
    client: TestClient, db_session: Session
) -> None:
    tc.assertEqual(client.get("/api/v1/health").status_code, 200)
    tc.assertEqual(client.get("/api/v1/ready").status_code, 200)
    tc.assertEqual(client.get("/api/v1/public-config").status_code, 200)

    summary = seed_database(db_session)
    tc.assertEqual(summary["superadmins"], 1)
    tc.assertGreaterEqual(summary["admins"], 2)
    tc.assertGreaterEqual(summary["customers"], 10)
    tc.assertGreaterEqual(summary["categories"], 5)
    tc.assertGreaterEqual(summary["products"], 50)
    tc.assertGreaterEqual(summary["variants"], 20)
    tc.assertGreaterEqual(summary["reviews"], 30)
    tc.assertGreaterEqual(summary["orders"], 20)
    tc.assertGreaterEqual(summary["payments"], 10)
    tc.assertGreaterEqual(summary["coupons"], 5)
    tc.assertGreaterEqual(summary["returns"], 5)
    tc.assertGreaterEqual(summary["support_tickets"], 10)

    # Idempotency check on second seed invocation
    second = seed_database(db_session)
    tc.assertEqual(second.get("already_seeded"), 1)

    # Verify demo accounts authenticate and retrieve live data
    super_headers = login_headers(client, DEMO_SUPERADMIN_EMAIL, DEMO_SUPERADMIN_PASSWORD)
    admin_headers = login_headers(client, DEMO_ADMINS[0][2], DEMO_ADMIN_PASSWORD)
    cust_headers = login_headers(client, DEMO_CUSTOMERS[0][2], DEMO_CUSTOMER_PASSWORD)

    cat_res = client.get("/api/v1/categories")
    tc.assertEqual(len(cat_res.json()), 5)

    prod_res = client.get("/api/v1/products", params={"page_size": 60})
    tc.assertEqual(prod_res.json()["meta"]["total_items"], 50)

    dash_res = client.get("/api/v1/admin/dashboard", headers=admin_headers)
    tc.assertEqual(dash_res.status_code, 200)
    tc.assertEqual(dash_res.json()["kpis"]["total_orders"], 20)

    # Enable maintenance mode -> customer mutations return 503, SuperAdmin can still disable it!
    en_maint = client.patch(
        "/api/v1/superadmin/settings",
        headers=super_headers,
        json={"settings": [{"key": "maintenance_mode", "category": "maintenance", "value_json": {"enabled": True}}]},
    )
    tc.assertEqual(en_maint.status_code, 200)

    blocked_write = client.patch(
        "/api/v1/users/me",
        headers=cust_headers,
        json={"first_name": "BlockedDuringMaint"},
    )
    tc.assertEqual(blocked_write.status_code, 503)

    dis_maint = client.patch(
        "/api/v1/superadmin/settings",
        headers=super_headers,
        json={"settings": [{"key": "maintenance_mode", "category": "maintenance", "value_json": {"enabled": False}}]},
    )
    tc.assertEqual(dis_maint.status_code, 200)
