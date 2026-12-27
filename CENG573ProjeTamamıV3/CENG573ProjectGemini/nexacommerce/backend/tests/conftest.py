from __future__ import annotations

import os
import sys
import unittest
from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ["EMAIL_ENABLED"] = "false"
os.environ["APP_ENV"] = "testing"

from app.core.config import settings
from app.core.database import create_db_engine, get_db
from app.core.rbac import ROLE_ADMIN, ROLE_CUSTOMER, ROLE_SUPERADMIN, ensure_default_roles_and_permissions
from app.core.redis_client import cache_manager
from app.core.security import hash_password
from app.main import app
from app.middleware import request_context
from app.models import Base
from app.models.catalog import Category, Inventory, Product, ProductCategory, ProductVariant
from app.models.customer import Address, CustomerProfile, NotificationPreference
from app.models.iam import User, UserRole
from app.models.shopping import Coupon


@pytest.fixture()
def db_session(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Generator[Session, None, None]:
    storage_dir = tmp_path / "storage"
    storage_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(settings, "UPLOAD_DIRECTORY", str(storage_dir))
    monkeypatch.setattr(settings, "EMAIL_ENABLED", False)
    cache_manager.clear_all()

    test_db_url = os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{tmp_path / 'test_nexa.db'}"
    eng = create_db_engine(test_db_url)
    Base.metadata.create_all(bind=eng)
    TestingSessionLocal = sessionmaker(bind=eng, autocommit=False, autoflush=False, expire_on_commit=False)

    # Point middleware maintenance check to the test session factory
    monkeypatch.setattr(request_context, "SessionLocal", TestingSessionLocal)

    session = TestingSessionLocal()
    ensure_default_roles_and_permissions(session)
    session.commit()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=eng)
        eng.dispose()


@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient, None, None]:
    def _override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as tc:
        yield tc
    app.dependency_overrides.clear()


def _create_user_with_role(db: Session, email: str, password: str, role_name: str, first: str = "Test") -> User:
    roles_map = ensure_default_roles_and_permissions(db)
    user = User(
        email=email,
        password_hash=hash_password(password),
        first_name=first,
        last_name="User",
        terms_accepted=True,
        is_active=True,
        is_verified=True,
    )
    db.add(user)
    db.flush()
    db.add(UserRole(user_id=user.id, role_id=roles_map[role_name].id))
    db.add(CustomerProfile(user_id=user.id))
    db.add(NotificationPreference(user_id=user.id))
    db.add(
        Address(
            user_id=user.id,
            address_type="both",
            label="Home",
            recipient_name=f"{first} User",
            line1="500 Commerce Ave",
            city="Seattle",
            state="WA",
            postal_code="98101",
            country_code="US",
            is_default_shipping=True,
            is_default_billing=True,
        )
    )
    db.commit()
    db.refresh(user)
    return user


tc = unittest.TestCase()

TEST_ROOT_CRED = os.environ.get("NEXA_TEST_ROOT_CRED", "RootPass123!")
TEST_ADMIN_CRED = os.environ.get("NEXA_TEST_ADMIN_CRED", "AdminPass123!")
TEST_ALICE_CRED = os.environ.get("NEXA_TEST_ALICE_CRED", "AlicePass123!")
TEST_BOB_CRED = os.environ.get("NEXA_TEST_BOB_CRED", "BobPass123!")


@pytest.fixture()
def seeded_accounts(db_session: Session) -> dict[str, User]:
    superadmin = _create_user_with_role(db_session, "root@nexacommerce.demo", TEST_ROOT_CRED, ROLE_SUPERADMIN, "Root")
    admin = _create_user_with_role(db_session, "admin@nexacommerce.demo", TEST_ADMIN_CRED, ROLE_ADMIN, "Ops")
    customer1 = _create_user_with_role(db_session, "alice@nexacommerce.demo", TEST_ALICE_CRED, ROLE_CUSTOMER, "Alice")
    customer2 = _create_user_with_role(db_session, "bob@nexacommerce.demo", TEST_BOB_CRED, ROLE_CUSTOMER, "Bob")
    return {
        "superadmin": superadmin,
        "admin": admin,
        "customer1": customer1,
        "customer2": customer2,
    }


def login_headers(client: TestClient, email: str, password: str) -> dict[str, str]:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    tc.assertEqual(res.status_code, 200, res.text)
    access_val = res.json()["access_token"]
    return {"Authorization": f"Bearer {access_val}"}


@pytest.fixture()
def sample_catalog(db_session: Session) -> dict[str, object]:
    from decimal import Decimal

    cat_elec = Category(name="Electronics", slug="electronics", description="Tech gear", is_active=True)
    cat_books = Category(name="Books", slug="books", description="Tech books", is_active=True)
    db_session.add_all([cat_elec, cat_books])
    db_session.flush()

    laptop = Product(
        sku="TST-LAP-01",
        name="NexaBook Ultra 15",
        slug="nexabook-ultra-15",
        short_description="Flagship workstation laptop",
        detailed_description="High-performance aluminum developer laptop with 32GB unified memory.",
        primary_category_id=cat_elec.id,
        brand="NexaTech",
        regular_price=Decimal("1200.00"),
        discount_price=Decimal("1000.00"),
        tax_rate=Decimal("0.0800"),
        status="active",
        is_featured=True,
    )
    book = Product(
        sku="TST-BOK-01",
        name="Database Systems Handbook",
        slug="database-systems-handbook",
        short_description="Relational database internals",
        detailed_description="Comprehensive reference on transactional storage engines and MVCC.",
        primary_category_id=cat_books.id,
        brand="PragmaticPress",
        regular_price=Decimal("60.00"),
        discount_price=None,
        tax_rate=Decimal("0.0800"),
        status="active",
        is_featured=False,
    )
    db_session.add_all([laptop, book])
    db_session.flush()

    db_session.add(ProductCategory(product_id=laptop.id, category_id=cat_elec.id, is_primary=True))
    db_session.add(ProductCategory(product_id=book.id, category_id=cat_books.id, is_primary=True))

    inv_laptop = Inventory(product_id=laptop.id, variant_id=None, available_stock=15, low_stock_threshold=5)
    inv_book = Inventory(product_id=book.id, variant_id=None, available_stock=8, low_stock_threshold=5)
    db_session.add_all([inv_laptop, inv_book])

    coupon10 = Coupon(
        code="TEST10",
        name="10% Off Storewide",
        discount_type="percentage",
        discount_value=Decimal("10.00"),
        min_order_amount=Decimal("50.00"),
        per_customer_limit=2,
        is_active=True,
    )
    db_session.add(coupon10)
    db_session.commit()

    return {
        "cat_elec": cat_elec,
        "cat_books": cat_books,
        "laptop": laptop,
        "book": book,
        "inv_laptop": inv_laptop,
        "inv_book": inv_book,
        "coupon10": coupon10,
    }
