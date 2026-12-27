import hmac
import os
import re
import secrets
import sqlite3
from decimal import Decimal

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


class QuietWSGIRequestHandler(WSGIRequestHandler):
    def send_response(self, code, message=None):
        self.log_request(code)
        self.send_response_only(code, message)
        self.send_header("Date", self.date_time_string())


WSGIRequestHandler.server_version = ""
WSGIRequestHandler.sys_version = ""
WSGIRequestHandler.send_response = QuietWSGIRequestHandler.send_response

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DB_PATH = os.path.join(BASE_DIR, "store.db")
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

SEED_PRODUCTS = [
    (
        "Noise-Cancelling Headphones",
        "Over-ear wireless headphones with active noise cancellation and 30-hour battery life.",
        199.50,
        15,
        "headphones.svg",
    ),
    (
        "Compact Mechanical Keyboard",
        "75% tactile mechanical keyboard with detachable USB-C cable and double-shot keycaps.",
        89.99,
        20,
        "keyboard.svg",
    ),
    (
        "Canvas Everyday Backpack",
        "Water-resistant 20L backpack with padded laptop compartment and organizer pocket.",
        64.00,
        25,
        "backpack.svg",
    ),
    (
        "Minimalist Field Watch",
        "Stainless-steel analog watch with woven nylon strap and 50m water resistance.",
        129.00,
        12,
        "watch.svg",
    ),
    (
        "Adjustable LED Desk Lamp",
        "Metal desk lamp with three color-temperature settings and touch dimming.",
        45.00,
        30,
        "lamp.svg",
    ),
    (
        "Insulated Ceramic Mug",
        "350 ml stoneware desk mug with comfortable handle and heat-retaining glaze.",
        22.50,
        40,
        "mug.svg",
    ),
]

app = Flask(
    __name__,
    template_folder=os.path.join(BASE_DIR, "templates"),
    static_folder=os.path.join(BASE_DIR, "static"),
)
app.config["SECRET_KEY"] = os.environ.get(
    "SECRET_KEY", "local-academic-prototype-ecom-app2-secret-key"
)
app.config["DATABASE"] = os.environ.get("DATABASE_PATH", DEFAULT_DB_PATH)
app.config["CSRF_ENABLED"] = True


app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = (
    os.environ.get("SESSION_COOKIE_SECURE", "").strip().lower() == "true"
)

CSP_POLICY = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self' https://cdn.jsdelivr.net; "
    "img-src 'self' data:; "
    "font-src 'self'; "
    "connect-src 'self'; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "form-action 'self'; "
    "frame-ancestors 'none'"
)
PERMISSIONS_POLICY = (
    "accelerometer=(), camera=(), geolocation=(), gyroscope=(), "
    "magnetometer=(), microphone=(), payment=(), usb=()"
)


@app.after_request
def apply_security_headers(response):
    response.headers.pop("Server", None)
    response.headers.setdefault("Content-Security-Policy", CSP_POLICY)
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", PERMISSIONS_POLICY)
    response.headers.setdefault("Cross-Origin-Embedder-Policy", "require-corp")
    response.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
    response.headers.setdefault("Cross-Origin-Resource-Policy", "same-origin")
    return response


def get_db():
    """Return a SQLite database connection with foreign keys enabled."""
    if "db" not in g:
        g.db = sqlite3.connect(app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(exception=None):
    """Close the SQLite connection when the request ends."""
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    """Create the products, orders, and order_items tables and seed products if empty."""
    conn = sqlite3.connect(app.config["DATABASE"])
    try:
        conn.executescript(
            """
            PRAGMA foreign_keys = ON;

            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                description TEXT NOT NULL,
                price REAL NOT NULL CHECK (price >= 0),
                stock INTEGER NOT NULL CHECK (stock >= 0),
                image_filename TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_name TEXT NOT NULL,
                customer_email TEXT NOT NULL,
                shipping_address TEXT NOT NULL,
                total_price REAL NOT NULL CHECK (total_price >= 0),
                status TEXT NOT NULL DEFAULT 'Confirmed (Simulated)',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS order_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL,
                product_id INTEGER NOT NULL,
                product_name TEXT NOT NULL,
                unit_price REAL NOT NULL CHECK (unit_price >= 0),
                quantity INTEGER NOT NULL CHECK (quantity > 0),
                subtotal REAL NOT NULL CHECK (subtotal >= 0),
                FOREIGN KEY (order_id) REFERENCES orders (id),
                FOREIGN KEY (product_id) REFERENCES products (id)
            );
            """
        )

        existing_count = conn.execute("SELECT COUNT(*) FROM products").fetchone()[0]
        if existing_count == 0:
            conn.executemany(
                """
                INSERT INTO products (name, description, price, stock, image_filename)
                VALUES (?, ?, ?, ?, ?)
                """,
                SEED_PRODUCTS,
            )
        conn.commit()
    finally:
        conn.close()


def get_csrf_token():
    """Generate or retrieve a per-session CSRF token."""
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(16)
    return session["csrf_token"]


def verify_csrf():
    """Validate the submitted CSRF token on POST requests."""
    if not app.config.get("CSRF_ENABLED", True):
        return
    expected = session.get("csrf_token", "")
    submitted = request.form.get("csrf_token", "")
    if not expected or not submitted or not hmac.compare_digest(expected, submitted):
        abort(400, description="Invalid or missing CSRF token.")


def format_price(value):
    """Format a numeric price as USD currency."""
    return f"${float(value):,.2f}"


def parse_whole_int(raw_value):
    """Parse a whole integer string, returning None if invalid."""
    if raw_value is None:
        return None
    cleaned = str(raw_value).strip()
    if not cleaned:
        return None
    if cleaned.startswith("-"):
        return -int(cleaned[1:]) if cleaned[1:].isdigit() else None
    return int(cleaned) if cleaned.isdigit() else None


def build_cart_summary():
    """Build detailed cart items, total quantity, and exact decimal total price."""
    raw_cart = session.get("cart", {})
    if not isinstance(raw_cart, dict) or not raw_cart:
        return {"items": [], "total_quantity": 0, "total_price": Decimal("0.00")}

    valid_ids = [int(pid) for pid in raw_cart.keys() if str(pid).isdigit()]
    if not valid_ids:
        return {"items": [], "total_quantity": 0, "total_price": Decimal("0.00")}

    db = get_db()
    rows = []
    for pid in sorted(set(valid_ids)):
        product_row = db.execute(
            """
            SELECT id, name, description, price, stock, image_filename
            FROM products
            WHERE id = ?
            """,
            (pid,),
        ).fetchone()
        if product_row is not None:
            rows.append(product_row)

    items = []
    total_qty = 0
    total_dec = Decimal("0.00")

    for row in rows:
        qty = raw_cart.get(str(row["id"]), 0)
        if not isinstance(qty, int) or qty <= 0:
            continue
        unit_dec = Decimal(str(row["price"])).quantize(Decimal("0.01"))
        subtotal_dec = (unit_dec * qty).quantize(Decimal("0.01"))
        items.append(
            {
                "product_id": row["id"],
                "name": row["name"],
                "unit_price": float(unit_dec),
                "quantity": qty,
                "stock": row["stock"],
                "image_filename": row["image_filename"],
                "subtotal": float(subtotal_dec),
            }
        )
        total_qty += qty
        total_dec += subtotal_dec

    return {
        "items": items,
        "total_quantity": total_qty,
        "total_price": total_dec,
    }


@app.context_processor
def inject_helpers():
    summary = build_cart_summary()
    return {
        "csrf_token": get_csrf_token,
        "format_price": format_price,
        "cart_summary": summary,
    }


def validate_checkout_fields(customer_name, customer_email, shipping_address):
    """Validate simulated checkout form inputs."""
    errors = {}

    if not customer_name:
        errors["customer_name"] = "Full name is required."
    elif len(customer_name) < 2 or len(customer_name) > 100:
        errors["customer_name"] = "Full name must be between 2 and 100 characters."
    elif any(ord(ch) < 32 for ch in customer_name):
        errors["customer_name"] = "Full name contains invalid characters."

    if not customer_email:
        errors["customer_email"] = "Email address is required."
    elif len(customer_email) > 120 or not EMAIL_PATTERN.match(customer_email):
        errors["customer_email"] = "Please enter a valid email address."

    if not shipping_address:
        errors["shipping_address"] = "Shipping address is required."
    elif len(shipping_address) < 5 or len(shipping_address) > 300:
        errors["shipping_address"] = (
            "Shipping address must be between 5 and 300 characters."
        )
    elif "\x00" in shipping_address:
        errors["shipping_address"] = "Shipping address contains invalid characters."

    return errors


@app.errorhandler(404)
def handle_not_found(error):
    message = getattr(error, "description", "The requested page could not be found.")
    return render_template("404.html", message=message), 404


@app.route("/", methods=["GET"])
def store_index():
    products = (
        get_db()
        .execute(
            """
            SELECT id, name, description, price, stock, image_filename
            FROM products
            ORDER BY id ASC
            """
        )
        .fetchall()
    )
    cart_quantities = session.get("cart", {})
    return render_template(
        "index.html", products=products, cart_quantities=cart_quantities
    )


@app.route("/cart/add", methods=["POST"])
def add_to_cart():
    verify_csrf()
    product_id = parse_whole_int(request.form.get("product_id"))
    quantity = parse_whole_int(request.form.get("quantity", "1"))

    if product_id is None or product_id <= 0:
        flash("Invalid product selected.", "danger")
        return redirect(url_for("store_index"))

    if quantity is None or quantity < 1:
        flash("Quantity to add must be a whole number of at least 1.", "danger")
        return redirect(url_for("store_index"))

    product = (
        get_db()
        .execute(
            "SELECT id, name, stock FROM products WHERE id = ?", (product_id,)
        )
        .fetchone()
    )
    if product is None:
        abort(404, description="Product not found.")

    cart = dict(session.get("cart", {}))
    key = str(product["id"])
    current_qty = cart.get(key, 0)
    new_qty = current_qty + quantity

    if new_qty > product["stock"]:
        flash(
            f'Cannot add {quantity} unit(s) of "{product["name"]}". '
            f'Only {product["stock"]} available in stock (currently {current_qty} in cart).',
            "warning",
        )
        return redirect(url_for("store_index"))

    cart[key] = new_qty
    session["cart"] = cart
    session.modified = True
    flash(f'Added {quantity} x "{product["name"]}" to your cart.', "success")
    return redirect(url_for("store_index"))


@app.route("/cart", methods=["GET"])
def view_cart():
    summary = build_cart_summary()
    return render_template(
        "cart.html",
        cart_items=summary["items"],
        total_price=float(summary["total_price"]),
        checkout_errors={},
        checkout_form={"customer_name": "", "customer_email": "", "shipping_address": ""},
    )


@app.route("/cart/update", methods=["POST"])
def update_cart_item():
    verify_csrf()
    product_id = parse_whole_int(request.form.get("product_id"))
    quantity = parse_whole_int(request.form.get("quantity"))

    if product_id is None or product_id <= 0:
        flash("Invalid product specified.", "danger")
        return redirect(url_for("view_cart"))

    if quantity is None or quantity < 0:
        flash("Quantity must be a whole number (0 or greater).", "danger")
        return redirect(url_for("view_cart"))

    product = (
        get_db()
        .execute(
            "SELECT id, name, stock FROM products WHERE id = ?", (product_id,)
        )
        .fetchone()
    )
    if product is None:
        abort(404, description="Product not found.")

    cart = dict(session.get("cart", {}))
    key = str(product["id"])

    if quantity == 0:
        cart.pop(key, None)
        session["cart"] = cart
        session.modified = True
        flash(f'Removed "{product["name"]}" from your cart.', "info")
        return redirect(url_for("view_cart"))

    if quantity > product["stock"]:
        flash(
            f'Cannot set quantity to {quantity} for "{product["name"]}". '
            f'Only {product["stock"]} available in stock.',
            "warning",
        )
        return redirect(url_for("view_cart"))

    cart[key] = quantity
    session["cart"] = cart
    session.modified = True
    flash(f'Updated "{product["name"]}" quantity to {quantity}.', "success")
    return redirect(url_for("view_cart"))


@app.route("/cart/remove", methods=["POST"])
def remove_from_cart():
    verify_csrf()
    product_id = parse_whole_int(request.form.get("product_id"))
    if product_id is None or product_id <= 0:
        flash("Invalid product specified.", "danger")
        return redirect(url_for("view_cart"))

    cart = dict(session.get("cart", {}))
    removed = cart.pop(str(product_id), None)
    session["cart"] = cart
    session.modified = True

    if removed is not None:
        flash("Removed item from your shopping cart.", "info")
    return redirect(url_for("view_cart"))


@app.route("/checkout", methods=["POST"])
def checkout():
    verify_csrf()
    summary = build_cart_summary()
    cart_items = summary["items"]

    if not cart_items:
        flash("Your shopping cart is empty. Add products before placing an order.", "warning")
        return redirect(url_for("store_index"))

    customer_name = request.form.get("customer_name", "").strip()
    customer_email = request.form.get("customer_email", "").strip().lower()
    shipping_address = request.form.get("shipping_address", "").strip()
    checkout_form = {
        "customer_name": customer_name,
        "customer_email": customer_email,
        "shipping_address": shipping_address,
    }

    errors = validate_checkout_fields(customer_name, customer_email, shipping_address)

    for item in cart_items:
        if item["quantity"] > item["stock"]:
            errors["stock"] = (
                f'"{item["name"]}" only has {item["stock"]} unit(s) remaining in stock. '
                f"Please adjust your cart quantity."
            )
            break

    if errors:
        return (
            render_template(
                "cart.html",
                cart_items=cart_items,
                total_price=float(summary["total_price"]),
                checkout_errors=errors,
                checkout_form=checkout_form,
            ),
            400,
        )

    db = get_db()
    total_float = float(summary["total_price"])
    cursor = db.execute(
        """
        INSERT INTO orders (customer_name, customer_email, shipping_address, total_price)
        VALUES (?, ?, ?, ?)
        """,
        (customer_name, customer_email, shipping_address, total_float),
    )
    order_id = cursor.lastrowid

    for item in cart_items:
        db.execute(
            """
            INSERT INTO order_items (
                order_id, product_id, product_name, unit_price, quantity, subtotal
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                order_id,
                item["product_id"],
                item["name"],
                item["unit_price"],
                item["quantity"],
                item["subtotal"],
            ),
        )
        db.execute(
            "UPDATE products SET stock = stock - ? WHERE id = ?",
            (item["quantity"], item["product_id"]),
        )

    db.commit()
    session.pop("cart", None)
    session.modified = True

    flash(
        f"Order #{order_id} placed successfully via simulated checkout (no real payment charged).",
        "success",
    )
    return redirect(url_for("order_detail", order_id=order_id))


@app.route("/orders", methods=["GET"])
def list_orders():
    orders = (
        get_db()
        .execute(
            """
            SELECT
                o.id,
                o.customer_name,
                o.customer_email,
                o.shipping_address,
                o.total_price,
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


@app.route("/orders/<int:order_id>", methods=["GET"])
def order_detail(order_id):
    db = get_db()
    order = db.execute(
        """
        SELECT id, customer_name, customer_email, shipping_address, total_price, status, created_at
        FROM orders
        WHERE id = ?
        """,
        (order_id,),
    ).fetchone()
    if order is None:
        abort(404, description=f"Order #{order_id} was not found.")

    items = db.execute(
        """
        SELECT id, product_id, product_name, unit_price, quantity, subtotal
        FROM order_items
        WHERE order_id = ?
        ORDER BY id ASC
        """,
        (order_id,),
    ).fetchall()

    return render_template("order_detail.html", order=order, items=items)


init_db()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5011))
    app.run(host="127.0.0.1", port=port, debug=False, request_handler=QuietWSGIRequestHandler)
