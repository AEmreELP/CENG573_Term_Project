from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from functools import wraps
import hmac
import os
from pathlib import Path
import secrets
import sqlite3
from flask import (
    Flask,
    abort,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

from werkzeug.serving import WSGIRequestHandler


class HardenedRequestHandler(WSGIRequestHandler):
    server_version = "AppServer"
    sys_version = ""

    def version_string(self):
        return "AppServer"


WSGIRequestHandler.version_string = lambda self: "AppServer"

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DB_PATH = BASE_DIR / "admin_panel.db"

ROLE_ADMIN = "Admin"
ROLE_CUSTOMER = "Customer"

VALID_ORDER_STATUSES = (
    "Pending",
    "Processing",
    "Shipped",
    "Delivered",
    "Cancelled",
)

MAX_PRICE = Decimal("1000000000.00")
MAX_STOCK = 1_000_000_000

SAMPLE_CUSTOMERS = [
    ("elif_kaya", "elif.kaya@example.com", "Elif Kaya"),
    ("mert_demir", "mert.demir@example.com", "Mert Demir"),
    ("zeynep_arslan", "zeynep.arslan@example.com", "Zeynep Arslan"),
]

SAMPLE_PRODUCTS = [
    (
        "Wireless Mechanical Keyboard",
        "Electronics",
        "Compact 75% tactile mechanical keyboard with USB-C and Bluetooth.",
        8999,
        18,
    ),
    (
        "Noise-Cancelling Headphones",
        "Electronics",
        "Over-ear wireless headphones with 30-hour battery life.",
        14950,
        12,
    ),
    (
        "Canvas Laptop Backpack",
        "Accessories",
        "Water-resistant backpack with padded 16-inch laptop compartment.",
        6495,
        24,
    ),
    (
        "LED Architect Desk Lamp",
        "Home & Office",
        "Adjustable aluminum desk lamp with warm-to-cool dimmer.",
        5200,
        15,
    ),
]


def utc_timestamp():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def format_cents(cents):
    return f"${int(cents) / 100:,.2f}"


def cents_to_input_str(cents):
    return f"{int(cents) / 100:.2f}"


def parse_price_to_cents(raw_price):
    text = (raw_price or "").strip()
    if not text:
        return None, "Price is required."
    try:
        dec = Decimal(text)
    except InvalidOperation:
        return None, "Enter a valid decimal price (for example, 29.99)."

    if not dec.is_finite():
        return None, "Price must be a finite number."
    if dec < Decimal("0"):
        return None, "Price cannot be negative."
    if dec > MAX_PRICE:
        return None, "Price exceeds the maximum allowed amount."
    if dec.as_tuple().exponent < -2:
        return None, "Price can have at most 2 decimal places."

    cents = int((dec.quantize(Decimal("0.01")) * 100).to_integral_value())
    return cents, None


def parse_stock_quantity(raw_stock):
    text = (raw_stock or "").strip()
    if not text:
        return None, "Stock quantity is required."
    try:
        val = int(text)
    except ValueError:
        return None, "Stock quantity must be a whole integer."

    if val < 0:
        return None, "Stock quantity cannot be negative."
    if val > MAX_STOCK:
        return None, "Stock quantity exceeds the maximum allowed value."
    return val, None


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("FLASK_SECRET_KEY") or secrets.token_hex(32),
        DATABASE=str(DEFAULT_DB_PATH),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        CSRF_ENABLED=True,
        SKIP_BOOTSTRAP=False,
    )

    if test_config is not None:
        app.config.update(test_config)

    app.jinja_env.filters["cents"] = format_cents

    def get_db():
        if "db" not in g:
            conn = sqlite3.connect(app.config["DATABASE"])
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            g.db = conn
        return g.db

    @app.teardown_appcontext
    def close_db(exception=None):
        db = g.pop("db", None)
        if db is not None:
            db.close()

    def init_db():
        db = sqlite3.connect(app.config["DATABASE"])
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys = ON")
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    full_name TEXT NOT NULL DEFAULT '',
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL CHECK (role IN ('Admin', 'Customer')),
                    created_at TEXT NOT NULL
                )
                """
            )
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS products (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    category TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    price_cents INTEGER NOT NULL CHECK (price_cents >= 0),
                    stock_quantity INTEGER NOT NULL CHECK (stock_quantity >= 0),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS orders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    shipping_address TEXT NOT NULL,
                    total_cents INTEGER NOT NULL CHECK (total_cents >= 0),
                    status TEXT NOT NULL
                        CHECK (status IN ('Pending', 'Processing', 'Shipped', 'Delivered', 'Cancelled')),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users (id)
                )
                """
            )
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS order_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    order_id INTEGER NOT NULL,
                    product_name TEXT NOT NULL,
                    unit_price_cents INTEGER NOT NULL CHECK (unit_price_cents >= 0),
                    quantity INTEGER NOT NULL CHECK (quantity > 0),
                    subtotal_cents INTEGER NOT NULL CHECK (subtotal_cents >= 0),
                    FOREIGN KEY (order_id) REFERENCES orders (id) ON DELETE CASCADE
                )
                """
            )

            if not app.config.get("SKIP_BOOTSTRAP", False):
                now = utc_timestamp()
                admin_username = (os.environ.get("ADMIN_USERNAME") or "admin").strip()
                admin_email = (
                    os.environ.get("ADMIN_EMAIL") or "admin@example.com"
                ).strip().lower()
                env_admin_password = os.environ.get("ADMIN_PASSWORD")

                if env_admin_password:
                    existing_admin = db.execute(
                        "SELECT id FROM users WHERE LOWER(username) = LOWER(?)",
                        (admin_username,),
                    ).fetchone()
                    pw_hash = generate_password_hash(env_admin_password)
                    if existing_admin is not None:
                        db.execute(
                            "UPDATE users SET password_hash = ?, role = ? WHERE id = ?",
                            (pw_hash, ROLE_ADMIN, existing_admin["id"]),
                        )
                    else:
                        db.execute(
                            """
                            INSERT INTO users (username, email, full_name, password_hash, role, created_at)
                            VALUES (?, ?, 'Store Administrator', ?, ?, ?)
                            """,
                            (admin_username, admin_email, pw_hash, ROLE_ADMIN, now),
                        )
                else:
                    admin_exists = db.execute(
                        "SELECT 1 FROM users WHERE role = ? LIMIT 1",
                        (ROLE_ADMIN,),
                    ).fetchone()
                    if admin_exists is None:
                        generated_pw = secrets.token_urlsafe(10)
                        db.execute(
                            """
                            INSERT INTO users (username, email, full_name, password_hash, role, created_at)
                            VALUES (?, ?, 'Store Administrator', ?, ?, ?)
                            """,
                            (
                                admin_username,
                                admin_email,
                                generate_password_hash(generated_pw),
                                ROLE_ADMIN,
                                now,
                            ),
                        )
                        print(
                            "\n[Bootstrap] Created initial Admin account:\n"
                            f"  Username: {admin_username}\n"
                            f"  Email:    {admin_email}\n"
                            f"  Password: {generated_pw}\n"
                            "  (Tip: set ADMIN_PASSWORD before running app.py to specify your own password.)\n"
                        )

                # Seed sample customers, products, and customer orders once if empty
                customer_count = db.execute(
                    "SELECT COUNT(*) FROM users WHERE role = ?",
                    (ROLE_CUSTOMER,),
                ).fetchone()[0]
                if customer_count == 0:
                    for uname, uemail, fname in SAMPLE_CUSTOMERS:
                        db.execute(
                            """
                            INSERT INTO users (username, email, full_name, password_hash, role, created_at)
                            VALUES (?, ?, ?, ?, ?, ?)
                            """,
                            (
                                uname,
                                uemail,
                                fname,
                                generate_password_hash(secrets.token_urlsafe(12)),
                                ROLE_CUSTOMER,
                                now,
                            ),
                        )

                product_count = db.execute(
                    "SELECT COUNT(*) FROM products"
                ).fetchone()[0]
                if product_count == 0:
                    for pname, pcat, pdesc, pprice, pstock in SAMPLE_PRODUCTS:
                        db.execute(
                            """
                            INSERT INTO products (
                                name, category, description, price_cents, stock_quantity, created_at, updated_at
                            )
                            VALUES (?, ?, ?, ?, ?, ?, ?)
                            """,
                            (pname, pcat, pdesc, pprice, pstock, now, now),
                        )

                order_count = db.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
                if order_count == 0:
                    customers = db.execute(
                        "SELECT id FROM users WHERE role = ? ORDER BY id ASC",
                        (ROLE_CUSTOMER,),
                    ).fetchall()
                    if len(customers) >= 3:
                        sample_orders = [
                            (
                                customers[0]["id"],
                                "Ataturk Bulvari No: 45, Cankaya, Ankara",
                                "Pending",
                                [
                                    ("Wireless Mechanical Keyboard", 8999, 1),
                                    ("LED Architect Desk Lamp", 5200, 1),
                                ],
                            ),
                            (
                                customers[1]["id"],
                                "Bagdat Caddesi No: 120, Kadikoy, Istanbul",
                                "Processing",
                                [
                                    ("Noise-Cancelling Headphones", 14950, 1),
                                ],
                            ),
                            (
                                customers[2]["id"],
                                "Kordonboyu Sokak No: 18, Alsancak, Izmir",
                                "Shipped",
                                [
                                    ("Canvas Laptop Backpack", 6495, 2),
                                ],
                            ),
                        ]
                        for cid, addr, st, items in sample_orders:
                            total = sum(unit * qty for _, unit, qty in items)
                            cur = db.execute(
                                """
                                INSERT INTO orders (
                                    user_id, shipping_address, total_cents, status, created_at, updated_at
                                )
                                VALUES (?, ?, ?, ?, ?, ?)
                                """,
                                (cid, addr, total, st, now, now),
                            )
                            oid = cur.lastrowid
                            for item_name, unit_cents, qty in items:
                                db.execute(
                                    """
                                    INSERT INTO order_items (
                                        order_id, product_name, unit_price_cents, quantity, subtotal_cents
                                    )
                                    VALUES (?, ?, ?, ?, ?)
                                    """,
                                    (
                                        oid,
                                        item_name,
                                        unit_cents,
                                        qty,
                                        unit_cents * qty,
                                    ),
                                )

            db.commit()
        finally:
            db.close()

    init_db()

    def generate_csrf_token():
        token = session.get("_csrf_token")
        if not token:
            token = secrets.token_hex(16)
            session["_csrf_token"] = token
        return token

    app.jinja_env.globals["csrf_token"] = generate_csrf_token

    @app.before_request
    def load_admin_and_verify_csrf():
        user_id = session.get("user_id")
        if user_id is None:
            g.user = None
        else:
            g.user = (
                get_db()
                .execute(
                    "SELECT id, username, email, full_name, role FROM users WHERE id = ?",
                    (user_id,),
                )
                .fetchone()
            )
            if g.user is None:
                session.clear()

        if app.config.get("CSRF_ENABLED", True) and request.method == "POST":
            expected_token = session.get("_csrf_token")
            submitted_token = request.form.get("csrf_token") or ""
            if not expected_token or not hmac.compare_digest(
                expected_token, submitted_token
            ):
                abort(400, description="Invalid or missing CSRF token.")

    @app.before_request
    def _assign_csp_nonce():
        if not getattr(g, "csp_nonce", None):
            g.csp_nonce = secrets.token_urlsafe(16)

    @app.context_processor
    def _inject_csp_nonce():
        return {"csp_nonce": getattr(g, "csp_nonce", "")}

    @app.after_request
    def set_security_headers(response):
        nonce = getattr(g, "csp_nonce", "") or secrets.token_urlsafe(16)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = (
            "geolocation=(), microphone=(), camera=(), payment=(), usb=()"
        )
        response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
        response.headers["Cross-Origin-Embedder-Policy"] = "require-corp"
        response.headers["Cross-Origin-Resource-Policy"] = "same-origin"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            f"script-src 'self' 'nonce-{nonce}' https://cdn.jsdelivr.net; "
            "style-src 'self' https://cdn.jsdelivr.net; "
            "img-src 'self' data:; "
            "font-src 'self' https://cdn.jsdelivr.net data:; "
            "connect-src 'self'; "
            "object-src 'none'; "
            "base-uri 'self'; "
            "frame-ancestors 'none'; "
            "form-action 'self'"
        )
        return response

    def admin_required(view):
        @wraps(view)
        def wrapped_view(**kwargs):
            if g.user is None:
                flash("Please sign in as an administrator to continue.", "warning")
                return redirect(url_for("login"))
            if g.user["role"] != ROLE_ADMIN:
                abort(403)
            return view(**kwargs)

        return wrapped_view

    @app.errorhandler(403)
    def forbidden_error(error):
        return render_template("403.html"), 403

    @app.errorhandler(404)
    def not_found_error(error):
        return render_template("404.html"), 404

    def validate_product_form(form):
        errors = {}
        name = (form.get("name") or "").strip()
        category = (form.get("category") or "").strip()
        description = (form.get("description") or "").strip()
        raw_price = (form.get("price") or "").strip()
        raw_stock = (form.get("stock_quantity") or "").strip()

        if not name:
            errors["name"] = "Product name is required."
        elif len(name) > 120:
            errors["name"] = "Product name must be 120 characters or fewer."

        if not category:
            errors["category"] = "Category is required."
        elif len(category) > 60:
            errors["category"] = "Category must be 60 characters or fewer."

        if len(description) > 1000:
            errors["description"] = "Description must be 1000 characters or fewer."

        price_cents, price_err = parse_price_to_cents(raw_price)
        if price_err:
            errors["price"] = price_err

        stock_val, stock_err = parse_stock_quantity(raw_stock)
        if stock_err:
            errors["stock_quantity"] = stock_err

        form_data = {
            "name": name,
            "category": category,
            "description": description,
            "price": raw_price,
            "stock_quantity": raw_stock,
        }
        cleaned = {
            "name": name,
            "category": category,
            "description": description,
            "price_cents": price_cents if price_cents is not None else 0,
            "stock_quantity": stock_val if stock_val is not None else 0,
        }
        return cleaned, form_data, errors

    def fetch_all_products():
        return (
            get_db()
            .execute(
                """
                SELECT id, name, category, description, price_cents, stock_quantity, created_at, updated_at
                FROM products
                ORDER BY id DESC
                """
            )
            .fetchall()
        )

    def fetch_orders_with_items(limit=None):
        db = get_db()
        sql = """
            SELECT
                o.id,
                o.user_id,
                o.shipping_address,
                o.total_cents,
                o.status,
                o.created_at,
                o.updated_at,
                u.username,
                u.email,
                u.full_name
            FROM orders AS o
            JOIN users AS u ON u.id = o.user_id
            ORDER BY o.id DESC
        """
        params = ()
        if limit is not None:
            sql += " LIMIT ?"
            params = (limit,)

        orders = db.execute(sql, params).fetchall()
        items_by_order = {}
        if orders:
            if limit is not None:
                item_rows = db.execute(
                    """
                    SELECT order_id, product_name, unit_price_cents, quantity, subtotal_cents
                    FROM order_items
                    WHERE order_id IN (SELECT id FROM orders ORDER BY id DESC LIMIT ?)
                    ORDER BY id ASC
                    """,
                    (limit,),
                ).fetchall()
            else:
                item_rows = db.execute(
                    """
                    SELECT order_id, product_name, unit_price_cents, quantity, subtotal_cents
                    FROM order_items
                    ORDER BY id ASC
                    """
                ).fetchall()
            for item in item_rows:
                items_by_order.setdefault(item["order_id"], []).append(item)

        return orders, items_by_order

    @app.get("/")
    def index():
        if g.user is not None and g.user["role"] == ROLE_ADMIN:
            return redirect(url_for("dashboard"))
        return redirect(url_for("login"))

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if g.user is not None and g.user["role"] == ROLE_ADMIN:
            return redirect(url_for("dashboard"))

        form_data = {"username": ""}
        errors = {}

        if request.method == "POST":
            identifier = (
                request.form.get("username") or request.form.get("email") or ""
            ).strip()
            password = request.form.get("password") or ""
            form_data = {"username": identifier}

            if not identifier:
                errors["username"] = "Please enter your admin username or email."
            if not password:
                errors.update({"password": "Please enter your password."})

            if not errors:
                user = (
                    get_db()
                    .execute(
                        """
                        SELECT id, username, email, password_hash, role
                        FROM users
                        WHERE LOWER(username) = LOWER(?) OR LOWER(email) = LOWER(?)
                        """,
                        (identifier, identifier),
                    )
                    .fetchone()
                )

                if (
                    user is None
                    or user["role"] != ROLE_ADMIN
                    or not check_password_hash(user["password_hash"], password)
                ):
                    errors["general"] = "Invalid administrator credentials."
                else:
                    session.clear()
                    session["user_id"] = user["id"]
                    flash(f"Signed in as administrator '{user['username']}'.", "success")
                    return redirect(url_for("dashboard"))

            return render_template("login.html", form_data=form_data, errors=errors), 400

        return render_template("login.html", form_data=form_data, errors=errors)

    @app.post("/logout")
    def logout():
        session.clear()
        flash("Signed out of the administration panel.", "info")
        return redirect(url_for("login"))

    @app.get("/dashboard")
    @admin_required
    def dashboard():
        db = get_db()
        stats = {
            "products": db.execute("SELECT COUNT(*) FROM products").fetchone()[0],
            "users": db.execute("SELECT COUNT(*) FROM users").fetchone()[0],
            "orders": db.execute("SELECT COUNT(*) FROM orders").fetchone()[0],
            "active_orders": db.execute(
                "SELECT COUNT(*) FROM orders WHERE status IN ('Pending', 'Processing')"
            ).fetchone()[0],
            "revenue_cents": db.execute(
                "SELECT COALESCE(SUM(total_cents), 0) FROM orders WHERE status != 'Cancelled'"
            ).fetchone()[0],
        }
        recent_orders, items_by_order = fetch_orders_with_items(limit=5)
        return render_template(
            "dashboard.html",
            stats=stats,
            recent_orders=recent_orders,
            items_by_order=items_by_order,
            statuses=VALID_ORDER_STATUSES,
        )

    @app.route("/products", methods=["GET", "POST"])
    @admin_required
    def manage_products():
        default_form = {
            "name": "",
            "category": "",
            "description": "",
            "price": "",
            "stock_quantity": "",
        }

        if request.method == "POST":
            cleaned, form_data, errors = validate_product_form(request.form)
            if errors:
                return (
                    render_template(
                        "products.html",
                        products=fetch_all_products(),
                        form_data=form_data,
                        errors=errors,
                    ),
                    400,
                )

            now = utc_timestamp()
            db = get_db()
            db.execute(
                """
                INSERT INTO products (
                    name, category, description, price_cents, stock_quantity, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    cleaned["name"],
                    cleaned["category"],
                    cleaned["description"],
                    cleaned["price_cents"],
                    cleaned["stock_quantity"],
                    now,
                    now,
                ),
            )
            db.commit()
            flash(f"Product '{cleaned['name']}' added.", "success")
            return redirect(url_for("manage_products"))

        return render_template(
            "products.html",
            products=fetch_all_products(),
            form_data=default_form,
            errors={},
        )

    @app.route("/products/<int:product_id>/edit", methods=["GET", "POST"])
    @admin_required
    def edit_product(product_id):
        db = get_db()
        product = db.execute(
            """
            SELECT id, name, category, description, price_cents, stock_quantity
            FROM products
            WHERE id = ?
            """,
            (product_id,),
        ).fetchone()
        if product is None:
            abort(404)

        if request.method == "POST":
            cleaned, form_data, errors = validate_product_form(request.form)
            if errors:
                return (
                    render_template(
                        "product_edit.html",
                        product=product,
                        form_data=form_data,
                        errors=errors,
                    ),
                    400,
                )

            now = utc_timestamp()
            db.execute(
                """
                UPDATE products
                SET name = ?, category = ?, description = ?, price_cents = ?, stock_quantity = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    cleaned["name"],
                    cleaned["category"],
                    cleaned["description"],
                    cleaned["price_cents"],
                    cleaned["stock_quantity"],
                    now,
                    product_id,
                ),
            )
            db.commit()
            flash(f"Product '{cleaned['name']}' updated.", "success")
            return redirect(url_for("manage_products"))

        initial_form = {
            "name": product["name"],
            "category": product["category"],
            "description": product["description"],
            "price": cents_to_input_str(product["price_cents"]),
            "stock_quantity": str(product["stock_quantity"]),
        }
        return render_template(
            "product_edit.html",
            product=product,
            form_data=initial_form,
            errors={},
        )

    @app.post("/products/<int:product_id>/delete")
    @admin_required
    def delete_product(product_id):
        db = get_db()
        product = db.execute(
            "SELECT id, name FROM products WHERE id = ?",
            (product_id,),
        ).fetchone()
        if product is None:
            abort(404)

        db.execute("DELETE FROM products WHERE id = ?", (product_id,))
        db.commit()
        flash(f"Product '{product['name']}' deleted.", "secondary")
        return redirect(url_for("manage_products"))

    @app.get("/users")
    @admin_required
    def view_users():
        users = (
            get_db()
            .execute(
                """
                SELECT
                    u.id,
                    u.username,
                    u.email,
                    u.full_name,
                    u.role,
                    u.created_at,
                    COUNT(o.id) AS order_count
                FROM users AS u
                LEFT JOIN orders AS o ON o.user_id = u.id
                GROUP BY u.id
                ORDER BY u.id ASC
                """
            )
            .fetchall()
        )
        return render_template("users.html", users=users)

    @app.get("/orders")
    @admin_required
    def view_orders():
        orders, items_by_order = fetch_orders_with_items()
        return render_template(
            "orders.html",
            orders=orders,
            items_by_order=items_by_order,
            statuses=VALID_ORDER_STATUSES,
            status_error=None,
        )

    @app.post("/orders/<int:order_id>/status")
    @admin_required
    def update_order_status(order_id):
        new_status = (request.form.get("status") or "").strip()
        return_to = (request.form.get("return_to") or "orders").strip()

        if new_status not in VALID_ORDER_STATUSES:
            orders, items_by_order = fetch_orders_with_items()
            return (
                render_template(
                    "orders.html",
                    orders=orders,
                    items_by_order=items_by_order,
                    statuses=VALID_ORDER_STATUSES,
                    status_error="Invalid order status selected.",
                ),
                400,
            )

        db = get_db()
        existing = db.execute(
            "SELECT id FROM orders WHERE id = ?",
            (order_id,),
        ).fetchone()
        if existing is None:
            abort(404)

        now = utc_timestamp()
        db.execute(
            "UPDATE orders SET status = ?, updated_at = ? WHERE id = ?",
            (new_status, now, order_id),
        )
        db.commit()
        flash(f"Order #{order_id} status updated to '{new_status}'.", "success")

        if return_to == "dashboard":
            return redirect(url_for("dashboard"))
        return redirect(url_for("view_orders"))

    return app


app = create_app()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5001))
    app.run(host="127.0.0.1", port=port, debug=False, request_handler=HardenedRequestHandler)
