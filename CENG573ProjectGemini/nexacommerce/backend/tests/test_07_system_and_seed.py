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
from tests.conftest import login_headers


def test_health_readiness_seed_counts_and_maintenance_mode(
    client: TestClient, db_session: Session
) -> None:
    assert client.get("/api/v1/health").status_code == 200
    assert client.get("/api/v1/ready").status_code == 200
    assert client.get("/api/v1/public-config").status_code == 200

    summary = seed_database(db_session)
    assert summary["superadmins"] == 1
    assert summary["admins"] >= 2
    assert summary["customers"] >= 10
    assert summary["categories"] >= 5
    assert summary["products"] >= 50
    assert summary["variants"] >= 20
    assert summary["reviews"] >= 30
    assert summary["orders"] >= 20
    assert summary["payments"] >= 10
    assert summary["coupons"] >= 5
    assert summary["returns"] >= 5
    assert summary["support_tickets"] >= 10

    # Idempotency check on second seed invocation
    second = seed_database(db_session)
    assert second.get("already_seeded") == 1

    # Verify demo accounts authenticate and retrieve live data
    super_headers = login_headers(client, DEMO_SUPERADMIN_EMAIL, DEMO_SUPERADMIN_PASSWORD)
    admin_headers = login_headers(client, DEMO_ADMINS[0][2], DEMO_ADMIN_PASSWORD)
    cust_headers = login_headers(client, DEMO_CUSTOMERS[0][2], DEMO_CUSTOMER_PASSWORD)

    cat_res = client.get("/api/v1/categories")
    assert len(cat_res.json()) == 5

    prod_res = client.get("/api/v1/products", params={"page_size": 60})
    assert prod_res.json()["meta"]["total_items"] == 50

    dash_res = client.get("/api/v1/admin/dashboard", headers=admin_headers)
    assert dash_res.status_code == 200
    assert dash_res.json()["kpis"]["total_orders"] == 20

    # Enable maintenance mode -> customer mutations return 503, SuperAdmin can still disable it!
    en_maint = client.patch(
        "/api/v1/superadmin/settings",
        headers=super_headers,
        json={"settings": [{"key": "maintenance_mode", "category": "maintenance", "value_json": {"enabled": True}}]},
    )
    assert en_maint.status_code == 200

    blocked_write = client.patch(
        "/api/v1/users/me",
        headers=cust_headers,
        json={"first_name": "BlockedDuringMaint"},
    )
    assert blocked_write.status_code == 503

    dis_maint = client.patch(
        "/api/v1/superadmin/settings",
        headers=super_headers,
        json={"settings": [{"key": "maintenance_mode", "category": "maintenance", "value_json": {"enabled": False}}]},
    )
    assert dis_maint.status_code == 200
