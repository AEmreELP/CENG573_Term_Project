"""Deterministic synthetic demo data. Run: python -m scripts.seed

Roles, permissions, settings and integrations are always synchronized. Demo data is only created on an
empty database, goes through the same service layer as real requests, and is refused in production.
"""
import os
import random
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

from PIL import Image, ImageDraw
from sqlalchemy import select, text, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import SessionLocal
from app.core.security import hash_password, now
from app.models import (Address, ApplicationSetting, AuditLog, Category, Coupon, CustomerProfile, IntegrationSetting,
                        Notification, NotificationPreference, Order, Permission, Product, ProductReview, Promotion,
                        Role, SupportMessage, SupportTicket, UploadedFile, User)
from app.permissions import ALL_PERMISSIONS, ROLES
from app.services import app_settings, cart, catalog, orders, payments, returns

# Demonstration only. These are public and must never be used outside a local environment.
DEMO_PASSWORD = os.getenv("DEMO_PASSWORD", "DemoPass123!")
CATEGORIES = {
    "Electronics": ["Wireless Headphones", "Bluetooth Speaker", "Mechanical Keyboard", "USB-C Hub", "Webcam",
                    "Smart Watch", "Power Bank", "Desk Monitor", "Wireless Mouse", "E-Reader"],
    "Clothing": ["Cotton T-Shirt", "Denim Jacket", "Wool Sweater", "Running Socks", "Rain Coat",
                 "Linen Shirt", "Fleece Hoodie", "Chino Trousers", "Winter Scarf", "Canvas Cap"],
    "Home Accessories": ["Ceramic Vase", "Scented Candle", "Throw Blanket", "Desk Lamp", "Wall Clock",
                         "Coffee Mug Set", "Cushion Cover", "Photo Frame", "Storage Basket", "Cutting Board"],
    "Books": ["Database Design Primer", "Secure Web Basics", "The Quiet Harbor", "Modern Cooking", "Atlas of Stars",
              "Gardening Year", "Practical Python", "City Sketches", "History of Maps", "Mindful Work"],
    "Sports Equipment": ["Yoga Mat", "Resistance Bands", "Football", "Tennis Racket", "Water Bottle",
                         "Jump Rope", "Dumbbell Pair", "Cycling Helmet", "Camping Lantern", "Hiking Poles"],
}
BRANDS = ["Nexa", "Orbit", "Kestrel", "Lumen", "Fjord"]
COLORS = ["#4f46e5", "#0f766e", "#b45309", "#be123c", "#0369a1"]


def sync_reference_data(db: Session) -> None:
    permissions = {p.code: p for p in db.scalars(select(Permission))}
    for code, description in ALL_PERMISSIONS.items():
        if code not in permissions:
            permissions[code] = Permission(code=code, description=description)
            db.add(permissions[code])
    for name, (description, codes) in ROLES.items():
        role = db.scalar(select(Role).where(Role.name == name))
        if not role:
            db.add(Role(name=name, description=description, is_system=True,
                        permissions=[permissions[c] for c in sorted(codes)]))
        elif name == "super_admin":
            role.permissions = list(permissions.values())
    for key, value in app_settings.DEFAULTS.items():
        if not db.scalar(select(ApplicationSetting).where(ApplicationSetting.key == key)):
            db.add(ApplicationSetting(key=key, value=value))
    for name in ("payments", "smtp", "shipping"):
        if not db.scalar(select(IntegrationSetting).where(IntegrationSetting.name == name)):
            db.add(IntegrationSetting(name=name, config={}))
    db.commit()


def product_image(db: Session, owner: User, number: int, variant: int, label: str) -> dict:
    relative = f"public/product_image/seed-{number}-{variant}.png"
    path = Path(settings.UPLOAD_DIRECTORY) / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    image = Image.new("RGB", (600, 600), COLORS[(number + variant) % len(COLORS)])
    draw = ImageDraw.Draw(image)
    draw.ellipse((150, 110, 450, 410), fill="#f8fafc")
    draw.text((300, 500), label, fill="white", anchor="mm", font_size=36)
    image.save(path)
    row = db.scalar(select(UploadedFile).where(UploadedFile.storage_path == relative))
    if not row:
        row = UploadedFile(owner_id=owner.id, purpose="product_image", original_name=path.name, storage_path=relative,
                           content_type="image/png", size=path.stat().st_size, is_public=True)
        db.add(row)
        db.flush()
    return {"url": f"/api/v1/files/{row.id}", "file_id": row.id, "alt_text": label}


def make_user(db: Session, password_hash: str, email: str, first: str, last: str, role: Role) -> User:
    user = User(email=email, password_hash=password_hash, first_name=first, last_name=last, roles=[role],
                email_verified_at=now(), terms_accepted_at=now())
    db.add(user)
    db.flush()
    db.add_all([CustomerProfile(user_id=user.id), NotificationPreference(user_id=user.id)])
    return user


def seed_demo(db: Session) -> None:
    if settings.APP_ENV == "production":
        raise SystemExit("Demo data is disabled in production.")
    if db.scalar(select(User.id).limit(1)):
        print("Users already exist; demo data was not recreated.")
        return
    rng = random.Random(42)  # nosec B311 - deterministic demo data, not security-sensitive
    password_hash = hash_password(DEMO_PASSWORD)
    roles = {r.name: r for r in db.scalars(select(Role))}
    root = make_user(db, password_hash, "superadmin@nexacommerce.example", "Sam", "Root", roles["super_admin"])
    admins = [make_user(db, password_hash, f"admin{i}@nexacommerce.example", name, "Admin", roles["admin"])
              for i, name in enumerate(("Ada", "Alan"), 1)]
    first_names = ["Deniz", "Mira", "Jonas", "Lea", "Omar", "Nina", "Kai", "Ivy", "Noah", "Sara"]
    customers, addresses = [], {}
    for i, first in enumerate(first_names, 1):
        user = make_user(db, password_hash, f"customer{i}@nexacommerce.example", first, "Demo", roles["customer"])
        rows = [Address(user_id=user.id, kind=kind, full_name=f"{first} Demo", line1=f"{i} Example Street",
                        city="Sampleville", postal_code=f"{10000 + i}", country="US", is_default=True)
                for kind in ("shipping", "billing")]
        db.add_all(rows)
        db.flush()
        customers.append(user)
        addresses[user.id] = [r.id for r in rows]

    products: list[Product] = []
    number = 0
    for category_name, names in CATEGORIES.items():
        category = Category(name=category_name, slug=catalog.slugify(category_name),
                            description=f"Synthetic {category_name.lower()} catalog.")
        db.add(category)
        db.flush()
        for name in names:
            number += 1
            price = Decimal(rng.randint(8, 180)) + Decimal("0.99")
            data = {"sku": f"NX-{number:04d}", "name": name, "brand": rng.choice(BRANDS), "price": price,
                    "short_description": f"{name} for everyday use.",
                    "description": f"{name} is a synthetic demonstration product in {category_name}.",
                    "status": "active", "is_featured": number % 7 == 0, "currency": settings.PAYMENT_CURRENCY,
                    "category_ids": [category.id], "attributes": {"Warranty": "2 years", "Origin": "Demo"},
                    "images": [product_image(db, root, number, v, name) for v in (0, 1)],
                    "initial_stock": 3 if number % 17 == 0 else rng.randint(20, 80)}
            if number % 5 == 0:
                data["discount_price"] = (price * Decimal("0.8")).quantize(Decimal("0.01"))
            if category_name == "Clothing" and number <= 17:  # 7 products x 3 sizes = 21 variants
                data["variants"] = [{"sku": f"NX-{number:04d}-{s}", "name": s, "price_delta": Decimal(d),
                                     "initial_stock": 25} for s, d in (("S", 0), ("M", 0), ("L", 2))]
                data["initial_stock"] = 0
            products.append(catalog.save_product(db, admins[0], data))

    db.add_all([
        Coupon(code="WELCOME10", kind="percent", value=Decimal("10"), per_customer_limit=1,
               min_order_amount=Decimal("20"), product_ids=[], category_ids=[]),
        Coupon(code="SAVE5", kind="fixed", value=Decimal("5"), min_order_amount=Decimal("30"), product_ids=[],
               category_ids=[]),
        Coupon(code="BOOKS15", kind="percent", value=Decimal("15"), max_discount_amount=Decimal("25"), product_ids=[],
               category_ids=[db.scalar(select(Category.id).where(Category.slug == "books"))]),
        Coupon(code="EXPIRED20", kind="percent", value=Decimal("20"), expires_at=now() - timedelta(days=1),
               product_ids=[], category_ids=[]),
        Coupon(code="LIMITED50", kind="fixed", value=Decimal("50"), usage_limit=3, min_order_amount=Decimal("150"),
               product_ids=[], category_ids=[]),
        Promotion(name="Sports season", percent=Decimal("5"),
                  category_id=db.scalar(select(Category.id).where(Category.slug == "sports-equipment"))),
    ])
    db.commit()

    simple = [p for p in products if not p.variants and p.sales_count == 0 and int(p.sku[3:]) % 17]
    made: list[Order] = []
    for n in range(22):
        user = customers[n % 10]
        basket, _ = cart.get_or_create(db, user, None)
        for product in rng.sample(simple, rng.randint(1, 3)):
            cart.add_item(db, basket, product.id, None, rng.randint(1, 2))
        db.flush()
        order = orders.create(db, user, *addresses[user.id], "standard", f"seed-order-{n:03d}")
        db.commit()
        if n >= 20:  # two orders stay unpaid
            made.append(order)
            continue
        payment = payments.checkout(db, user, order.id)
        db.commit()
        payments.process_event(db, "mock", {"id": f"seed-evt-{n}", "type": "succeeded",
                                            "session_ref": payment.session_ref, "intent_ref": payment.intent_ref,
                                            "amount": str(payment.amount)})
        db.commit()
        db.refresh(order)
        if n < 14:
            for status in ("processing", "shipped", "delivered"):
                orders.fulfil(db, order, status, admins[1])
        elif n < 16:
            orders.fulfil(db, order, "processing", admins[1])
        elif n == 16:
            payments.cancel_order(db, admins[0], order.id, "Customer changed their mind")
        db.commit()
        made.append(order)

    for n in range(6):  # return requests in several stages
        order = made[n]
        db.refresh(order)
        request = returns.create(db, db.get(User, order.user_id), order.id, "Item does not fit my needs",
                                 [(order.items[0].id, 1)])
        db.commit()
        steps = [[], ["approve"], ["reject"], ["approve", "receive"], ["approve", "receive", "refund"], []][n]
        for step in steps:
            returns.act(db, admins[0], request.id, step, "Inspected: unused")
            db.commit()

    for n in range(35):
        user, product = customers[n % 10], products[(n * 3) % 50]
        status = "pending" if n % 8 == 0 else "approved"
        db.add(ProductReview(product_id=product.id, user_id=user.id, rating=rng.randint(3, 5), status=status,
                             title="Solid choice", content="Synthetic review text for demonstration purposes."))
    db.flush()
    for product in products:
        catalog.recalc_rating(db, product.id)

    topics = ["account", "payment", "shipping", "product", "returns", "refunds", "general"]
    for n in range(12):
        user = customers[n % 10]
        ticket = SupportTicket(user_id=user.id, category=topics[n % 7], subject=f"Demo question {n + 1}",
                               priority=["low", "normal", "high"][n % 3],
                               status=["open", "pending", "closed"][n % 3], assignee_id=admins[n % 2].id,
                               messages=[SupportMessage(author_id=user.id, body="Could you help me with this?")])
        if n % 3:
            ticket.messages.append(SupportMessage(author_id=admins[n % 2].id, body="Sure, here is the answer.",
                                                  is_staff=True))
        db.add(ticket)
    # Historical dates make the charts meaningful.
    for n, order in enumerate(made):
        moment = now() - timedelta(days=(len(made) - n) * 3)
        values = {"created_at": moment}
        if order.paid_at:
            values["paid_at"] = moment + timedelta(minutes=5)
        if order.delivered_at:
            values["delivered_at"] = now() - timedelta(days=min(25, len(made) - n))
        if order.status == "pending_payment":
            values["expires_at"] = now() + timedelta(days=7)
        db.execute(update(Order).where(Order.id == order.id).values(**values))
    db.execute(update(Notification).where(Notification.status == "pending").values(status="sent", sent_at=now(),
                                                                                  body="[seed data]"))
    db.add(AuditLog(actor_id=root.id, actor_role="super_admin", action="system.seed", resource_type="system"))
    db.commit()
    print(f"Seeded demo data. All demo accounts use the password from DEMO_PASSWORD (default {DEMO_PASSWORD}).")


def main() -> None:
    with SessionLocal() as db:
        db.execute(text("SELECT pg_advisory_lock(727001)"))
        sync_reference_data(db)
        if os.getenv("SEED_DEMO_DATA", "true").lower() == "true":
            seed_demo(db)


if __name__ == "__main__":
    main()
