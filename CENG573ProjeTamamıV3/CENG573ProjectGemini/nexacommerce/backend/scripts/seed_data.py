from __future__ import annotations

import os
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from PIL import Image, ImageDraw
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import SessionLocal
from app.core.rbac import (
    ROLE_ADMIN,
    ROLE_CUSTOMER,
    ROLE_SUPERADMIN,
    ensure_default_roles_and_permissions,
)
from app.core.security import hash_password, mask_secret
from app.models.admin import (
    ApplicationSetting,
    FeatureFlag,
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
    ProductCategory,
    ProductImage,
    ProductReview,
    ProductVariant,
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
from app.models.iam import User, UserRole
from app.models.orders import (
    Order,
    OrderItem,
    OrderStatusHistory,
    ReturnItem,
    ReturnRequest,
    Shipment,
)
from app.models.shopping import Coupon, CouponUsage, Promotion
from app.services.audit_service import record_audit_event
from app.services.catalog_service import recalculate_product_rating, slugify
from app.services.order_service import ensure_order_invoice

# ==============================================================================
# DEMONSTRATION & EVALUATION CREDENTIALS (SYNTHETIC / LOCAL DEV ONLY)
# Never use these credentials in any production system.
# ==============================================================================
DEMO_SUPERADMIN_EMAIL = "superadmin@nexacommerce.demo"
DEMO_SUPERADMIN_PASSWORD = os.environ.get("DEMO_SUPERADMIN_PASSWORD", "DemoSuperAdmin123!")

DEMO_ADMINS = [
    ("Elena", "Vance", "admin.ops@nexacommerce.demo"),
    ("Marcus", "Thorne", "admin.catalog@nexacommerce.demo"),
]
DEMO_ADMIN_PASSWORD = os.environ.get("DEMO_ADMIN_PASSWORD", "DemoAdmin123!")

DEMO_CUSTOMERS = [
    ("Liam", "Bennett", "customer1@nexacommerce.demo", "Seattle", "WA", "98101"),
    ("Sofia", "Alvarez", "customer2@nexacommerce.demo", "Austin", "TX", "78701"),
    ("Noah", "Patel", "customer3@nexacommerce.demo", "Boston", "MA", "02108"),
    ("Maya", "Lin", "customer4@nexacommerce.demo", "San Jose", "CA", "95112"),
    ("Ethan", "Brooks", "customer5@nexacommerce.demo", "Denver", "CO", "80202"),
    ("Chloe", "Moreau", "customer6@nexacommerce.demo", "Chicago", "IL", "60601"),
    ("Lucas", "Kim", "customer7@nexacommerce.demo", "Portland", "OR", "97201"),
    ("Aria", "mensah", "customer8@nexacommerce.demo", "Atlanta", "GA", "30303"),
    ("Owen", "gallagher", "customer9@nexacommerce.demo", "Phoenix", "AZ", "85004"),
    ("Zoe", "Kowalski", "customer10@nexacommerce.demo", "New York", "NY", "10001"),
]
DEMO_CUSTOMER_PASSWORD = os.environ.get("DEMO_CUSTOMER_PASSWORD", "DemoCustomer123!")

CATEGORY_CATALOG: list[dict[str, object]] = [
    {
        "name": "Electronics",
        "slug": "electronics",
        "description": "Precision laptops, wireless audio, smart displays, and developer hardware.",
        "color": (49, 46, 129),
        "products": [
            ("NX-EL-101", "AeroBook Pro 14 Laptop", "NexaTech", "1299.00", "1149.00", True),
            ("NX-EL-102", "SonicPulse ANC Wireless Headphones", "AcoustiCore", "279.00", "229.00", True),
            ("NX-EL-103", "UltraView 27 4K USB-C Monitor", "NexaTech", "499.00", None, False),
            ("NX-EL-104", "MechKey Tactile Wireless Keyboard", "KeyForge", "149.00", "129.00", False),
            ("NX-EL-105", "PrecisionTrack Ergonomic Mouse", "KeyForge", "89.00", None, False),
            ("NX-EL-106", "ThunderDock 12-in-1 Workstation Hub", "NexaTech", "199.00", "169.00", False),
            ("NX-EL-107", "PocketSSD NVMe 2TB External Drive", "VaultDrive", "219.00", None, True),
            ("NX-EL-108", "ClearCast Studio USB Microphone", "AcoustiCore", "159.00", "139.00", False),
            ("NX-EL-109", "SmartCam 4K Auto-Framing Webcam", "OptiLens", "179.00", None, False),
            ("NX-EL-110", "PowerVault 20000mAh GaN Power Bank", "VoltEdge", "99.00", "79.00", False),
        ],
    },
    {
        "name": "Clothing",
        "slug": "clothing",
        "description": "Modern technical outerwear, merino essentials, and everyday tailored apparel.",
        "color": (15, 118, 110),
        "products": [
            ("NX-CL-201", "StormShield 3L Breathable Rain Jacket", "AlpineThread", "220.00", "185.00", True),
            ("NX-CL-202", "MerinoFine Crewneck Sweater", "LoomCraft", "115.00", None, False),
            ("NX-CL-203", "FlexMotion Commuter Chino Pants", "UrbanWeave", "98.00", "82.00", False),
            ("NX-CL-204", "Organic Cotton Heavyweight Hoodie", "LoomCraft", "88.00", None, True),
            ("NX-CL-205", "AeroKnit Running Quarter-Zip", "AlpineThread", "76.00", "64.00", False),
            ("NX-CL-206", "Tailored Linen Button-Down Shirt", "UrbanWeave", "92.00", None, False),
            ("NX-CL-207", "ThermalLoft Packable Down Vest", "AlpineThread", "165.00", "139.00", False),
            ("NX-CL-208", "Everyday Supima Tee 2-Pack", "LoomCraft", "58.00", None, False),
            ("NX-CL-209", "StretchDenim Slim Straight Jeans", "UrbanWeave", "110.00", None, False),
            ("NX-CL-210", "All-Weather Merino Hiking Socks 3-Pack", "AlpineThread", "44.00", "36.00", False),
        ],
    },
    {
        "name": "Home Accessories",
        "slug": "home-accessories",
        "description": "Architectural lighting, ceramic tableware, air purifiers, and desk organization.",
        "color": (180, 83, 9),
        "products": [
            ("NX-HM-301", "LuminaHalo Smart Desk Lamp", "HausForma", "129.00", "109.00", True),
            ("NX-HM-302", "PureBreeze HEPA Quiet Air Purifier", "AeroHome", "249.00", "215.00", False),
            ("NX-HM-303", "Artisan Stoneware Pour-Over Coffee Set", "KilnWorks", "78.00", None, True),
            ("NX-HM-304", "Walnut Modular Desk Organizer Tray", "HausForma", "68.00", None, False),
            ("NX-HM-305", "Nordic Wool Throw Blanket", "HearthLoom", "135.00", "112.00", False),
            ("NX-HM-306", "Precision Barista Gooseneck Kettle", "KilnWorks", "145.00", None, False),
            ("NX-HM-307", "Minimalist Brass Wall Clock", "HausForma", "84.00", None, False),
            ("NX-HM-308", "AromaMist Ultrasonic Essential Diffuser", "AeroHome", "59.00", "49.00", False),
            ("NX-HM-309", "Tempered Glass Double-Wall Mugs Set of 4", "KilnWorks", "48.00", None, False),
            ("NX-HM-310", "Acoustic Felt Desk Mat Large", "HausForma", "52.00", None, False),
        ],
    },
    {
        "name": "Books",
        "slug": "books",
        "description": "Authoritative engineering handbooks, distributed systems texts, and design classics.",
        "color": (126, 34, 206),
        "products": [
            ("NX-BK-401", "Distributed Systems Architecture in Practice", "PragmaticPress", "59.00", "49.00", True),
            ("NX-BK-402", "Modern TypeScript & Web Platform Engineering", "Code Horizon", "54.00", None, False),
            ("NX-BK-403", "Relational Database Internals & Query Tuning", "PragmaticPress", "64.00", "56.00", True),
            ("NX-BK-404", "Human-Centered Product Interface Design", "FormaBooks", "46.00", None, False),
            ("NX-BK-405", "Reliable Microservices & Modular Monoliths", "Code Horizon", "52.00", None, False),
            ("NX-BK-406", "Applied Cryptography for Application Engineers", "PragmaticPress", "62.00", "51.00", False),
            ("NX-BK-407", "Clean Python 3.12 Patterns & Concurrency", "Code Horizon", "48.00", None, False),
            ("NX-BK-408", "Container Infrastructure & Zero-Downtime Ops", "PragmaticPress", "55.00", None, False),
            ("NX-BK-409", "Industrial Design Sketching Manual", "FormaBooks", "42.00", "35.00", False),
            ("NX-BK-410", "Algorithms for Real-Time Commerce Platforms", "Code Horizon", "68.00", None, False),
        ],
    },
    {
        "name": "Sports Equipment",
        "slug": "sports-equipment",
        "description": "Endurance training gear, strength equipment, hydration bottles, and outdoor packs.",
        "color": (190, 18, 60),
        "products": [
            ("NX-SP-501", "CarbonPace Adjustable Dumbbells Pair", "IronPeak", "349.00", "299.00", True),
            ("NX-SP-502", "ProGrip Natural Rubber Yoga Mat 5mm", "ZenithFit", "82.00", None, False),
            ("NX-SP-503", "TrailBlaze 28L Hydration Daypack", "SummitGear", "145.00", "124.00", True),
            ("NX-SP-504", "ThermoSteel Insulated Bottle 32oz", "SummitGear", "38.00", None, False),
            ("NX-SP-505", "Velocity Woven Resistance Bands Kit", "ZenithFit", "46.00", "39.00", False),
            ("NX-SP-506", "AeroSpin Smart Cadence Sensor", "PulseMetrics", "65.00", None, False),
            ("NX-SP-507", "CarbonLite Trekking Poles Pair", "SummitGear", "119.00", "99.00", False),
            ("NX-SP-508", "DeepRecovery Percussion Massage Roller", "ZenithFit", "129.00", None, False),
            ("NX-SP-509", "Weighted Speed Jump Rope Pro", "IronPeak", "34.00", None, False),
            ("NX-SP-510", "kettleCore Competition Kettlebell 16kg", "IronPeak", "95.00", "84.00", False),
        ],
    },
]


def _generate_product_placeholder_image(sku: str, title: str, rgb: tuple[int, int, int]) -> str:
    img_dir = Path(settings.UPLOAD_DIRECTORY) / "public" / "products"
    img_dir.mkdir(parents=True, exist_ok=True)
    filename = f"{sku.lower()}.png"
    target = img_dir / filename
    if not target.exists():
        img = Image.new("RGB", (640, 480), color=rgb)
        draw = ImageDraw.Draw(img)
        accent = tuple(min(255, c + 45) for c in rgb)
        draw.rectangle([28, 28, 612, 452], outline=accent, width=4)
        draw.text((54, 180), sku, fill=(224, 231, 255))
        draw.text((54, 220), title[:36], fill=(255, 255, 255))
        draw.text((54, 405), "NexaCommerce Verified Catalog", fill=(203, 213, 225))
        img.save(target, format="PNG")
    return f"/storage/public/products/{filename}"


def seed_database(db: Session) -> dict[str, int]:
    """Idempotently populate deterministic synthetic demonstration data across all NexaCommerce modules."""
    roles_map = ensure_default_roles_and_permissions(db)
    existing_super = db.scalar(select(User).where(User.email == DEMO_SUPERADMIN_EMAIL))
    if existing_super is not None:
        return {
            "users": int(db.scalar(select(func.count(User.id))) or 0),
            "products": int(db.scalar(select(func.count(Product.id))) or 0),
            "orders": int(db.scalar(select(func.count(Order.id))) or 0),
            "already_seeded": 1,
        }

    now = datetime.now(timezone.utc)

    # 1. Super Administrator (1)
    super_hash = hash_password(DEMO_SUPERADMIN_PASSWORD)
    superadmin = User(
        email=DEMO_SUPERADMIN_EMAIL,
        password_hash=super_hash,
        first_name="Victoria",
        last_name="Sterling",
        phone="+1-555-0100",
        terms_accepted=True,
        is_active=True,
        is_verified=True,
        last_login_at=now,
    )
    db.add(superadmin)
    db.flush()
    db.add(UserRole(user_id=superadmin.id, role_id=roles_map[ROLE_SUPERADMIN].id))
    db.add(CustomerProfile(user_id=superadmin.id, company_name="NexaCommerce HQ"))
    db.add(NotificationPreference(user_id=superadmin.id))

    # 2. Administrators (2)
    admin_hash = hash_password(DEMO_ADMIN_PASSWORD)
    admin_users: list[User] = []
    for idx, (fn, ln, em) in enumerate(DEMO_ADMINS, start=1):
        adm = User(
            email=em,
            password_hash=admin_hash,
            first_name=fn,
            last_name=ln,
            phone=f"+1-555-011{idx}",
            terms_accepted=True,
            is_active=True,
            is_verified=True,
            last_login_at=now - timedelta(hours=idx * 3),
        )
        db.add(adm)
        db.flush()
        db.add(UserRole(user_id=adm.id, role_id=roles_map[ROLE_ADMIN].id, assigned_by=superadmin.id))
        db.add(CustomerProfile(user_id=adm.id))
        db.add(NotificationPreference(user_id=adm.id))
        admin_users.append(adm)

    # 3. Customers (10)
    cust_hash = hash_password(DEMO_CUSTOMER_PASSWORD)
    customer_users: list[User] = []
    customer_addresses: dict[int, Address] = {}
    for idx, (fn, ln, em, city, state, postal) in enumerate(DEMO_CUSTOMERS, start=1):
        cu = User(
            email=em,
            password_hash=cust_hash,
            first_name=fn.capitalize(),
            last_name=ln.capitalize(),
            phone=f"+1-555-02{idx:02d}",
            terms_accepted=True,
            is_active=True,
            is_verified=True,
            last_login_at=now - timedelta(days=idx % 5),
        )
        db.add(cu)
        db.flush()
        db.add(UserRole(user_id=cu.id, role_id=roles_map[ROLE_CUSTOMER].id))
        db.add(CustomerProfile(user_id=cu.id, loyalty_points=idx * 45))
        db.add(NotificationPreference(user_id=cu.id))
        wl = Wishlist(user_id=cu.id, name="Saved Items")
        db.add(wl)
        addr = Address(
            user_id=cu.id,
            address_type="both",
            label="Primary Residence",
            recipient_name=f"{cu.first_name} {cu.last_name}",
            phone=cu.phone,
            line1=f"{100 + idx * 12} Innovation Parkway",
            line2=f"Suite {idx}B",
            city=city,
            state=state,
            postal_code=postal,
            country_code="US",
            is_default_shipping=True,
            is_default_billing=True,
        )
        db.add(addr)
        db.flush()
        customer_users.append(cu)
        customer_addresses[cu.id] = addr

    # 4. Application Settings, Integration Settings, & Feature Flags
    default_settings = [
        ("store_general", "general", {"store_name": "NexaCommerce", "support_email": "support@nexacommerce.local", "currency": "USD"}, "General storefront metadata", False, True),
        ("tax_config", "tax", {"default_tax_rate": "0.08", "prices_include_tax": False}, "Global tax calculation rules", False, True),
        ("shipping_config", "shipping", {"free_shipping_threshold": "100.00", "standard_rate": "9.99", "express_rate": "24.99"}, "Standard & Express shipping thresholds", False, True),
        ("payment_config", "payment", {"provider_mode": settings.PAYMENT_PROVIDER_MODE, "currency": "USD", "capture_strategy": "automatic"}, "Sandbox payment behavior", False, False),
        ("email_config", "email", {"smtp_host": settings.SMTP_HOST, "smtp_port": settings.SMTP_PORT, "from_address": settings.EMAIL_FROM}, "SMTP Mailpit configuration", False, False),
        ("maintenance_mode", "maintenance", {"enabled": False, "banner_message": "Scheduled maintenance window"}, "Maintenance write-lock control", False, True),
    ]
    for key, cat, val, desc, is_sec, is_pub in default_settings:
        db.add(
            ApplicationSetting(
                key=key,
                category=cat,
                value_json=val,
                description=desc,
                is_secret=is_sec,
                is_public=is_pub,
                updated_by=superadmin.id,
            )
        )

    integrations_seed = [
        ("stripe", "Stripe Sandbox Payment API", True, "mock", {"currency": "USD", "webhook_endpoint": "/api/v1/payments/webhook"}, mask_secret(settings.STRIPE_SECRET_KEY)),
        ("smtp", "Mailpit Local SMTP Service", True, "sandbox", {"host": settings.SMTP_HOST, "port": settings.SMTP_PORT}, None),
        ("shipping_carrier", "NexaExpress Carrier Rates API", True, "mock", {"carrier": "NexaExpress Sandbox Logistics"}, "nxship...mock"),
        ("shipment_tracker", "NexaExpress Live Tracking Webhook", True, "mock", {"polling_interval_minutes": 15}, "nxtrk...mock"),
    ]
    for p_key, d_name, enabled, mode, cfg, masked in integrations_seed:
        db.add(
            IntegrationSetting(
                provider_key=p_key,
                display_name=d_name,
                is_enabled=enabled,
                mode=mode,
                config_json=cfg,
                secret_masked_preview=masked,
                status="healthy",
                last_checked_at=now,
                updated_by=superadmin.id,
            )
        )

    flags_seed = [
        ("promotional_banners", "Homepage Promotional Banners", "Show active seasonal campaign banners on storefront", True, 100),
        ("express_checkout", "Express One-Page Checkout", "Streamlined multi-step checkout accordion", True, 100),
        ("verified_review_badges", "Verified Purchase Review Badges", "Highlight verified buyers on product reviews", True, 100),
        ("totp_two_factor_auth", "Optional TOTP 2FA", "Allow customers and staff to enroll authenticator apps", True, 100),
    ]
    for f_key, f_name, f_desc, f_en, f_pct in flags_seed:
        db.add(
            FeatureFlag(
                key=f_key,
                name=f_name,
                description=f_desc,
                is_enabled=f_en,
                rollout_percentage=f_pct,
                updated_by=superadmin.id,
            )
        )

    # 5. Categories (5), Products (50), Variants (24), Attributes, Images, & Inventory
    all_products: list[Product] = []
    all_variants: list[ProductVariant] = []
    variant_count = 0

    for sort_idx, cat_meta in enumerate(CATEGORY_CATALOG, start=1):
        cat = Category(
            name=str(cat_meta["name"]),
            slug=str(cat_meta["slug"]),
            description=str(cat_meta["description"]),
            is_active=True,
            sort_order=sort_idx,
        )
        db.add(cat)
        db.flush()

        rgb: tuple[int, int, int] = cat_meta["color"]  # type: ignore[assignment]
        prod_tuples: list[tuple[str, str, str, str, str | None, bool]] = cat_meta["products"]  # type: ignore[assignment]

        for p_idx, (sku, name, brand, reg_str, disc_str, featured) in enumerate(prod_tuples):
            prod = Product(
                sku=sku,
                name=name,
                slug=slugify(name),
                short_description=f"{name} crafted by {brand} — engineered for daily reliability and performance.",
                detailed_description=(
                    f"The {name} from {brand} combines durable materials, thoughtful ergonomics, and rigorous quality assurance. "
                    f"Backed by NexaCommerce fulfillment, fast tracked shipping, and hassle-free 30-day returns."
                ),
                primary_category_id=cat.id,
                brand=brand,
                regular_price=Decimal(reg_str),
                discount_price=Decimal(disc_str) if disc_str else None,
                tax_rate=Decimal("0.0800"),
                currency="USD",
                status="active",
                is_featured=featured,
            )
            db.add(prod)
            db.flush()
            db.add(ProductCategory(product_id=prod.id, category_id=cat.id, is_primary=True))

            img_url = _generate_product_placeholder_image(sku, name, rgb)
            db.add(
                ProductImage(
                    product_id=prod.id,
                    url=img_url,
                    alt_text=name,
                    is_primary=True,
                    sort_order=0,
                )
            )
            db.add(ProductAttribute(product_id=prod.id, attribute_name="Brand", attribute_value=brand, sort_order=0))
            db.add(ProductAttribute(product_id=prod.id, attribute_name="Warranty", attribute_value="2-Year Manufacturer Warranty", sort_order=1))

            # Create 2 variants each on 12 selected products -> 24 variants total (>= 20 required)
            if variant_count < 24 and p_idx < 3:
                opt_name = "Size" if cat.slug == "clothing" else "Configuration"
                opt_values = [("Standard", Decimal("0.00")), ("Pro / Large", Decimal("20.00"))]
                for v_i, (opt_val, adj) in enumerate(opt_values, start=1):
                    v_sku = f"{sku}-V{v_i}"
                    variant = ProductVariant(
                        product_id=prod.id,
                        sku=v_sku,
                        name=f"{opt_name}: {opt_val}",
                        option_name=opt_name,
                        option_value=opt_val,
                        price_adjustment=adj,
                        is_active=True,
                    )
                    db.add(variant)
                    db.flush()
                    stock_qty = 6 if (variant_count % 7 == 0) else 35
                    inv = Inventory(
                        product_id=prod.id,
                        variant_id=variant.id,
                        available_stock=stock_qty,
                        low_stock_threshold=10,
                    )
                    db.add(inv)
                    db.flush()
                    db.add(
                        InventoryMovement(
                            inventory_id=inv.id,
                            movement_type="replenishment",
                            quantity_delta=stock_qty,
                            available_after=stock_qty,
                            reserved_after=0,
                            sold_after=0,
                            reference_type="seed",
                            reason="Initial warehouse seed replenishment",
                            actor_id=admin_users[0].id,
                        )
                    )
                    all_variants.append(variant)
                    variant_count += 1
            else:
                # Include low-stock items intentionally for Admin dashboard alerting
                stock_qty = 5 if (len(all_products) in (4, 17, 29, 43)) else 45
                inv = Inventory(
                    product_id=prod.id,
                    variant_id=None,
                    available_stock=stock_qty,
                    low_stock_threshold=10,
                )
                db.add(inv)
                db.flush()
                db.add(
                    InventoryMovement(
                        inventory_id=inv.id,
                        movement_type="replenishment",
                        quantity_delta=stock_qty,
                        available_after=stock_qty,
                        reserved_after=0,
                        sold_after=0,
                        reference_type="seed",
                        reason="Initial warehouse seed replenishment",
                        actor_id=admin_users[0].id,
                    )
                )

            all_products.append(prod)

    # Load first 3 items onto customer 1's wishlist
    wl_c1 = db.scalar(select(Wishlist).where(Wishlist.user_id == customer_users[0].id))
    if wl_c1:
        for wp in all_products[:3]:
            db.add(WishlistItem(wishlist_id=wl_c1.id, product_id=wp.id, notes="Watching for seasonal bundle"))

    # 6. Coupons (5) & Promotions (3)
    coupons_seed = [
        ("WELCOME10", "New Customer 10% Off", "10% off orders over $50", "percentage", Decimal("10.00"), Decimal("50.00"), Decimal("75.00"), now - timedelta(days=30), now + timedelta(days=180), 500, 2, True),
        ("SAVE25", "$25 Flat Savings", "$25 off orders over $200", "fixed_amount", Decimal("25.00"), Decimal("200.00"), None, now - timedelta(days=15), now + timedelta(days=90), 200, 1, True),
        ("TECH15", "Electronics 15% Off", "15% off across store orders over $150", "percentage", Decimal("15.00"), Decimal("150.00"), Decimal("120.00"), now - timedelta(days=10), now + timedelta(days=60), 100, 2, True),
        ("VIP50", "VIP $50 Reward", "$50 off orders over $400", "fixed_amount", Decimal("50.00"), Decimal("400.00"), None, now - timedelta(days=20), now + timedelta(days=120), 50, 1, True),
        ("EXPIRED20", "Expired Holiday 20%", "Historical expired coupon for testing", "percentage", Decimal("20.00"), Decimal("40.00"), Decimal("50.00"), now - timedelta(days=90), now - timedelta(days=10), 100, 1, True),
    ]
    created_coupons: list[Coupon] = []
    for code, name, desc, dtype, dval, min_ord, max_d, st, exp, lim, p_lim, active in coupons_seed:
        cp = Coupon(
            code=code,
            name=name,
            description=desc,
            discount_type=dtype,
            discount_value=dval,
            min_order_amount=min_ord,
            max_discount_amount=max_d,
            starts_at=st,
            expires_at=exp,
            usage_limit=lim,
            per_customer_limit=p_lim,
            is_active=active,
            created_by=admin_users[0].id,
        )
        db.add(cp)
        db.flush()
        created_coupons.append(cp)

    db.add(
        Promotion(
            name="Winter Tech & Workspace Event",
            slug="winter-tech-workspace-event",
            description="Save up to 15% on flagship laptops, monitors, and smart desk lamps.",
            discount_type="percentage",
            discount_value=Decimal("15.00"),
            banner_text="Winter Workspace Event: Use code WELCOME10 for 10% off orders $50+ • Free shipping over $100!",
            starts_at=now - timedelta(days=7),
            ends_at=now + timedelta(days=45),
            is_active=True,
        )
    )

    # 7. Historical Orders (20) & Payments (16)
    order_statuses = [
        "delivered", "delivered", "delivered", "delivered", "delivered",
        "delivered", "delivered", "shipped", "shipped", "shipped",
        "processing", "processing", "paid", "paid", "pending_payment",
        "canceled", "return_requested", "return_requested", "partially_refunded", "refunded",
    ]
    created_orders: list[Order] = []
    created_payments: list[Payment] = []

    for o_idx in range(20):
        cust = customer_users[o_idx % len(customer_users)]
        addr = customer_addresses[cust.id]
        addr_snap = {
            "recipient_name": addr.recipient_name,
            "phone": addr.phone,
            "line1": addr.line1,
            "line2": addr.line2,
            "city": addr.city,
            "state": addr.state,
            "postal_code": addr.postal_code,
            "country_code": addr.country_code,
        }
        p1 = all_products[(o_idx * 2) % len(all_products)]
        p2 = all_products[(o_idx * 2 + 5) % len(all_products)]
        qty1 = 1 + (o_idx % 2)
        qty2 = 1

        sub = (p1.effective_price * qty1 + p2.effective_price * qty2).quantize(Decimal("0.01"))
        disc = Decimal("10.00") if o_idx % 4 == 0 else Decimal("0.00")
        taxable = max(Decimal("0.00"), sub - disc)
        tax = (taxable * Decimal("0.08")).quantize(Decimal("0.01"))
        ship_cost = Decimal("0.00") if taxable >= Decimal("100.00") else Decimal("9.99")
        tot = (taxable + tax + ship_cost).quantize(Decimal("0.01"))

        placed_time = now - timedelta(days=(19 - o_idx) // 2, hours=o_idx)
        st = order_statuses[o_idx]
        ord_ref = f"NXC-202612-{1001 + o_idx}"
        pay_ref = f"PAY-SEED-{1001 + o_idx}" if st != "pending_payment" else None

        order = Order(
            order_reference=ord_ref,
            user_id=cust.id,
            status=st,
            currency="USD",
            subtotal=sub,
            discount_amount=disc,
            tax_amount=tax,
            shipping_amount=ship_cost,
            total_amount=tot,
            coupon_id=created_coupons[0].id if disc > 0 else None,
            coupon_code_snapshot="WELCOME10" if disc > 0 else None,
            shipping_method="standard",
            shipping_address_snapshot=addr_snap,
            billing_address_snapshot=addr_snap,
            payment_reference=pay_ref,
            placed_at=placed_time,
            paid_at=placed_time + timedelta(minutes=4) if st not in ("pending_payment", "canceled") else None,
            canceled_at=placed_time + timedelta(hours=1) if st == "canceled" else None,
            cancellation_reason="Customer changed configuration before fulfillment" if st == "canceled" else None,
            created_at=placed_time,
            updated_at=placed_time,
        )
        db.add(order)
        db.flush()

        for prod_item, q_item in ((p1, qty1), (p2, qty2)):
            i_tax = (prod_item.effective_price * q_item * Decimal("0.08")).quantize(Decimal("0.01"))
            db.add(
                OrderItem(
                    order_id=order.id,
                    product_id=prod_item.id,
                    sku_snapshot=prod_item.sku,
                    product_name_snapshot=prod_item.name,
                    quantity=q_item,
                    unit_price=prod_item.effective_price,
                    tax_rate=Decimal("0.0800"),
                    tax_amount=i_tax,
                    discount_amount=Decimal("0.00"),
                    line_total=(prod_item.effective_price * q_item + i_tax).quantize(Decimal("0.01")),
                )
            )
            prod_item.sold_count += q_item

        db.add(
            OrderStatusHistory(
                order_id=order.id,
                from_status=None,
                to_status=st,
                note="Historical order seeded",
                actor_id=cust.id,
                created_at=placed_time,
            )
        )
        trk_num = f"NXTRK-SEED{1001 + o_idx}" if st in ("shipped", "delivered", "return_requested") else None
        db.add(
            Shipment(
                order_id=order.id,
                carrier="NexaExpress Sandbox Logistics",
                service_level="standard",
                tracking_number=trk_num,
                status="delivered" if st == "delivered" else ("in_transit" if st == "shipped" else "preparing"),
                shipping_cost=ship_cost,
                shipped_at=placed_time + timedelta(hours=6) if trk_num else None,
                delivered_at=placed_time + timedelta(days=2) if st == "delivered" else None,
                tracking_events=[
                    {
                        "timestamp": placed_time.isoformat(),
                        "status": st,
                        "location": "Regional Fulfillment Center",
                        "description": f"Order {ord_ref} processed",
                    }
                ]
                if trk_num
                else [],
            )
        )

        if disc > 0:
            created_coupons[0].usage_count += 1
            db.add(
                CouponUsage(
                    coupon_id=created_coupons[0].id,
                    user_id=cust.id,
                    order_id=order.id,
                    discount_amount=disc,
                )
            )

        if st not in ("pending_payment", "canceled"):
            pm_status = (
                "refunded"
                if st == "refunded"
                else ("partially_refunded" if st == "partially_refunded" else "succeeded")
            )
            ref_amt = tot if st == "refunded" else (Decimal("25.00") if st == "partially_refunded" else Decimal("0.00"))
            pm = Payment(
                payment_reference=pay_ref or f"PAY-SEED-{1001 + o_idx}",
                order_id=order.id,
                user_id=cust.id,
                provider="mock",
                provider_session_id=f"cs_seed_{1001 + o_idx}",
                provider_payment_intent_id=f"pi_seed_{1001 + o_idx}",
                status=pm_status,
                amount=tot,
                refunded_amount=ref_amt,
                currency="USD",
                paid_at=placed_time + timedelta(minutes=4),
                created_at=placed_time,
                updated_at=placed_time,
            )
            db.add(pm)
            db.flush()
            db.add(
                PaymentTransaction(
                    payment_id=pm.id,
                    transaction_type="charge",
                    provider_transaction_id=f"ch_seed_{1001 + o_idx}",
                    amount=tot,
                    currency="USD",
                    status="succeeded",
                    raw_response={"seeded": True},
                    created_at=placed_time,
                )
            )
            db.add(
                PaymentEvent(
                    payment_id=pm.id,
                    provider="mock",
                    provider_event_id=f"evt_seed_{1001 + o_idx}",
                    event_type="payment_intent.succeeded",
                    payload={"id": f"evt_seed_{1001 + o_idx}"},
                    processed=True,
                    processed_at=placed_time,
                )
            )
            ensure_order_invoice(db, order)
            created_payments.append(pm)

            if ref_amt > 0:
                rfd = Refund(
                    refund_reference=f"RFD-SEED-{1001 + o_idx}",
                    payment_id=pm.id,
                    order_id=order.id,
                    amount=ref_amt,
                    currency="USD",
                    reason="Approved customer return refund",
                    status="succeeded",
                    provider_refund_id=f"re_seed_{1001 + o_idx}",
                    initiated_by=admin_users[0].id,
                    processed_at=placed_time + timedelta(days=1),
                )
                db.add(rfd)
                db.flush()
                db.add(
                    RefundTransaction(
                        refund_id=rfd.id,
                        provider_transaction_id=f"re_seed_{1001 + o_idx}",
                        amount=ref_amt,
                        currency="USD",
                        status="succeeded",
                        raw_response={"seeded": True},
                    )
                )

        created_orders.append(order)

    # 8. Return Requests (5)
    return_configs = [
        (created_orders[16], "requested", "Item sizing ran slightly small"),
        (created_orders[17], "requested", "Ordered wrong color variant"),
        (created_orders[0], "approved", "Packaging dented in transit"),
        (created_orders[1], "inspected", "Accessory compatibility mismatch"),
        (created_orders[19], "refunded", "Defective power adapter replaced & refunded"),
    ]
    for r_idx, (t_ord, r_stat, r_reason) in enumerate(return_configs, start=1):
        first_oi = t_ord.items[0]
        req_amt = (Decimal(first_oi.line_total) / Decimal(first_oi.quantity)).quantize(Decimal("0.01"))
        ret = ReturnRequest(
            return_reference=f"RET-SEED-0{r_idx}",
            order_id=t_ord.id,
            user_id=t_ord.user_id,
            status=r_stat,
            reason=r_reason,
            customer_notes="Requesting return authorization under 30-day policy.",
            requested_refund_amount=req_amt,
            approved_refund_amount=req_amt if r_stat != "requested" else None,
            reviewed_by=admin_users[0].id if r_stat != "requested" else None,
            reviewed_at=now if r_stat != "requested" else None,
        )
        db.add(ret)
        db.flush()
        db.add(
            ReturnItem(
                return_request_id=ret.id,
                order_item_id=first_oi.id,
                quantity=1,
                reason=r_reason,
                refund_amount=req_amt,
            )
        )

    # 9. Product Reviews (32 >= 30 required)
    review_headlines = [
        (5, "Exceptional build quality and finish", "Exceeded expectations right out of the box. Daily workflow is noticeably smoother."),
        (4, "Reliable performance and fast delivery", "Solid construction and accurate specs. Arrived two days ahead of schedule."),
        (5, "Best value in its category", "Compared three competing brands and NexaCommerce delivered the best overall package."),
        (4, "Thoughtful ergonomics and clean design", "Well-balanced and intuitive to set up. Highly recommended for everyday use."),
    ]
    touched_product_ids: set[int] = set()
    for rv_idx in range(32):
        prod = all_products[rv_idx % 25]
        cust = customer_users[rv_idx % len(customer_users)]
        stars, title, body = review_headlines[rv_idx % len(review_headlines)]
        db.add(
            ProductReview(
                product_id=prod.id,
                user_id=cust.id,
                rating=stars,
                title=title,
                content=body,
                moderation_status="pending" if rv_idx >= 30 else "approved",
                is_verified_purchase=(rv_idx % 2 == 0),
            )
        )
        touched_product_ids.add(prod.id)
    db.flush()
    for pid in touched_product_ids:
        recalculate_product_rating(db, pid)

    # 10. Support Tickets (10)
    ticket_specs = [
        ("shipping_issues", "medium", "open", "Delivery carrier gate access code update"),
        ("product_issues", "low", "in_progress", "Firmware update instructions for ThunderDock"),
        ("returns", "medium", "waiting_customer", "Return shipping label confirmation"),
        ("payment_issues", "high", "resolved", "Duplicate authorization hold inquiry"),
        ("account_issues", "low", "closed", "Updating billing company tax ID on invoice"),
        ("refunds", "medium", "open", "Timeline for partial refund settlement"),
        ("general_inquiries", "low", "in_progress", "Bulk educational discount availability"),
        ("shipping_issues", "high", "open", "Expedited upgrade request prior to dispatch"),
        ("product_issues", "medium", "resolved", "Replacement USB-C braided cable"),
        ("general_inquiries", "low", "closed", "Warranty registration confirmation"),
    ]
    for t_idx, (t_cat, t_prio, t_stat, t_subj) in enumerate(ticket_specs, start=1):
        cust = customer_users[(t_idx - 1) % len(customer_users)]
        tkt = SupportTicket(
            ticket_number=f"TKT-SEED-{100 + t_idx}",
            user_id=cust.id,
            assigned_to=admin_users[0].id if t_stat != "open" else None,
            category=t_cat,
            priority=t_prio,
            status=t_stat,
            subject=t_subj,
            closed_at=now if t_stat == "closed" else None,
        )
        db.add(tkt)
        db.flush()
        db.add(
            SupportMessage(
                ticket_id=tkt.id,
                sender_id=cust.id,
                is_staff_reply=False,
                message=f"Hello NexaCommerce Support, I need assistance regarding: {t_subj}.",
            )
        )
        if t_stat != "open":
            db.add(
                SupportMessage(
                    ticket_id=tkt.id,
                    sender_id=admin_users[0].id,
                    is_staff_reply=True,
                    message="Thank you for contacting NexaCommerce Support. We have reviewed your account and updated your request.",
                )
            )

    # 11. Representative Audit Log Entries
    record_audit_event(
        db,
        action_type="system.seed_initialized",
        resource_type="database",
        actor=superadmin,
        metadata={
            "products": len(all_products),
            "variants": len(all_variants),
            "orders": len(created_orders),
            "payments": len(created_payments),
        },
    )
    record_audit_event(
        db,
        action_type="superadmin.settings_verified",
        resource_type="application_settings",
        actor=superadmin,
        metadata={"environment": settings.APP_ENV},
    )

    db.commit()
    return {
        "superadmins": 1,
        "admins": len(admin_users),
        "customers": len(customer_users),
        "categories": len(CATEGORY_CATALOG),
        "products": len(all_products),
        "variants": len(all_variants),
        "orders": len(created_orders),
        "payments": len(created_payments),
        "coupons": len(created_coupons),
        "returns": len(return_configs),
        "reviews": 32,
        "support_tickets": len(ticket_specs),
    }


if __name__ == "__main__":
    with SessionLocal() as session:
        summary = seed_database(session)
        print("NexaCommerce seed summary:", summary)
