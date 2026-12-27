"""Tests run against a real PostgreSQL database (row locks and constraints matter).

TEST_DATABASE_URL must point to a disposable database: all its tables are dropped.
"""
import os
import tempfile

os.environ.update(
    DATABASE_URL=os.getenv("TEST_DATABASE_URL", "postgresql+psycopg://nexa:nexa@localhost:5432/nexa_test"),
    REDIS_URL="redis://127.0.0.1:1/0",  # deliberately unreachable: the app must work without Redis
    UPLOAD_DIRECTORY=tempfile.mkdtemp(prefix="nexa-test-"),
    APP_ENV="test", STRIPE_SECRET_KEY="", STRIPE_WEBHOOK_SECRET="", PAYMENT_CURRENCY="USD",
)

from decimal import Decimal  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.core.db import SessionLocal, engine  # noqa: E402
from app.core.security import hash_password, now  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Base, Category, Inventory, Product, Role, User  # noqa: E402
from scripts.seed import sync_reference_data  # noqa: E402

PASSWORD = "TestPass123!"
HASH = hash_password(PASSWORD)
assert engine.url.database.endswith("_test"), "refusing to wipe a database whose name does not end in _test"


@pytest.fixture(autouse=True)
def database():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        sync_reference_data(db)
    yield


@pytest.fixture
def db():
    with SessionLocal() as session:
        yield session


@pytest.fixture
def client():
    return TestClient(app)


def make_user(email: str, role: str = "customer") -> int:
    with SessionLocal() as db:
        user = User(email=email, password_hash=HASH, first_name="Test", last_name="User", email_verified_at=now(),
                    roles=[db.scalar(select(Role).where(Role.name == role))])
        db.add(user)
        db.commit()
        return user.id


class Actor:
    """An HTTP client signed in as one user."""

    def __init__(self, email: str, role: str = "customer"):
        self.id = make_user(email, role)
        self.email = email
        self.client = TestClient(app)
        response = self.client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD},
                                    headers={"X-Client": "api"})
        assert response.status_code == 200, response.text
        self.refresh_token = response.json()["refresh_token"]
        self.client.headers["Authorization"] = f"Bearer {response.json()['access_token']}"
        self._addresses = None

    def call(self, method: str, path: str, expect: int | None = None, **kwargs):
        response = self.client.request(method, f"/api/v1{path}", **kwargs)
        if expect is not None:
            assert response.status_code == expect, f"{method} {path} -> {response.status_code} {response.text}"
        return response

    def get(self, path, expect=200, **kw):
        return self.call("GET", path, expect, **kw).json()

    def post(self, path, json=None, expect=200, **kw):
        response = self.call("POST", path, expect, json=json, **kw)
        return response.json() if response.content else None

    def patch(self, path, json=None, expect=200, **kw):
        return self.call("PATCH", path, expect, json=json, **kw).json()

    def addresses(self) -> list[int]:
        if not self._addresses:
            self._addresses = [self.post("/users/me/addresses", {
                "kind": kind, "full_name": "Test User", "line1": "1 Test Road", "city": "Town",
                "postal_code": "10000", "country": "US"}, 201)["id"] for kind in ("shipping", "billing")]
        return self._addresses

    def order(self, product_id: int, quantity: int = 1, key: str = "order-key-1", expect: int = 201, coupon=None):
        self.post("/cart/items", {"product_id": product_id, "quantity": quantity}, 201)
        if coupon:
            self.post("/cart/coupon", {"code": coupon})
        shipping, billing = self.addresses()
        return self.post("/orders", {"shipping_address_id": shipping, "billing_address_id": billing,
                                     "shipping_method": "standard", "idempotency_key": key}, expect)

    def pay(self, order_id: int, outcome: str = "succeeded") -> dict:
        payment = self.post("/payments/checkout", {"order_id": order_id})
        return self.post(f"/payments/mock/{payment['id']}/complete", {"outcome": outcome})


def make_product(sku: str = "T-1", price: str = "40.00", stock: int = 10, **extra) -> int:
    with SessionLocal() as db:
        category = db.scalar(select(Category).where(Category.slug == "books")) or Category(name="Books", slug="books")
        product = Product(sku=sku, name=extra.pop("name", f"Product {sku}"), slug=sku.lower(), price=Decimal(price),
                          status="active", categories=[category], **extra)
        db.add(product)
        db.flush()
        db.add(Inventory(product_id=product.id, on_hand=stock))
        db.commit()
        return product.id


def stock(product_id: int) -> Inventory:
    with SessionLocal() as db:
        return db.scalar(select(Inventory).where(Inventory.product_id == product_id))


@pytest.fixture
def customer():
    return Actor("customer@test.example")


@pytest.fixture
def admin():
    return Actor("admin@test.example", "admin")


@pytest.fixture
def root():
    return Actor("root@test.example", "super_admin")
