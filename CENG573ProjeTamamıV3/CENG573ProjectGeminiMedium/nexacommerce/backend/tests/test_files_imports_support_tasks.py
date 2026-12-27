from datetime import timedelta
from app.core.security import utc_now
from app.models.commerce import Order
from app.tasks.maintenance_tasks import release_expired_order_reservations
from tests.conftest import auth_headers_for, demo_cred, ensure


def test_file_uploads_access_control_csv_import_export_and_support(test_env):
    client, _ = test_env
    cust1_hdrs = auth_headers_for(client, "customer6@nexacommerce.local", demo_cred("Customer"))
    cust2_hdrs = auth_headers_for(client, "customer7@nexacommerce.local", demo_cred("Customer"))
    admin_hdrs = auth_headers_for(client, "admin.ops@nexacommerce.local", demo_cred("Admin"))

    bad_upload = client.post(
        "/api/v1/files/upload",
        files={"file": ("payload.sh", b"#!/bin/sh\necho hi", "application/x-sh")},
        data={"purpose": "support_attachment"},
        headers=cust1_hdrs,
    )
    ensure(bad_upload.status_code == 400)

    good_upload = client.post(
        "/api/v1/files/upload",
        files={"file": ("receipt.txt", b"Order receipt attachment note", "text/plain")},
        data={"purpose": "support_attachment"},
        headers=cust1_hdrs,
    )
    ensure(good_upload.status_code == 201)
    file_id = good_upload.json()["id"]

    ensure(client.get(f"/api/v1/files/{file_id}").status_code == 401)
    ensure(client.get(f"/api/v1/files/{file_id}", headers=cust2_hdrs).status_code == 403)
    ensure(client.get(f"/api/v1/files/{file_id}", headers=cust1_hdrs).status_code == 200)
    ensure(client.get(f"/api/v1/files/{file_id}", headers=admin_hdrs).status_code == 200)

    tkt_res = client.post(
        "/api/v1/support/tickets",
        json={
            "category": "shipping_issues",
            "priority": "high",
            "subject": "Address suite number correction",
            "message": "Please update my suite number to 14C.",
            "attachment_file_id": file_id,
        },
        headers=cust1_hdrs,
    )
    ensure(tkt_res.status_code == 201)
    tkt_id = tkt_res.json()["id"]

    ensure(client.get(f"/api/v1/support/tickets/{tkt_id}", headers=cust2_hdrs).status_code == 403)

    reply_res = client.post(
        f"/api/v1/support/tickets/{tkt_id}/messages",
        json={"body": "Updated suite number on shipment manifest!"},
        headers=admin_hdrs,
    )
    ensure(reply_res.status_code == 201)
    ensure(reply_res.json()["status"] == "in_progress")
    ensure(len(reply_res.json()["messages"]) == 2)

    csv_payload = (
        "sku,name,brand,category,regular_price,discount_price,stock_quantity\n"
        "NX-CSV-101,Imported Smart Scale,PureLiving,Electronics,69.00,59.00,30\n"
        "NX-CSV-BAD,Broken Price Item,PureLiving,Electronics,-15.00,,10\n"
    ).encode("utf-8")

    imp_res = client.post(
        "/api/v1/admin/import/products",
        files={"file": ("products.csv", csv_payload, "text/csv")},
        headers=admin_hdrs,
    )
    ensure(imp_res.status_code == 200)
    summary = imp_res.json()
    ensure(summary["created_count"] == 1)
    ensure(summary["error_count"] == 1)

    csv_exp = client.get("/api/v1/admin/export/orders?format=csv", headers=admin_hdrs)
    ensure(csv_exp.status_code == 200)
    ensure("order_reference" in csv_exp.text)

    json_exp = client.get("/api/v1/admin/export/financial?format=json", headers=admin_hdrs)
    ensure(json_exp.status_code == 200)
    ensure(json_exp.json()["report_type"] == "financial")


def test_expired_order_reservation_cleanup_task(test_env):
    client, session_factory = test_env
    cust_hdrs = auth_headers_for(client, "customer8@nexacommerce.local", demo_cred("Customer"))

    prod = client.get("/api/v1/products?page_size=4").json()["items"][2]
    before_stock = prod["stock_quantity"]

    client.post("/api/v1/cart/items", json={"product_id": prod["id"], "quantity": 3}, headers=cust_hdrs)
    addrs = client.get("/api/v1/users/me/addresses", headers=cust_hdrs).json()
    ord_res = client.post(
        "/api/v1/orders",
        json={"shipping_address_id": addrs[0]["id"], "use_shipping_for_billing": True},
        headers=cust_hdrs,
    )
    ensure(ord_res.status_code == 201)
    oid = ord_res.json()["id"]
    ensure(client.get(f"/api/v1/products/{prod['id']}").json()["stock_quantity"] == before_stock - 3)

    with session_factory() as db:
        ord_row = db.query(Order).filter(Order.id == oid).first()
        ensure(ord_row is not None)
        ord_row.expires_at = utc_now() - timedelta(minutes=10)
        db.commit()
        released_count = release_expired_order_reservations(db)
        ensure(released_count >= 1)

    from app.services.catalog_service import invalidate_catalog_cache

    invalidate_catalog_cache()
    ensure(client.get(f"/api/v1/products/{prod['id']}").json()["stock_quantity"] == before_stock)
    ensure(client.get(f"/api/v1/orders/{oid}", headers=cust_hdrs).json()["status"] == "canceled")
