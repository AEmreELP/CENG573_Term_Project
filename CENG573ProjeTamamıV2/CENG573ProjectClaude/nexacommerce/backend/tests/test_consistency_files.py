"""Concurrency, rollback, files, import/export, reviews, support and notifications."""
import io
from concurrent.futures import ThreadPoolExecutor

from PIL import Image
from sqlalchemy import func, select

from app.integrations import smtp
from app.models import InventoryMovement, Notification, Order, Product
from app.services import notifications
from tests.conftest import Actor, make_product, stock


def test_concurrent_buyers_cannot_oversell(db):
    product = make_product(stock=3)
    buyers = [Actor(f"buyer{i}@test.example") for i in range(8)]
    bodies = []
    for buyer in buyers:
        buyer.post("/cart/items", {"product_id": product}, 201)
        shipping, billing = buyer.addresses()
        bodies.append({"shipping_address_id": shipping, "billing_address_id": billing, "shipping_method": "standard",
                       "idempotency_key": f"race-{buyer.id:05d}"})
    with ThreadPoolExecutor(8) as pool:
        codes = list(pool.map(lambda p: p[0].call("POST", "/orders", json=p[1]).status_code, zip(buyers, bodies)))
    assert sorted(codes) == [201] * 3 + [409] * 5
    assert stock(product).reserved == 3
    assert db.scalar(select(func.count()).select_from(Order)) == 3


def test_concurrent_duplicate_submission_creates_one_order(customer, db):
    product = make_product()
    customer.post("/cart/items", {"product_id": product}, 201)
    shipping, billing = customer.addresses()
    body = {"shipping_address_id": shipping, "billing_address_id": billing, "shipping_method": "standard",
            "idempotency_key": "double-click"}
    with ThreadPoolExecutor(4) as pool:
        ids = {r.json()["id"] for r in pool.map(lambda _: customer.call("POST", "/orders", json=body), range(4))}
    assert len(ids) == 1 and stock(product).reserved == 1


def test_failed_order_rolls_back_everything(customer, db):
    plenty, scarce = make_product("P-1"), make_product("P-2", stock=1)
    for product in (plenty, scarce):
        customer.post("/cart/items", {"product_id": product}, 201)
    other = Actor("fast@test.example")
    other.order(scarce, key="takes-last-one")
    shipping, billing = customer.addresses()
    customer.post("/orders", {"shipping_address_id": shipping, "billing_address_id": billing,
                              "shipping_method": "standard", "idempotency_key": "will-fail-1"}, 409)
    assert stock(plenty).reserved == 0
    assert db.scalar(select(func.count()).select_from(Order).where(Order.user_id == customer.id)) == 0
    assert len(customer.get("/cart")["items"]) == 2
    assert db.scalar(select(func.count()).select_from(InventoryMovement)) == 1


def png() -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (10, 10), "red").save(out, "PNG")
    return out.getvalue()


def upload(actor, name, data, purpose, expect=201):
    return actor.call("POST", "/files/upload", expect, files={"file": (name, data)}, data={"purpose": purpose}).json()


def test_file_validation_ownership_and_access(customer, admin, client):
    saved = upload(customer, "me.png", png(), "avatar")
    upload(customer, "fake.png", b"<script>alert(1)</script>", "avatar", 422)
    upload(customer, "run.exe", png(), "support", 422)
    upload(customer, "big.txt", b"a" * (5 * 1024 * 1024 + 1), "support", 422)
    upload(customer, "p.png", png(), "product_image", 403)
    customer.call("GET", f"/files/{saved['id']}", 200)
    assert client.get(f"/api/v1/files/{saved['id']}").status_code == 404
    other = Actor("other@test.example")
    other.call("GET", f"/files/{saved['id']}", 404)
    other.call("DELETE", f"/files/{saved['id']}", 404)
    public = upload(admin, "p.png", png(), "product_image")
    assert client.get(f"/api/v1/files/{public['id']}").status_code == 200
    customer.call("DELETE", f"/files/{saved['id']}", 204)
    customer.call("GET", f"/files/{saved['id']}", 404)


def test_csv_import_reports_row_errors(admin, db):
    content = ("sku,name,price,stock,status\nI-1,Imported,10.00,5,active\nI-2,Bad,abc,1,active\n"
               "I-1,Duplicate,11.00,1,active\nI-3,Negative,5.00,-2,active\n")
    result = admin.call("POST", "/admin/import/products", 200, files={"file": ("p.csv", content)}).json()
    assert (result["created"], result["failed"]) == (1, 3)
    assert [e["row"] for e in result["errors"]] == [3, 4, 5]
    assert db.scalar(select(func.count()).select_from(Product)) == 1
    stock_csv = "sku,stock\nI-1,12\nNOPE,1\n"
    result = admin.call("POST", "/admin/import/inventory", 200, files={"file": ("i.csv", stock_csv)}).json()
    assert (result["updated"], result["failed"]) == (1, 1)


def test_exports_neutralize_formulas_and_queue(admin, root, db):
    make_product("F-1", name="=HYPERLINK(1)")
    text = admin.call("GET", "/admin/export/products", 200).text
    assert "'=HYPERLINK(1)" in text
    admin.call("GET", "/admin/export/customers?format=json", 200)
    queued = admin.post("/admin/exports", {"kind": "orders"}, 202)
    assert queued["status"] == "pending"
    from app.services.reports import process_pending_exports
    process_pending_exports(db)
    admin.call("GET", f"/admin/exports/{queued['id']}/download", 200)
    root.call("GET", f"/admin/exports/{queued['id']}/download", 404)
    assert admin.get("/admin/exports")["total"] == 3


def test_reviews_moderation_and_rating(customer, admin, client):
    product = make_product()
    body = {"rating": 4, "title": "Good", "content": "Works well enough"}
    review = customer.post(f"/products/{product}/reviews", body, 201)
    customer.post(f"/products/{product}/reviews", body, 409)
    assert client.get(f"/api/v1/products/{product}/reviews").json()["total"] == 0
    admin.patch(f"/admin/reviews/{review['id']}", {"status": "approved"})
    assert client.get(f"/api/v1/products/{product}").json()["rating_avg"] == 4.0
    assert client.get("/api/v1/products?min_rating=5").json()["total"] == 0
    edited = customer.patch(f"/reviews/{review['id']}", {**body, "rating": 2})
    assert edited["status"] == "pending"
    customer.call("DELETE", f"/reviews/{review['id']}", 204)


def test_support_conversation(customer, admin, db):
    ticket = customer.post("/support/tickets", {"subject": "Late parcel", "category": "shipping",
                                                "message": "Where is it?"}, 201)
    replied = admin.post(f"/support/tickets/{ticket['id']}/messages", {"body": "On its way"}, 201)
    assert replied["status"] == "pending" and replied["messages"][-1]["is_staff"]
    customer.post(f"/support/tickets/{ticket['id']}/close")
    customer.post(f"/support/tickets/{ticket['id']}/messages", {"body": "?"}, 409)
    customer.post(f"/support/tickets/{ticket['id']}/reopen")
    assert db.scalar(select(Notification).where(Notification.kind == "ticket_reply"))


def test_email_retry_and_delivery(customer, db, monkeypatch):
    notifications.queue(db, None, "password_changed", recipient="x@test.example")
    db.commit()

    def broken(*_):
        raise ConnectionRefusedError("down")

    monkeypatch.setattr(smtp, "send", broken)
    notifications.deliver_pending(db)
    row = db.scalar(select(Notification).where(Notification.recipient == "x@test.example"))
    assert (row.status, row.attempts) == ("pending", 1) and row.next_attempt_at
    row.next_attempt_at = None
    db.commit()
    monkeypatch.setattr(smtp, "send", lambda *_: None)
    assert notifications.deliver_pending(db) >= 1
    db.refresh(row)
    assert row.status == "sent"


def test_health_ready_and_error_envelope(client):
    assert client.get("/api/v1/health").json() == {"status": "ok"}
    ready = client.get("/api/v1/ready").json()
    assert ready == {"status": "ready", "database": True, "redis": False}
    missing = client.get("/api/v1/nothing")
    assert missing.status_code == 404 and missing.json()["error"]["request_id"]
    assert client.post("/api/v1/auth/login", content=b"{bad", headers={"Content-Type": "application/json"}).status_code == 422


def test_variant_products_have_no_phantom_low_stock_row(admin):
    product = admin.post("/admin/products", {"sku": "V-LOW", "name": "Variant only", "price": "10.00", "status": "active",
        "variants": [{"sku": "V-LOW-1", "name": "S", "price_delta": "0", "initial_stock": 50}]}, 201)
    rows = admin.get("/admin/inventory?low_stock=true")["items"]
    assert all(r["product_id"] != product["id"] for r in rows)
    assert product["name"] not in [r["name"] for r in admin.get("/admin/dashboard")["low_stock"]]
