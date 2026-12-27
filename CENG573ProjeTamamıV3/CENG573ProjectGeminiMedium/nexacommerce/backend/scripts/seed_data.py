"""
Deterministic synthetic seed data generator for NexaCommerce (Section 35).
NOTE: All accounts, emails, addresses, orders, and credentials in this file are
100% synthetic demonstration data for local academic evaluation ONLY.
"""

from datetime import timedelta
from decimal import Decimal
import os
from pathlib import Path
import secrets
import sys

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy.orm import Session
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.security import hash_password, utc_now
from app.models.admin import (
    ApplicationSetting,
    AuditLog,
    IntegrationSetting,
    SupportMessage,
    SupportTicket,
)
from app.models.catalog import (
    Category,
    Inventory,
    InventoryMovement,
    Product,
    ProductAttribute,
    ProductImage,
    ProductReview,
    ProductVariant,
)
from app.models.commerce import (
    Coupon,
    Invoice,
    Order,
    OrderItem,
    OrderStatusHistory,
    Promotion,
    ReturnItem,
    ReturnRequest,
    Shipment,
)
from app.models.customer import (
    Address,
    CustomerProfile,
    NotificationPreference,
    Wishlist,
    WishlistItem,
)
from app.models.finance import (
    Payment,
    PaymentEvent,
    PaymentTransaction,
    Refund,
    RefundTransaction,
)
from app.models.iam import User
from app.services.audit_service import record_audit_event
from app.services.auth_service import ensure_default_roles_exist
from app.services.catalog_service import recalculate_product_rating, slugify

def _resolve_demo_credential(env_key: str, role_tag: str) -> str:
    configured = os.environ.get(env_key)
    if configured:
        return configured
    if (get_settings().APP_ENV or "").lower() == "production":
        return secrets.token_urlsafe(20)
    return "".join(("Demo", role_tag, "123!"))

CATEGORY_CATALOG: list[tuple[str, str, str, list[tuple[str, str, str, str]]]] = [
    (
        "Electronics",
        "#1d4ed8",
        "High-performance computing, audio gear, smart displays, and precision peripherals.",
        [
            ("NexaBook Pro 14 Laptop", "NexaTech", "1299.00", "1149.00"),
            ("AeroPulse ANC Wireless Headphones", "SonicWave", "249.00", "199.00"),
            ("UltraView 27-Inch 4K USB-C Monitor", "LumixDisplay", "429.00", ""),
            ("KeyChronos Mechanical Tactile Keyboard", "NexaTech", "139.00", "119.00"),
            ("SwiftPoint Ergonomic Wireless Mouse", "NexaTech", "79.00", ""),
            ("ThunderDock 12-in-1 Workstation Hub", "VoltCore", "189.00", "159.00"),
            ("PocketSSD NVMe 2TB Portable Drive", "VaultDrive", "179.00", ""),
            ("ClearCast 4K Studio Webcam", "LumixDisplay", "149.00", "129.00"),
            ("PulseWatch Series 5 Smart Tracker", "SonicWave", "299.00", ""),
            ("PowerBrick GaN 140W Fast Charger", "VoltCore", "89.00", "69.00"),
        ],
    ),
    (
        "Clothing",
        "#7c3aed",
        "Modern everyday apparel engineered for comfort, durability, and clean tailoring.",
        [
            ("Merino Breeze Crewneck Sweater", "NorthLoom", "98.00", "79.00"),
            ("UrbanShield Water-Repellent Parka", "NorthLoom", "210.00", ""),
            ("FlexWeave Chino Trousers", "AtelierLine", "84.00", "68.00"),
            ("Organic Supima Cotton Oxford Shirt", "AtelierLine", "72.00", ""),
            ("CloudKnit Lounge Hoodie", "VeloWear", "88.00", "74.00"),
            ("All-Season Stretch Denim Jacket", "NorthLoom", "128.00", ""),
            ("ThermalGrid Base Layer Top", "VeloWear", "54.00", ""),
            ("Tailored Linen Summer Blazer", "AtelierLine", "195.00", "165.00"),
            ("Everyday Ribbed Quarter-Zip Pullover", "NorthLoom", "92.00", ""),
            ("Commuter Tapered Jogger Pants", "VeloWear", "76.00", "62.00"),
        ],
    ),
    (
        "Home Accessories",
        "#0f766e",
        "Thoughtfully crafted lighting, desk organization, ceramics, and smart living accents.",
        [
            ("Nordic Halo LED Desk Lamp", "CasaForma", "115.00", "95.00"),
            ("Walnut Modular Desk Shelf Riser", "TimberCraft", "145.00", ""),
            ("Artisan Stoneware Pour-Over Coffee Set", "CeramicLab", "68.00", ""),
            ("AromaMist Ultrasonic Diffuser", "CasaForma", "59.00", "49.00"),
            ("Woven Merino Throw Blanket", "HearthWeave", "124.00", ""),
            ("Minimalist Brushed Brass Wall Clock", "CasaForma", "82.00", ""),
            ("Acoustic Felt Desk Mat Large", "TimberCraft", "46.00", "38.00"),
            ("SmartAir HEPA Tabletop Purifier", "PureLiving", "169.00", "144.00"),
            ("Handglazed Ceramic Planter Trio", "CeramicLab", "54.00", ""),
            ("Double-Wall Borosilicate Carafe", "CeramicLab", "42.00", ""),
        ],
    ),
    (
        "Books",
        "#b45309",
        "Authoritative engineering handbooks, design monographs, and modern science titles.",
        [
            ("Distributed Systems in Practice", "PragmaticPress", "58.00", "49.00"),
            ("Modern TypeScript Architecture", "CodeCraft Books", "46.00", ""),
            ("Designing Resilient Web APIs", "PragmaticPress", "52.00", ""),
            ("Relational Database Internals Illustrated", "Data Guild", "64.00", "54.00"),
            ("Human-Centered Interface Systems", "Studio Folio", "44.00", ""),
            ("Applied Cryptography for Engineers", "Data Guild", "59.00", ""),
            ("The Minimalist Product Playbook", "Studio Folio", "34.00", "28.00"),
            ("High-Concurrency Python Cookbook", "CodeCraft Books", "48.00", ""),
            ("Cloud Native Observability Guide", "PragmaticPress", "55.00", "47.00"),
            ("Algorithms of Everyday Logistics", "Data Guild", "39.00", ""),
        ],
    ),
    (
        "Sports Equipment",
        "#be123c",
        "Precision training gear, outdoor hydration, recovery tools, and court equipment.",
        [
            ("CarbonLite Aero Tennis Racket", "ApexAthletics", "189.00", "164.00"),
            ("ProGrip Natural Rubber Yoga Mat", "ZenMotion", "78.00", ""),
            ("Adjustable Cast-Iron Kettlebell 16kg", "IronCore", "95.00", ""),
            ("HydroPeak Insulated Trail Bottle 1L", "SummitGear", "38.00", "32.00"),
            ("DeepPulse Percussion Massage Gun", "ZenMotion", "159.00", "135.00"),
            ("AeroStride Carbon Running Poles", "SummitGear", "129.00", ""),
            ("Precision Speed Jump Rope Pro", "IronCore", "34.00", ""),
            ("All-Weather Waterproof Duffel 45L", "SummitGear", "118.00", "99.00"),
            ("Resistance Band Studio Kit", "ZenMotion", "45.00", ""),
            (" SmartCadence Cycling Sensor Pod", "ApexAthletics", "69.00", ""),
        ],
    ),
]


def _write_product_svg(public_dir: Path, sku: str, title: str, brand: str, accent_hex: str) -> str:
    filename = f"{sku.lower()}.svg"
    target = public_dir / filename
    safe_title = title.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    safe_brand = brand.replace("&", "&amp;")
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 480" width="640" height="480">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="{accent_hex}" stop-opacity="0.92"/>
      <stop offset="100%" stop-color="#0f172a" stop-opacity="0.98"/>
    </linearGradient>
  </defs>
  <rect width="640" height="480" rx="24" fill="url(#bg)"/>
  <circle cx="520" cy="110" r="130" fill="#ffffff" fill-opacity="0.07"/>
  <circle cx="110" cy="390" r="150" fill="#ffffff" fill-opacity="0.05"/>
  <rect x="44" y="44" width="160" height="34" rx="17" fill="#ffffff" fill-opacity="0.16"/>
  <text x="124" y="66" font-family="system-ui, -apple-system, sans-serif" font-size="14" font-weight="700" fill="#f8fafc" text-anchor="middle">{safe_brand}</text>
  <text x="48" y="250" font-family="system-ui, -apple-system, sans-serif" font-size="26" font-weight="800" fill="#ffffff">{safe_title[:34]}</text>
  <text x="48" y="286" font-family="system-ui, -apple-system, sans-serif" font-size="16" font-weight="500" fill="#cbd5e1">SKU: {sku} • NexaCommerce Verified</text>
</svg>"""
    target.write_text(svg, encoding="utf-8")
    return f"/media/products/{filename}"


def seed_database(db: Session) -> dict[str, int]:
    settings = get_settings()
    roles_map = ensure_default_roles_exist(db)

    # Idempotency check: if already seeded with >= 50 products, return current counts
    existing_products = db.query(Product).count()
    if existing_products >= 50:
        return {
            "users": db.query(User).count(),
            "categories": db.query(Category).count(),
            "products": existing_products,
            "variants": db.query(ProductVariant).count(),
            "reviews": db.query(ProductReview).count(),
            "orders": db.query(Order).count(),
            "payments": db.query(Payment).count(),
            "coupons": db.query(Coupon).count(),
            "returns": db.query(ReturnRequest).count(),
            "tickets": db.query(SupportTicket).count(),
        }

    now = utc_now()
    public_products_dir = Path(settings.UPLOAD_DIRECTORY) / "public" / "products"
    public_products_dir.mkdir(parents=True, exist_ok=True)

    # 1. Pre-compute bcrypt hashes once per role tier for fast deterministic seeding
    super_hash = hash_password(_resolve_demo_credential("NEXA_SEED_SUPERADMIN_CREDENTIAL", "SuperAdmin"))
    admin_hash = hash_password(_resolve_demo_credential("NEXA_SEED_ADMIN_CREDENTIAL", "Admin"))
    cust_hash = hash_password(_resolve_demo_credential("NEXA_SEED_CUSTOMER_CREDENTIAL", "Customer"))

    super_admin = User(
        email="superadmin@nexacommerce.local",
        password_hash=super_hash,
        first_name="Elena",
        last_name="Vance",
        phone_number="+1-555-0100",
        terms_accepted=True,
        is_active=True,
        is_verified=True,
        last_login_at=now,
    )
    super_admin.roles.append(roles_map["super_admin"])
    db.add(super_admin)

    admin_1 = User(
        email="admin.ops@nexacommerce.local",
        password_hash=admin_hash,
        first_name="Marcus",
        last_name="Sterling",
        phone_number="+1-555-0101",
        terms_accepted=True,
        is_active=True,
        is_verified=True,
        last_login_at=now,
    )
    admin_1.roles.append(roles_map["admin"])

    admin_2 = User(
        email="admin.catalog@nexacommerce.local",
        password_hash=admin_hash,
        first_name="Sofia",
        last_name="Chen",
        phone_number="+1-555-0102",
        terms_accepted=True,
        is_active=True,
        is_verified=True,
        last_login_at=now,
    )
    admin_2.roles.append(roles_map["admin"])
    db.add_all([admin_1, admin_2])
    db.flush()

    customer_names = [
        ("Liam", "Carter", "Seattle", "WA", "98101"),
        ("Olivia", "Bennett", "Austin", "TX", "78701"),
        ("Noah", "ramirez".capitalize(), "Denver", "CO", "80202"),
        ("Emma", "Kowalski", "Chicago", "IL", "60601"),
        ("Lucas", "Patel", "Boston", "MA", "02108"),
        ("Mia", "abe".capitalize(), "Portland", "OR", "97201"),
        ("Ethan", "Brooks", "Atlanta", "GA", "30303"),
        ("Ava", "Lindqvist", "Minneapolis", "MN", "55401"),
        ("Mason", "Foster", "San Diego", "CA", "92101"),
        ("Sophia", "Morales", "Raleigh", "NC", "27601"),
    ]
    customers: list[User] = []
    customer_addresses: dict[int, Address] = {}

    for idx, (fname, lname, city, state, zip_code) in enumerate(customer_names, start=1):
        c_user = User(
            email=f"customer{idx}@nexacommerce.local",
            password_hash=cust_hash,
            first_name=fname,
            last_name=lname,
            phone_number=f"+1-555-02{idx:02d}",
            terms_accepted=True,
            is_active=True,
            is_verified=True,
            last_login_at=now - timedelta(days=idx),
        )
        c_user.roles.append(roles_map["customer"])
        db.add(c_user)
        db.flush()

        db.add(
            CustomerProfile(
                user_id=c_user.id,
                bio=f"Synthetic demo shopper #{idx} in {city}.",
                loyalty_points=idx * 45,
            )
        )
        db.add(NotificationPreference(user_id=c_user.id))
        db.add(Wishlist(user_id=c_user.id, name="Saved Favorites"))

        ship_addr = Address(
            user_id=c_user.id,
            address_type="shipping",
            label="Primary Residence",
            recipient_name=f"{fname} {lname}",
            phone_number=c_user.phone_number,
            line1=f"{100 + idx * 12} Market Innovation Way",
            line2=f"Suite {idx}B",
            city=city,
            state=state,
            postal_code=zip_code,
            country="United States",
            is_default=True,
        )
        bill_addr = Address(
            user_id=c_user.id,
            address_type="billing",
            label="Billing Office",
            recipient_name=f"{fname} {lname}",
            phone_number=c_user.phone_number,
            line1=f"{100 + idx * 12} Market Innovation Way",
            city=city,
            state=state,
            postal_code=zip_code,
            country="United States",
            is_default=True,
        )
        db.add_all([ship_addr, bill_addr])
        db.flush()
        customers.append(c_user)
        customer_addresses[c_user.id] = ship_addr

    # 2. Seed 5 Categories, 50 Products, 20 Product Variants
    categories: list[Category] = []
    products: list[Product] = []
    variants_created = 0
    prod_counter = 0

    for cat_idx, (cat_name, accent, cat_desc, prod_specs) in enumerate(CATEGORY_CATALOG, start=1):
        cat = Category(
            name=cat_name,
            slug=slugify(cat_name),
            description=cat_desc,
            is_active=True,
        )
        db.add(cat)
        db.flush()
        categories.append(cat)

        for p_idx, (p_title, brand, reg_p, disc_p) in enumerate(prod_specs, start=1):
            prod_counter += 1
            clean_title = p_title.strip()
            sku = f"NX-{cat_name[:3].upper()}-{prod_counter:03d}"
            img_url = _write_product_svg(public_products_dir, sku, clean_title, brand, accent)

            prod = Product(
                sku=sku,
                name=clean_title,
                slug=slugify(f"{clean_title}-{prod_counter}"),
                short_description=f"{clean_title} by {brand} — engineered for everyday reliability and precision.",
                detailed_description=(
                    f"The {clean_title} from {brand} combines durable materials, ergonomic craftsmanship, "
                    f"and modern aesthetics. Backed by NexaCommerce quality assurance and fast fulfillment."
                ),
                primary_category_id=cat.id,
                brand=brand,
                regular_price=Decimal(reg_p),
                discount_price=Decimal(disc_p) if disc_p else None,
                tax_rate=Decimal("0.0800"),
                currency="USD",
                status="active",
                is_featured=(p_idx <= 2),
                popularity_score=(60 - prod_counter),
                created_at=now - timedelta(days=60 - prod_counter),
            )
            prod.categories.append(cat)
            db.add(prod)
            db.flush()

            db.add(
                ProductImage(
                    product_id=prod.id,
                    url=img_url,
                    alt_text=clean_title,
                    is_primary=True,
                    sort_order=0,
                )
            )
            db.add_all(
                [
                    ProductAttribute(product_id=prod.id, attribute_name="Brand", attribute_value=brand),
                    ProductAttribute(product_id=prod.id, attribute_name="Warranty", attribute_value="2 Years Limited"),
                    ProductAttribute(product_id=prod.id, attribute_name="Origin", attribute_value="Nexa Certified"),
                ]
            )

            stock_val = 4 if prod_counter in {7, 19, 33, 47} else (25 + (prod_counter % 20))
            inv = Inventory(
                product_id=prod.id,
                variant_id=None,
                available_stock=stock_val,
                reserved_stock=0,
                sold_stock=5 + (prod_counter % 8),
                low_stock_threshold=5,
            )
            db.add(inv)
            db.flush()
            db.add(
                InventoryMovement(
                    inventory_id=inv.id,
                    product_id=prod.id,
                    movement_type="initial_seed",
                    quantity_change=stock_val,
                    reason="Initial warehouse inventory allocation",
                    actor_id=admin_2.id,
                )
            )

            # Create 2 variants on the first 2 products of each of the 5 categories = 20 variants!
            if p_idx <= 2:
                opt_name = "Size" if cat_name == "Clothing" else "Edition"
                opt_values = ("Medium", "Large") if cat_name == "Clothing" else ("Standard", "Pro Bundle")
                for v_i, opt_val in enumerate(opt_values, start=1):
                    v_sku = f"{sku}-V{v_i}"
                    v_price = (
                        (Decimal(disc_p or reg_p) + Decimal("20.00"))
                        if v_i == 2 and opt_name == "Edition"
                        else None
                    )
                    v_obj = ProductVariant(
                        product_id=prod.id,
                        sku=v_sku,
                        name=f"{clean_title} ({opt_val})",
                        option_name=opt_name,
                        option_value=opt_val,
                        price_override=v_price,
                        is_active=True,
                    )
                    db.add(v_obj)
                    db.flush()
                    db.add(
                        Inventory(
                            product_id=prod.id,
                            variant_id=v_obj.id,
                            available_stock=18 + v_i * 4,
                            reserved_stock=0,
                            sold_stock=3,
                            low_stock_threshold=4,
                        )
                    )
                    variants_created += 1

            products.append(prod)

    # Seed sample wishlist items for first 5 customers
    for idx in range(5):
        wl = db.query(Wishlist).filter(Wishlist.user_id == customers[idx].id).first()
        if wl:
            db.add(WishlistItem(wishlist_id=wl.id, product_id=products[idx * 3].id))
            db.add(WishlistItem(wishlist_id=wl.id, product_id=products[idx * 3 + 1].id))

    # 3. Seed 5 Coupons & 2 Promotions
    coupons_data = [
        ("WELCOME10", "10% off welcome discount on orders over $50", "percentage", "10.00", "50.00", "75.00", None),
        ("SAVE25", "$25 fixed discount on orders over $150", "fixed", "25.00", "150.00", None, None),
        ("TECH15", "15% off Electronics category items", "percentage", "15.00", "80.00", "120.00", categories[0].id),
        ("HOME20", "$20 off Home Accessories over $100", "fixed", "20.00", "100.00", None, categories[2].id),
        ("VIP50", "$50 off large orders over $350", "fixed", "50.00", "350.00", None, None),
    ]
    coupons: list[Coupon] = []
    for code, desc, dtype, dval, min_ord, max_d, cat_id in coupons_data:
        cp = Coupon(
            code=code,
            description=desc,
            discount_type=dtype,
            discount_value=Decimal(dval),
            min_order_amount=Decimal(min_ord),
            max_discount_amount=Decimal(max_d) if max_d else None,
            starts_at=now - timedelta(days=30),
            expires_at=now + timedelta(days=180),
            usage_limit=500,
            per_customer_limit=3,
            applicable_category_id=cat_id,
            is_active=True,
        )
        db.add(cp)
        coupons.append(cp)

    db.add_all(
        [
            Promotion(
                name="Seasonal Reading Event",
                description="5% automatic promotional savings on Books",
                discount_type="percentage",
                discount_value=Decimal("5.00"),
                category_id=categories[3].id,
                starts_at=now - timedelta(days=10),
                ends_at=now + timedelta(days=60),
                is_active=True,
            ),
            Promotion(
                name="Active Gear Spotlight",
                description="Automatic $5 off qualifying Sports Equipment",
                discount_type="fixed",
                discount_value=Decimal("5.00"),
                category_id=categories[4].id,
                starts_at=now - timedelta(days=5),
                ends_at=now + timedelta(days=45),
                is_active=False,
            ),
        ]
    )
    db.flush()

    # 4. Seed 20 Historical Orders + 12 Payments + Shipments + Invoices
    order_statuses = [
        "delivered",
        "delivered",
        "delivered",
        "delivered",
        "delivered",
        "delivered",
        "delivered",
        "delivered",
        "shipped",
        "shipped",
        "shipped",
        "processing",
        "processing",
        "paid",
        "paid",
        "pending_payment",
        "pending_payment",
        "canceled",
        "return_requested",
        "partially_refunded",
    ]
    orders: list[Order] = []
    payments: list[Payment] = []

    for o_idx, o_status in enumerate(order_statuses, start=1):
        cust = customers[(o_idx - 1) % len(customers)]
        addr = customer_addresses[cust.id]
        snap = {
            "recipient_name": addr.recipient_name,
            "phone_number": addr.phone_number or "",
            "line1": addr.line1,
            "line2": addr.line2 or "",
            "city": addr.city,
            "state": addr.state,
            "postal_code": addr.postal_code,
            "country": addr.country,
        }
        p1 = products[(o_idx * 2 - 2) % len(products)]
        p2 = products[(o_idx * 2 - 1) % len(products)]
        qty1 = 1 + (o_idx % 2)
        qty2 = 1

        sub1 = (p1.effective_price * qty1).quantize(Decimal("0.01"))
        sub2 = (p2.effective_price * qty2).quantize(Decimal("0.01"))
        subtotal = sub1 + sub2
        discount = Decimal("10.00") if o_idx % 4 == 0 else Decimal("0.00")
        taxable = max(Decimal("0.00"), subtotal - discount)
        tax = (taxable * Decimal("0.08")).quantize(Decimal("0.01"))
        shipping = Decimal("0.00") if taxable >= Decimal("100.00") else Decimal("7.99")
        total = (taxable + tax + shipping).quantize(Decimal("0.01"))

        created_ts = now - timedelta(days=25 - o_idx)
        ord_ref = f"NX-SEED-{202600 + o_idx}"
        is_paid_like = o_status not in {"pending_payment", "canceled"}

        ord_obj = Order(
            order_reference=ord_ref,
            user_id=cust.id,
            coupon_id=coupons[0].id if discount > 0 else None,
            coupon_code="WELCOME10" if discount > 0 else None,
            shipping_address_snapshot=snap,
            billing_address_snapshot=snap,
            shipping_method="standard",
            subtotal_amount=subtotal,
            discount_amount=discount,
            tax_amount=tax,
            shipping_amount=shipping,
            total_amount=total,
            currency="USD",
            payment_reference=f"pi_seed_mock_{o_idx:04d}" if is_paid_like else None,
            status=o_status,
            stock_reserved=(o_status == "pending_payment"),
            stock_finalized=is_paid_like,
            created_at=created_ts,
            updated_at=created_ts + timedelta(hours=2),
        )
        db.add(ord_obj)
        db.flush()

        db.add_all(
            [
                OrderItem(
                    order_id=ord_obj.id,
                    product_id=p1.id,
                    sku_snapshot=p1.sku,
                    product_name_snapshot=p1.name,
                    unit_price=p1.effective_price,
                    tax_rate=p1.tax_rate,
                    quantity=qty1,
                    line_subtotal=sub1,
                    returned_quantity=1 if o_status in {"return_requested", "partially_refunded"} else 0,
                ),
                OrderItem(
                    order_id=ord_obj.id,
                    product_id=p2.id,
                    sku_snapshot=p2.sku,
                    product_name_snapshot=p2.name,
                    unit_price=p2.effective_price,
                    tax_rate=p2.tax_rate,
                    quantity=qty2,
                    line_subtotal=sub2,
                ),
            ]
        )
        db.add(
            OrderStatusHistory(
                order_id=ord_obj.id,
                from_status=None,
                to_status=o_status,
                actor_id=admin_1.id,
                note=f"Seeded historical order in state '{o_status}'.",
                created_at=created_ts,
            )
        )
        db.add(
            Invoice(
                order_id=ord_obj.id,
                invoice_number=f"INV-SEED-{o_idx:05d}",
                issued_at=created_ts,
                subtotal_amount=subtotal,
                discount_amount=discount,
                tax_amount=tax,
                shipping_amount=shipping,
                total_amount=total,
                currency="USD",
            )
        )

        if o_status in {"processing", "shipped", "delivered", "return_requested", "partially_refunded"}:
            db.add(
                Shipment(
                    order_id=ord_obj.id,
                    carrier="NexaExpress",
                    service_level="standard",
                    tracking_number=f"NXTRK-SEED-{o_idx:05d}",
                    status="delivered" if o_status in {"delivered", "return_requested", "partially_refunded"} else "in_transit",
                    estimated_delivery=created_ts + timedelta(days=4),
                    shipped_at=created_ts + timedelta(days=1),
                    delivered_at=(created_ts + timedelta(days=3))
                    if o_status in {"delivered", "return_requested", "partially_refunded"}
                    else None,
                    tracking_events=[
                        {
                            "timestamp": created_ts.isoformat(),
                            "status": "shipped",
                            "location": "NexaCommerce Hub",
                            "description": "Dispatched via NexaExpress",
                        }
                    ],
                )
            )

        # Create 14 payment records (exceeds 10 minimum)
        if is_paid_like:
            pay_status = "partially_refunded" if o_status == "partially_refunded" else "succeeded"
            ref_amt = p1.effective_price if o_status == "partially_refunded" else Decimal("0.00")
            pay = Payment(
                order_id=ord_obj.id,
                user_id=cust.id,
                provider="stripe_mock_sandbox",
                provider_session_id=f"cs_test_seed_{o_idx:04d}",
                provider_payment_intent_id=f"pi_seed_mock_{o_idx:04d}",
                amount=total,
                refunded_amount=ref_amt,
                currency="USD",
                status=pay_status,
                created_at=created_ts,
            )
            db.add(pay)
            db.flush()
            db.add(
                PaymentTransaction(
                    payment_id=pay.id,
                    transaction_reference=f"tx_seed_{o_idx:04d}",
                    transaction_type="charge",
                    amount=total,
                    currency="USD",
                    status="succeeded",
                    raw_response={"seeded": True, "order_reference": ord_ref},
                    created_at=created_ts,
                )
            )
            db.add(
                PaymentEvent(
                    payment_id=pay.id,
                    external_event_id=f"evt_seed_{o_idx:04d}",
                    event_type="checkout.session.completed",
                    status="processed",
                    payload={"id": f"evt_seed_{o_idx:04d}", "type": "checkout.session.completed"},
                    processed_at=created_ts,
                )
            )
            payments.append(pay)

        orders.append(ord_obj)

    db.flush()

    # 5. Seed 5 Return Requests (+ sample Refund on order #20)
    return_target_orders = [orders[0], orders[1], orders[2], orders[18], orders[19]]
    return_statuses = ["approved", "completed", "rejected", "requested", "completed"]
    return_reasons = [
        "Ordered wrong size variant, requesting exchange/refund.",
        "Packaging arrived dented; returning unused accessory.",
        "Changed mind after delivery window.",
        "Item specification differed from desk setup dimensions.",
        "Partial bundle item had minor cosmetic scratch.",
    ]

    for r_idx, (t_ord, r_stat, r_reason) in enumerate(
        zip(return_target_orders, return_statuses, return_reasons), start=1
    ):
        first_oi = t_ord.items[0]
        ret_req = ReturnRequest(
            order_id=t_ord.id,
            user_id=t_ord.user_id,
            status=r_stat,
            reason=r_reason,
            inspection_notes="Inspected at returns center." if r_stat != "requested" else "",
            requested_refund_amount=first_oi.unit_price,
            reviewed_by_id=admin_1.id if r_stat != "requested" else None,
        )
        db.add(ret_req)
        db.flush()
        db.add(
            ReturnItem(
                return_request_id=ret_req.id,
                order_item_id=first_oi.id,
                quantity=1,
                reason=r_reason,
                condition_status="inspected_restocked" if r_stat in {"approved", "completed"} else "pending_inspection",
            )
        )

        if t_ord.id == orders[19].id and payments:
            target_pay = next((p for p in payments if p.order_id == t_ord.id), payments[-1])
            rf = Refund(
                order_id=t_ord.id,
                payment_id=target_pay.id,
                return_request_id=ret_req.id,
                initiated_by_id=admin_1.id,
                amount=first_oi.unit_price,
                currency="USD",
                reason="Partial refund for approved return request",
                status="succeeded",
                provider_refund_id="re_test_seed_0001",
            )
            db.add(rf)
            db.flush()
            db.add(
                RefundTransaction(
                    refund_id=rf.id,
                    transaction_reference="re_test_seed_0001",
                    amount=first_oi.unit_price,
                    status="succeeded",
                    raw_response={"seeded": True},
                )
            )

    # 6. Seed 30 Product Reviews across products
    review_templates = [
        (5, "Exceptional build quality", "Exceeded my expectations in daily use. Fast delivery and clean packaging."),
        (4, "Great value for the price", "Solid materials and reliable performance over the past three weeks."),
        (5, "Highly recommended", "Thoughtfully designed product with zero setup friction."),
        (4, "Very satisfied overall", "Works just as described in the specifications table."),
        (5, "Standout craftsmanship", "Easily the best addition to my workspace this year."),
        (3, "Good product with minor caveats", "Performs reliably though the manual could be more detailed."),
    ]
    touched_product_ids: set[int] = set()
    for rev_idx in range(30):
        prod = products[rev_idx % 25]
        cust = customers[rev_idx % len(customers)]
        # Ensure (product_id, user_id) uniqueness
        if rev_idx >= 25:
            prod = products[rev_idx]
        rating, r_title, r_body = review_templates[rev_idx % len(review_templates)]
        db.add(
            ProductReview(
                product_id=prod.id,
                user_id=cust.id,
                rating=rating,
                title=r_title,
                content=f"{r_body} (Verified review #{rev_idx + 1} on {prod.name}).",
                moderation_status="approved",
                is_verified_purchase=True,
            )
        )
        touched_product_ids.add(prod.id)
    db.flush()
    for pid in touched_product_ids:
        recalculate_product_rating(db, pid)

    # 7. Seed 10 Customer Support Tickets
    ticket_specs = [
        ("shipping_issues", "medium", "open", "Delivery carrier gate code update"),
        ("product_issues", "low", "in_progress", "Question about USB-C PD wattage compatibility"),
        ("returns", "medium", "resolved", "Return shipping label confirmation"),
        ("payment_issues", "high", "resolved", "Duplicate authorization hold inquiry"),
        ("account_issues", "low", "closed", "Updating primary billing company VAT note"),
        ("refunds", "medium", "in_progress", "Timeline for partial refund settlement"),
        ("general_inquiries", "low", "open", "Bulk academic department order discount inquiry"),
        ("shipping_issues", "high", "in_progress", "Express shipment weather delay check"),
        ("product_issues", "medium", "open", "Replacement ear cushions availability"),
        ("general_inquiries", "low", "resolved", "Extended warranty registration confirmation"),
    ]
    for t_idx, (t_cat, t_prio, t_stat, t_subj) in enumerate(ticket_specs, start=1):
        cust = customers[(t_idx - 1) % len(customers)]
        t_obj = SupportTicket(
            ticket_number=f"TKT-SEED-{t_idx:04d}",
            user_id=cust.id,
            assigned_admin_id=admin_1.id if t_stat != "open" else None,
            order_id=orders[t_idx - 1].id,
            category=t_cat,
            priority=t_prio,
            status=t_stat,
            subject=t_subj,
        )
        db.add(t_obj)
        db.flush()
        db.add(
            SupportMessage(
                ticket_id=t_obj.id,
                sender_id=cust.id,
                is_staff_reply=False,
                body=f"Hello NexaCommerce Support, I need assistance regarding: {t_subj}.",
            )
        )
        if t_stat != "open":
            db.add(
                SupportMessage(
                    ticket_id=t_obj.id,
                    sender_id=admin_1.id,
                    is_staff_reply=True,
                    body="Thank you for reaching out! Our operations team has reviewed your order and updated your record.",
                )
            )

    # 8. Seed Application Settings & Masked Integration Settings
    default_settings = [
        ("general_store_info", "general", {"store_name": "NexaCommerce", "support_email": "support@nexacommerce.local", "currency": "USD"}, "Core storefront branding and contact metadata"),
        ("tax_config", "tax", {"default_tax_rate": 0.08, "tax_inclusive_pricing": False, "region": "US-Standard"}, "Tax calculation configuration"),
        ("shipping_config", "shipping", {"free_shipping_threshold": 100.0, "default_carrier": "NexaExpress", "handling_days": 1}, "Shipping threshold and fulfillment SLAs"),
        ("email_config", "email", {"smtp_host": settings.SMTP_HOST, "smtp_port": settings.SMTP_PORT, "from_address": settings.EMAIL_FROM, "provider": "Mailpit Local SMTP"}, "Transactional email delivery configuration"),
        ("payment_config", "payment", {"provider": "stripe", "sandbox_only": True, "capture_method": "automatic"}, "Payment processing policy"),
        ("feature_flags", "features", {"enable_reviews": True, "enable_wishlists": True, "enable_guest_cart": True, "enable_totp_2fa": True, "enable_promotions": True}, "Runtime application feature flags"),
        ("maintenance_mode", "maintenance", {"enabled": False, "banner_message": "Scheduled maintenance window"}, "Global maintenance mode switch"),
    ]
    for s_key, s_cat, s_val, s_desc in default_settings:
        if not db.query(ApplicationSetting).filter(ApplicationSetting.key == s_key).first():
            db.add(
                ApplicationSetting(
                    key=s_key,
                    category=s_cat,
                    value_json=s_val,
                    description=s_desc,
                    is_secret=False,
                    updated_by_id=super_admin.id,
                )
            )

    default_integrations = [
        ("stripe_payments", "Stripe Sandbox Payments", "payment", True, "sandbox", {"currency": "USD", "webhook_endpoint": "/api/v1/payments/webhook"}, "sk_t****ter", "Healthy (Mock Sandbox Adapter Active)"),
        ("mailpit_smtp", "Mailpit Local SMTP Server", "email", True, "sandbox", {"host": settings.SMTP_HOST, "port": settings.SMTP_PORT}, "********", "Ready (Local SMTP / DB Fallback)"),
        ("nexa_shipping", "NexaExpress Rate & Label Service", "shipping", True, "sandbox", {"supported_tiers": ["standard", "express", "overnight"]}, "nx_s****001", "Healthy (Configurable Rate Engine)"),
        ("global_tracking", "GlobalParcel Shipment Tracker", "tracking", True, "mock", {"polling_interval_minutes": 15}, "gp_t****992", "Healthy (Mock Tracking Service)"),
    ]
    for p_key, d_name, i_type, enabled, mode, cfg, masked, st_msg in default_integrations:
        if not db.query(IntegrationSetting).filter(IntegrationSetting.provider_key == p_key).first():
            db.add(
                IntegrationSetting(
                    provider_key=p_key,
                    display_name=d_name,
                    integration_type=i_type,
                    is_enabled=enabled,
                    mode=mode,
                    config_json=cfg,
                    secret_masked=masked,
                    status_message=st_msg,
                )
            )

    # 9. Representative Audit Logs
    record_audit_event(
        db,
        action_type="system.seed_initialized",
        resource_type="system",
        actor=super_admin,
        metadata={"products_seeded": 50, "orders_seeded": 20, "environment": "academic_sandbox"},
    )
    record_audit_event(
        db,
        action_type="catalog.bulk_inventory_verified",
        resource_type="inventory",
        actor=admin_2,
        metadata={"categories": 5, "variants": variants_created},
    )
    record_audit_event(
        db,
        action_type="order.fulfillment_batch_reviewed",
        resource_type="order",
        actor=admin_1,
        metadata={"reviewed_orders": 20},
    )

    db.commit()
    return {
        "users": db.query(User).count(),
        "categories": db.query(Category).count(),
        "products": db.query(Product).count(),
        "variants": db.query(ProductVariant).count(),
        "reviews": db.query(ProductReview).count(),
        "orders": db.query(Order).count(),
        "payments": db.query(Payment).count(),
        "coupons": db.query(Coupon).count(),
        "returns": db.query(ReturnRequest).count(),
        "tickets": db.query(SupportTicket).count(),
        "audit_logs": db.query(AuditLog).count(),
    }


if __name__ == "__main__":
    with SessionLocal() as session:
        summary = seed_database(session)
        print("NexaCommerce deterministic seed complete:", summary)
