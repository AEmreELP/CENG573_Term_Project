from datetime import datetime, timezone
import hmac
import os
from pathlib import Path
import re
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

from werkzeug.serving import WSGIRequestHandler


class HardenedRequestHandler(WSGIRequestHandler):
    server_version = "AppServer"
    sys_version = ""

    def version_string(self):
        return "AppServer"


WSGIRequestHandler.version_string = lambda self: "AppServer"

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DB_PATH = BASE_DIR / "store.db"
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MAX_ITEM_QUANTITY = 99

VALID_PAYMENT_METHODS = (
    "Simulated Card (Demo)",
    "Simulated Bank Transfer (Demo)",
    "Cash on Delivery (Demo)",
)

INITIAL_PRODUCTS = [
    (
        "Wireless Mechanical Keyboard",
        "Compact 75% tactile mechanical keyboard with USB-C and Bluetooth.",
        8999,
        15,
    ),
    (
        "Noise-Cancelling Headphones",
        "Over-ear wireless headphones with 30-hour battery life.",
        14950,
        10,
    ),
    (
        "4K USB-C Monitor Hub",
        "7-in-1 aluminum USB-C hub with HDMI, Ethernet, and SD reader.",
        4400,
        25,
    ),
    (
        "Canvas Laptop Backpack",
        "Water-resistant backpack with padded 16-inch laptop sleeve.",
        6495,
        12,
    ),
    (
        "LED Architect Desk Lamp",
        "Adjustable aluminum desk lamp with warm-to-cool dimmer.",
        5200,
        18,
    ),
    (
        "Insulated Stainless Mug",
        "Double-wall vacuum insulated 450 ml desk mug with lid.",
        2490,
        30,
    ),
]


def format_cents(cents):
    return f"${int(cents) / 100:,.2f}"


def utc_timestamp():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def parse_int_field(raw_val):
    if raw_val is None:
        return None
    text = str(raw_val).strip()
    if not text:
        return None
    try:
        return int(text)
    except ValueError:
        return None


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("FLASK_SECRET_KEY") or secrets.token_hex(32),
        DATABASE=str(DEFAULT_DB_PATH),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        CSRF_ENABLED=True,
        SEED_INITIAL_PRODUCTS=True,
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
        try:
            db.execute("PRAGMA foreign_keys = ON")
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS products (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    description TEXT NOT NULL,
                    price_cents INTEGER NOT NULL CHECK (price_cents >= 0),
                    stock_quantity INTEGER NOT NULL CHECK (stock_quantity >= 0)
                )
                """
            )
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS cart_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    cart_token TEXT NOT NULL,
                    product_id INTEGER NOT NULL,
                    quantity INTEGER NOT NULL CHECK (quantity > 0),
                    UNIQUE (cart_token, product_id),
                    FOREIGN KEY (product_id) REFERENCES products (id) ON DELETE CASCADE
                )
                """
            )
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS orders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    customer_name TEXT NOT NULL,
                    customer_email TEXT NOT NULL,
                    shipping_address TEXT NOT NULL,
                    payment_method TEXT NOT NULL,
                    total_cents INTEGER NOT NULL CHECK (total_cents >= 0),
                    status TEXT NOT NULL DEFAULT 'Confirmed (Simulated)',
                    created_at TEXT NOT NULL
                )
                """
            )
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS order_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    order_id INTEGER NOT NULL,
                    product_id INTEGER NOT NULL,
                    product_name TEXT NOT NULL,
                    unit_price_cents INTEGER NOT NULL CHECK (unit_price_cents >= 0),
                    quantity INTEGER NOT NULL CHECK (quantity > 0),
                    subtotal_cents INTEGER NOT NULL CHECK (subtotal_cents >= 0),
                    FOREIGN KEY (order_id) REFERENCES orders (id) ON DELETE CASCADE,
                    FOREIGN KEY (product_id) REFERENCES products (id)
                )
                """
            )
            if app.config.get("SEED_INITIAL_PRODUCTS", True):
                existing = db.execute("SELECT COUNT(*) FROM products").fetchone()[0]
                if existing == 0:
                    db.executemany(
                        """
                        INSERT INTO products (name, description, price_cents, stock_quantity)
                        VALUES (?, ?, ?, ?)
                        """,
                        INITIAL_PRODUCTS,
                    )
            db.commit()
        finally:
            db.close()

    init_db()

    def get_cart_token():
        token = session.get("cart_token")
        if not token:
            token = secrets.token_hex(16)
            session["cart_token"] = token
        return token

    def generate_csrf_token():
        token = session.get("_csrf_token")
        if not token:
            token = secrets.token_hex(16)
            session["_csrf_token"] = token
        return token

    app.jinja_env.globals["csrf_token"] = generate_csrf_token

    def get_cart_summary():
        token = session.get("cart_token")
        if not token:
            return [], 0, 0

        rows = (
            get_db()
            .execute(
                """
                SELECT
                    ci.product_id,
                    ci.quantity,
                    p.name,
                    p.description,
                    p.price_cents,
                    p.stock_quantity,
                    (ci.quantity * p.price_cents) AS subtotal_cents
                FROM cart_items AS ci
                JOIN products AS p ON p.id = ci.product_id
                WHERE ci.cart_token = ?
                ORDER BY ci.id ASC
                """,
                (token,),
            )
            .fetchall()
        )
        total_cents = sum(row["subtotal_cents"] for row in rows)
        total_units = sum(row["quantity"] for row in rows)
        return rows, total_cents, total_units

    @app.context_processor
    def inject_cart_badge():
        _, total_cents, total_units = get_cart_summary()
        return {
            "nav_cart_units": total_units,
            "nav_cart_total_cents": total_cents,
        }

    @app.before_request
    def verify_csrf():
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

    @app.errorhandler(404)
    def not_found_error(error):
        return render_template("404.html"), 404

    def validate_checkout_form(form):
        errors = {}
        customer_name = (form.get("customer_name") or "").strip()
        customer_email = (form.get("customer_email") or "").strip().lower()
        shipping_address = (form.get("shipping_address") or "").strip()
        payment_method = (form.get("payment_method") or "").strip()

        if not customer_name:
            errors["customer_name"] = "Full name is required."
        elif len(customer_name) < 2 or len(customer_name) > 100:
            errors["customer_name"] = "Full name must be between 2 and 100 characters."

        if not customer_email:
            errors["customer_email"] = "Email address is required."
        elif len(customer_email) > 120 or not EMAIL_PATTERN.match(customer_email):
            errors["customer_email"] = (
                "Enter a valid email address (for example, name@example.com)."
            )

        if not shipping_address:
            errors["shipping_address"] = "Shipping address is required."
        elif len(shipping_address) < 5 or len(shipping_address) > 300:
            errors["shipping_address"] = (
                "Shipping address must be between 5 and 300 characters."
            )

        if payment_method not in VALID_PAYMENT_METHODS:
            errors["payment_method"] = "Select one of the simulated payment options."

        cleaned = {
            "customer_name": customer_name,
            "customer_email": customer_email,
            "shipping_address": shipping_address,
            "payment_method": (
                payment_method
                if payment_method in VALID_PAYMENT_METHODS
                else VALID_PAYMENT_METHODS[0]
            ),
        }
        return cleaned, errors

    @app.get("/")
    def shop():
        products = (
            get_db()
            .execute(
                """
                SELECT id, name, description, price_cents, stock_quantity
                FROM products
                ORDER BY id ASC
                """
            )
            .fetchall()
        )
        return render_template("shop.html", products=products)

    @app.post("/cart/add")
    def add_to_cart():
        product_id = parse_int_field(request.form.get("product_id"))
        quantity = parse_int_field(request.form.get("quantity", "1"))

        if product_id is None or quantity is None or quantity < 1 or quantity > MAX_ITEM_QUANTITY:
            flash(
                f"Quantity must be a whole number between 1 and {MAX_ITEM_QUANTITY}.",
                "danger",
            )
            products = (
                get_db()
                .execute(
                    "SELECT id, name, description, price_cents, stock_quantity FROM products ORDER BY id ASC"
                )
                .fetchall()
            )
            return render_template("shop.html", products=products), 400

        db = get_db()
        product = db.execute(
            "SELECT id, name, stock_quantity FROM products WHERE id = ?",
            (product_id,),
        ).fetchone()
        if product is None:
            abort(404)

        cart_token = get_cart_token()
        existing = db.execute(
            "SELECT id, quantity FROM cart_items WHERE cart_token = ? AND product_id = ?",
            (cart_token, product_id),
        ).fetchone()

        current_qty = existing["quantity"] if existing else 0
        desired_qty = current_qty + quantity

        if product["stock_quantity"] <= 0:
            flash(f"'{product['name']}' is currently out of stock.", "danger")
            products = db.execute(
                "SELECT id, name, description, price_cents, stock_quantity FROM products ORDER BY id ASC"
            ).fetchall()
            return render_template("shop.html", products=products), 400

        if desired_qty > product["stock_quantity"]:
            flash(
                f"Cannot add {quantity} unit(s) of '{product['name']}'. Only {product['stock_quantity']} available (you already have {current_qty} in your cart).",
                "danger",
            )
            products = db.execute(
                "SELECT id, name, description, price_cents, stock_quantity FROM products ORDER BY id ASC"
            ).fetchall()
            return render_template("shop.html", products=products), 400

        if desired_qty > MAX_ITEM_QUANTITY:
            flash(
                f"Maximum quantity per product is {MAX_ITEM_QUANTITY}.",
                "danger",
            )
            products = db.execute(
                "SELECT id, name, description, price_cents, stock_quantity FROM products ORDER BY id ASC"
            ).fetchall()
            return render_template("shop.html", products=products), 400

        if existing:
            db.execute(
                "UPDATE cart_items SET quantity = ? WHERE id = ?",
                (desired_qty, existing["id"]),
            )
        else:
            db.execute(
                """
                INSERT INTO cart_items (cart_token, product_id, quantity)
                VALUES (?, ?, ?)
                """,
                (cart_token, product_id, quantity),
            )
        db.commit()

        flash(f"Added {quantity} x '{product['name']}' to your cart.", "success")
        return redirect(url_for("view_cart"))

    @app.get("/cart")
    def view_cart():
        items, total_cents, total_units = get_cart_summary()
        return render_template(
            "cart.html",
            items=items,
            total_cents=total_cents,
            total_units=total_units,
            error=None,
        )

    @app.post("/cart/update/<int:product_id>")
    def update_cart_item(product_id):
        quantity = parse_int_field(request.form.get("quantity"))
        if quantity is None or quantity < 0 or quantity > MAX_ITEM_QUANTITY:
            items, total_cents, total_units = get_cart_summary()
            return (
                render_template(
                    "cart.html",
                    items=items,
                    total_cents=total_cents,
                    total_units=total_units,
                    error=f"Quantity must be a whole integer between 0 and {MAX_ITEM_QUANTITY}.",
                ),
                400,
            )

        cart_token = get_cart_token()
        db = get_db()
        existing = db.execute(
            "SELECT id FROM cart_items WHERE cart_token = ? AND product_id = ?",
            (cart_token, product_id),
        ).fetchone()
        if existing is None:
            abort(404)

        if quantity == 0:
            db.execute("DELETE FROM cart_items WHERE id = ?", (existing["id"],))
            db.commit()
            flash("Item removed from cart.", "info")
            return redirect(url_for("view_cart"))

        product = db.execute(
            "SELECT name, stock_quantity FROM products WHERE id = ?",
            (product_id,),
        ).fetchone()
        if product is None:
            abort(404)

        if quantity > product["stock_quantity"]:
            items, total_cents, total_units = get_cart_summary()
            return (
                render_template(
                    "cart.html",
                    items=items,
                    total_cents=total_cents,
                    total_units=total_units,
                    error=(
                        f"Only {product['stock_quantity']} unit(s) of '{product['name']}' are available in stock."
                    ),
                ),
                400,
            )

        db.execute(
            "UPDATE cart_items SET quantity = ? WHERE id = ?",
            (quantity, existing["id"]),
        )
        db.commit()
        flash(f"Updated quantity for '{product['name']}'.", "success")
        return redirect(url_for("view_cart"))

    @app.post("/cart/remove/<int:product_id>")
    def remove_cart_item(product_id):
        cart_token = get_cart_token()
        db = get_db()
        db.execute(
            "DELETE FROM cart_items WHERE cart_token = ? AND product_id = ?",
            (cart_token, product_id),
        )
        db.commit()
        flash("Product removed from your cart.", "secondary")
        return redirect(url_for("view_cart"))

    @app.route("/checkout", methods=["GET", "POST"])
    def checkout():
        items, total_cents, total_units = get_cart_summary()
        if not items:
            flash("Your shopping cart is empty. Add products before checking out.", "warning")
            return redirect(url_for("shop"))

        default_form = {
            "customer_name": "",
            "customer_email": "",
            "shipping_address": "",
            "payment_method": VALID_PAYMENT_METHODS[0],
        }

        if request.method == "GET":
            return render_template(
                "checkout.html",
                items=items,
                total_cents=total_cents,
                total_units=total_units,
                payment_methods=VALID_PAYMENT_METHODS,
                form_data=default_form,
                errors={},
            )

        cleaned, errors = validate_checkout_form(request.form)
        if errors:
            return (
                render_template(
                    "checkout.html",
                    items=items,
                    total_cents=total_cents,
                    total_units=total_units,
                    payment_methods=VALID_PAYMENT_METHODS,
                    form_data=cleaned,
                    errors=errors,
                ),
                400,
            )

        db = get_db()
        cart_token = get_cart_token()
        db.commit()
        db.execute("BEGIN IMMEDIATE")
        try:
            fresh_items = db.execute(
                """
                SELECT
                    ci.product_id,
                    ci.quantity,
                    p.name,
                    p.price_cents,
                    p.stock_quantity
                FROM cart_items AS ci
                JOIN products AS p ON p.id = ci.product_id
                WHERE ci.cart_token = ?
                ORDER BY ci.id ASC
                """,
                (cart_token,),
            ).fetchall()

            if not fresh_items:
                db.rollback()
                flash("Your shopping cart is empty.", "warning")
                return redirect(url_for("shop"))

            for item in fresh_items:
                if item["quantity"] > item["stock_quantity"]:
                    db.rollback()
                    errors["stock"] = (
                        f"Insufficient stock for '{item['name']}' (requested {item['quantity']}, available {item['stock_quantity']})."
                    )
                    items_now, total_now, units_now = get_cart_summary()
                    return (
                        render_template(
                            "checkout.html",
                            items=items_now,
                            total_cents=total_now,
                            total_units=units_now,
                            payment_methods=VALID_PAYMENT_METHODS,
                            form_data=cleaned,
                            errors=errors,
                        ),
                        400,
                    )

            computed_total_cents = sum(
                item["quantity"] * item["price_cents"] for item in fresh_items
            )
            created_at = utc_timestamp()

            cur = db.execute(
                """
                INSERT INTO orders (
                    customer_name,
                    customer_email,
                    shipping_address,
                    payment_method,
                    total_cents,
                    status,
                    created_at
                )
                VALUES (?, ?, ?, ?, ?, 'Confirmed (Simulated)', ?)
                """,
                (
                    cleaned["customer_name"],
                    cleaned["customer_email"],
                    cleaned["shipping_address"],
                    cleaned["payment_method"],
                    computed_total_cents,
                    created_at,
                ),
            )
            order_id = cur.lastrowid

            for item in fresh_items:
                subtotal = item["quantity"] * item["price_cents"]
                db.execute(
                    """
                    INSERT INTO order_items (
                        order_id,
                        product_id,
                        product_name,
                        unit_price_cents,
                        quantity,
                        subtotal_cents
                    )
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        order_id,
                        item["product_id"],
                        item["name"],
                        item["price_cents"],
                        item["quantity"],
                        subtotal,
                    ),
                )
                db.execute(
                    "UPDATE products SET stock_quantity = stock_quantity - ? WHERE id = ?",
                    (item["quantity"], item["product_id"]),
                )

            db.execute("DELETE FROM cart_items WHERE cart_token = ?", (cart_token,))
            db.commit()
        except Exception:
            db.rollback()
            raise

        flash(f"Order #{order_id} placed using simulated checkout!", "success")
        return redirect(url_for("order_detail", order_id=order_id))

    @app.get("/orders")
    def list_orders():
        orders = (
            get_db()
            .execute(
                """
                SELECT
                    o.id,
                    o.customer_name,
                    o.customer_email,
                    o.payment_method,
                    o.total_cents,
                    o.status,
                    o.created_at,
                    COALESCE(SUM(oi.quantity), 0) AS total_units
                FROM orders AS o
                LEFT JOIN order_items AS oi ON oi.order_id = o.id
                GROUP BY o.id
                ORDER BY o.id DESC
                """
            )
            .fetchall()
        )
        return render_template("orders.html", orders=orders)

    @app.get("/orders/<int:order_id>")
    def order_detail(order_id):
        db = get_db()
        order = db.execute(
            """
            SELECT
                id,
                customer_name,
                customer_email,
                shipping_address,
                payment_method,
                total_cents,
                status,
                created_at
            FROM orders
            WHERE id = ?
            """,
            (order_id,),
        ).fetchone()
        if order is None:
            abort(404)

        order_items = db.execute(
            """
            SELECT
                product_id,
                product_name,
                unit_price_cents,
                quantity,
                subtotal_cents
            FROM order_items
            WHERE order_id = ?
            ORDER BY id ASC
            """,
            (order_id,),
        ).fetchall()

        return render_template(
            "order_detail.html",
            order=order,
            order_items=order_items,
        )

    return app


app = create_app()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5001))
    app.run(host="127.0.0.1", port=port, debug=False, request_handler=HardenedRequestHandler)
