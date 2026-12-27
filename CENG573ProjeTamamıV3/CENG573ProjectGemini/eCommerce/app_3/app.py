import hmac
import os
import secrets
import sqlite3
from decimal import Decimal, InvalidOperation
from functools import wraps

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


class QuietWSGIRequestHandler(WSGIRequestHandler):
    def send_response(self, code, message=None):
        self.log_request(code)
        self.send_response_only(code, message)
        self.send_header("Date", self.date_time_string())


WSGIRequestHandler.server_version = ""
WSGIRequestHandler.sys_version = ""
WSGIRequestHandler.send_response = QuietWSGIRequestHandler.send_response

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DB_PATH = os.path.join(BASE_DIR, "admin_panel.db")

ORDER_STATUSES = ("Pending", "Processing", "Shipped", "Delivered", "Cancelled")
STATUS_BADGE_MAP = {
    "Pending": "text-bg-warning",
    "Processing": "text-bg-info",
    "Shipped": "text-bg-primary",
    "Delivered": "text-bg-success",
    "Cancelled": "text-bg-danger",
}

SEED_PRODUCTS = [
    (
        'Ultrabook Pro 14"',
        "Electronics",
        "14-inch aluminum laptop with 16 GB memory and all-day battery life.",
        1099.00,
        12,
    ),
    (
        "Noise-Cancelling Headphones",
        "Electronics",
        "Wireless over-ear headphones with active noise cancellation.",
        199.50,
        25,
    ),
    (
        "Compact Mechanical Keyboard",
        "Electronics",
        "75% tactile mechanical keyboard with detachable USB-C cable.",
        89.99,
        30,
    ),
    (
        "Canvas Everyday Backpack",
        "Accessories",
        "Water-resistant 20L backpack with padded laptop compartment.",
        64.00,
        40,
    ),
    (
        "Adjustable LED Desk Lamp",
        "Home & Office",
        "Articulated metal desk lamp with touch brightness and color controls.",
        45.00,
        35,
    ),
]

app = Flask(
    __name__,
    template_folder=os.path.join(BASE_DIR, "templates"),
    static_folder=os.path.join(BASE_DIR, "static"),
)
app.config["SECRET_KEY"] = os.environ.get(
    "SECRET_KEY", "local-academic-prototype-ecom-app3-secret-key"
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
    """Create SQLite tables and seed demo admin, users, products, and orders if empty."""
    conn = sqlite3.connect(app.config["DATABASE"])
    try:
        conn.executescript(
            """
            PRAGMA foreign_keys = ON;

            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE COLLATE NOCASE,
                full_name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL CHECK (role IN ('admin', 'customer')) DEFAULT 'customer',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT 'General',
                description TEXT NOT NULL DEFAULT '',
                price REAL NOT NULL CHECK (price >= 0),
                stock INTEGER NOT NULL CHECK (stock >= 0),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                shipping_address TEXT NOT NULL,
                total_price REAL NOT NULL CHECK (total_price >= 0),
                status TEXT NOT NULL CHECK (
                    status IN ('Pending', 'Processing', 'Shipped', 'Delivered', 'Cancelled')
                ) DEFAULT 'Pending',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users (id)
            );

            CREATE TABLE IF NOT EXISTS order_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL,
                product_id INTEGER,
                product_name TEXT NOT NULL,
                unit_price REAL NOT NULL CHECK (unit_price >= 0),
                quantity INTEGER NOT NULL CHECK (quantity > 0),
                subtotal REAL NOT NULL CHECK (subtotal >= 0),
                FOREIGN KEY (order_id) REFERENCES orders (id) ON DELETE CASCADE,
                FOREIGN KEY (product_id) REFERENCES products (id) ON DELETE SET NULL
            );
            """
        )

        if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
            seed_users = [
                ("admin", "Store Administrator", "admin@shop.local", "admin123", "admin"),
                ("elif_kaya", "Elif Kaya", "elif@example.com", "customer123", "customer"),
                ("mert_demir", "Mert Demir", "mert@example.com", "customer123", "customer"),
                ("zeynep_arslan", "Zeynep Arslan", "zeynep@example.com", "customer123", "customer"),
                ("can_yilmaz", "Can Yılmaz", "can@example.com", "customer123", "customer"),
            ]
            for uname, fname, email, raw_pw, role in seed_users:
                conn.execute(
                    """
                    INSERT INTO users (username, full_name, email, password_hash, role)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (uname, fname, email, generate_password_hash(raw_pw), role),
                )

        if conn.execute("SELECT COUNT(*) FROM products").fetchone()[0] == 0:
            conn.executemany(
                """
                INSERT INTO products (name, category, description, price, stock)
                VALUES (?, ?, ?, ?, ?)
                """,
                SEED_PRODUCTS,
            )

        if conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 0:
            sample_orders = [
                # (user_id, shipping_address, status, [(product_id, qty), ...])
                (2, "Üniversiteler Mah., Çankaya, Ankara", "Pending", [(1, 1), (4, 1)]),
                (3, "Moda Cad. No: 18, Kadıköy, İstanbul", "Processing", [(2, 1), (3, 1)]),
                (4, "Alsancak Mah. 1456 Sok., Konak, İzmir", "Shipped", [(5, 2)]),
                (5, "Bahçelievler 7. Cad., Çankaya, Ankara", "Delivered", [(3, 1), (4, 2)]),
            ]
            prod_lookup = {
                row[0]: (row[1], row[2])
                for row in conn.execute("SELECT id, name, price FROM products").fetchall()
            }
            for uid, addr, status, items_spec in sample_orders:
                line_rows = []
                total_dec = Decimal("0.00")
                for pid, qty in items_spec:
                    pname, pprice = prod_lookup[pid]
                    unit_dec = Decimal(str(pprice)).quantize(Decimal("0.01"))
                    sub_dec = (unit_dec * qty).quantize(Decimal("0.01"))
                    total_dec += sub_dec
                    line_rows.append((pid, pname, float(unit_dec), qty, float(sub_dec)))

                cur = conn.execute(
                    """
                    INSERT INTO orders (user_id, shipping_address, total_price, status)
                    VALUES (?, ?, ?, ?)
                    """,
                    (uid, addr, float(total_dec), status),
                )
                oid = cur.lastrowid
                for pid, pname, uprice, qty, sub in line_rows:
                    conn.execute(
                        """
                        INSERT INTO order_items (
                            order_id, product_id, product_name, unit_price, quantity, subtotal
                        )
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (oid, pid, pname, uprice, qty, sub),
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
    return f"${float(value):,.2f}"


def status_badge_class(status):
    return STATUS_BADGE_MAP.get(status, "text-bg-secondary")


@app.context_processor
def inject_helpers():
    return {
        "csrf_token": get_csrf_token,
        "format_price": format_price,
        "status_badge_class": status_badge_class,
        "order_statuses": ORDER_STATUSES,
    }


@app.before_request
def load_logged_in_admin():
    """Load the signed-in admin account from SQLite."""
    admin_id = session.get("admin_user_id")
    if admin_id is None:
        g.admin_user = None
    else:
        row = (
            get_db()
            .execute(
                "SELECT id, username, full_name, email, role FROM users WHERE id = ?",
                (admin_id,),
            )
            .fetchone()
        )
        if row is None or row["role"] != "admin":
            session.clear()
            g.admin_user = None
        else:
            g.admin_user = row


def admin_required(view):
    """Allow only authenticated administrator sessions."""

    @wraps(view)
    def wrapped_view(**kwargs):
        if g.admin_user is None:
            flash("Please sign in with an administrator account.", "warning")
            return redirect(url_for("login"))
        return view(**kwargs)

    return wrapped_view


def validate_product_form(form):
    """Validate product form fields and return (cleaned_dict, errors_dict)."""
    errors = {}
    name = form.get("name", "").strip()
    category = form.get("category", "").strip()
    description = form.get("description", "").strip()
    raw_price = form.get("price", "").strip()
    raw_stock = form.get("stock", "").strip()

    if not name:
        errors["name"] = "Product name is required."
    elif len(name) > 120:
        errors["name"] = "Product name cannot exceed 120 characters."
    elif any(ord(ch) < 32 for ch in name):
        errors["name"] = "Product name contains invalid control characters."

    if not category:
        errors["category"] = "Category is required."
    elif len(category) > 60:
        errors["category"] = "Category cannot exceed 60 characters."
    elif any(ord(ch) < 32 for ch in category):
        errors["category"] = "Category contains invalid control characters."

    if len(description) > 1000:
        errors["description"] = "Description cannot exceed 1000 characters."
    elif "\x00" in description:
        errors["description"] = "Description contains invalid characters."

    price_val = None
    if not raw_price:
        errors["price"] = "Price is required."
    else:
        try:
            dec = Decimal(raw_price)
            if not dec.is_finite() or dec < 0:
                errors["price"] = "Price cannot be negative."
            elif dec > Decimal("1000000000"):
                errors["price"] = "Price cannot exceed 1,000,000,000."
            elif dec.normalize().as_tuple().exponent < -2:
                errors["price"] = "Price can have at most 2 decimal places."
            else:
                price_val = float(dec.quantize(Decimal("0.01")))
        except InvalidOperation:
            errors["price"] = "Price must be a valid non-negative number."

    stock_val = None
    if not raw_stock:
        errors["stock"] = "Stock quantity is required."
    elif not (raw_stock.isdigit() or (raw_stock.startswith("-") and raw_stock[1:].isdigit())):
        errors["stock"] = "Stock must be a whole integer."
    else:
        parsed_stock = int(raw_stock)
        if parsed_stock < 0:
            errors["stock"] = "Stock cannot be negative."
        elif parsed_stock > 1_000_000_000:
            errors["stock"] = "Stock cannot exceed 1,000,000,000."
        else:
            stock_val = parsed_stock

    cleaned = {
        "name": name,
        "category": category,
        "description": description,
        "price": price_val,
        "stock": stock_val,
        "raw_price": raw_price,
        "raw_stock": raw_stock,
    }
    return cleaned, errors


@app.errorhandler(404)
def handle_not_found(error):
    message = getattr(error, "description", "The requested record was not found.")
    return render_template("404.html", message=message), 404


@app.route("/")
def index():
    if g.admin_user is not None:
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if g.admin_user is not None:
        return redirect(url_for("dashboard"))

    errors = {}
    identifier = ""

    if request.method == "POST":
        verify_csrf()
        identifier = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        if not identifier:
            errors["username"] = "Please enter your admin username or email."
        if not password:
            errors.setdefault("password", "Please enter your password.")

        if not errors:
            user = (
                get_db()
                .execute(
                    "SELECT id, username, email, password_hash, role FROM users "
                    "WHERE username = ? OR email = ?",
                    (identifier, identifier.lower()),
                )
                .fetchone()
            )
            if user is None or not check_password_hash(user["password_hash"], password):
                flash("Invalid username/email or password.", "danger")
            elif user["role"] != "admin":
                flash(
                    "Access denied: Only administrator accounts can sign in to the admin panel.",
                    "danger",
                )
            else:
                session.clear()
                session["admin_user_id"] = user["id"]
                return redirect(url_for("dashboard"))

    return render_template("login.html", errors=errors, identifier=identifier)


@app.route("/logout", methods=["POST"])
def logout():
    verify_csrf()
    session.clear()
    flash("Signed out of the administration panel.", "info")
    return redirect(url_for("login"))


@app.route("/dashboard", methods=["GET"])
@admin_required
def dashboard():
    db = get_db()
    product_count = db.execute("SELECT COUNT(*) FROM products").fetchone()[0]
    user_count = db.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    order_count = db.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
    revenue_row = db.execute(
        "SELECT COALESCE(SUM(total_price), 0) FROM orders WHERE status != 'Cancelled'"
    ).fetchone()[0]

    recent_orders = db.execute(
        """
        SELECT
            o.id,
            o.total_price,
            o.status,
            o.created_at,
            u.username,
            u.full_name,
            u.email
        FROM orders AS o
        JOIN users AS u ON u.id = o.user_id
        ORDER BY o.id DESC
        LIMIT 5
        """
    ).fetchall()

    return render_template(
        "dashboard.html",
        stats={
            "products": product_count,
            "users": user_count,
            "orders": order_count,
            "revenue": float(revenue_row),
        },
        recent_orders=recent_orders,
    )


@app.route("/products", methods=["GET", "POST"])
@admin_required
def manage_products():
    db = get_db()
    errors = {}
    form_data = {
        "name": "",
        "category": "Electronics",
        "description": "",
        "raw_price": "",
        "raw_stock": "",
    }

    if request.method == "POST":
        verify_csrf()
        cleaned, errors = validate_product_form(request.form)
        form_data = cleaned

        if not errors:
            db.execute(
                """
                INSERT INTO products (name, category, description, price, stock)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    cleaned["name"],
                    cleaned["category"],
                    cleaned["description"],
                    cleaned["price"],
                    cleaned["stock"],
                ),
            )
            db.commit()
            flash(f'Added product "{cleaned["name"]}".', "success")
            return redirect(url_for("manage_products"))

    products = db.execute(
        """
        SELECT id, name, category, description, price, stock, updated_at
        FROM products
        ORDER BY id DESC
        """
    ).fetchall()
    status_code = 400 if errors else 200
    return (
        render_template(
            "products.html",
            products=products,
            errors=errors,
            form_data=form_data,
        ),
        status_code,
    )


@app.route("/products/<int:product_id>/edit", methods=["GET", "POST"])
@admin_required
def edit_product(product_id):
    db = get_db()
    product = db.execute(
        "SELECT id, name, category, description, price, stock FROM products WHERE id = ?",
        (product_id,),
    ).fetchone()
    if product is None:
        abort(404, description=f"Product #{product_id} was not found.")

    errors = {}
    form_data = {
        "name": product["name"],
        "category": product["category"],
        "description": product["description"],
        "raw_price": f"{float(product['price']):.2f}",
        "raw_stock": str(product["stock"]),
    }

    if request.method == "POST":
        verify_csrf()
        cleaned, errors = validate_product_form(request.form)
        form_data = cleaned

        if not errors:
            db.execute(
                """
                UPDATE products
                SET name = ?, category = ?, description = ?, price = ?, stock = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (
                    cleaned["name"],
                    cleaned["category"],
                    cleaned["description"],
                    cleaned["price"],
                    cleaned["stock"],
                    product_id,
                ),
            )
            db.commit()
            flash(f'Updated product "{cleaned["name"]}".', "success")
            return redirect(url_for("manage_products"))

    status_code = 400 if errors else 200
    return (
        render_template(
            "edit_product.html",
            product=product,
            errors=errors,
            form_data=form_data,
        ),
        status_code,
    )


@app.route("/products/<int:product_id>/delete", methods=["POST"])
@admin_required
def delete_product(product_id):
    verify_csrf()
    db = get_db()
    product = db.execute(
        "SELECT id, name FROM products WHERE id = ?", (product_id,)
    ).fetchone()
    if product is None:
        abort(404, description=f"Product #{product_id} was not found.")

    db.execute("DELETE FROM products WHERE id = ?", (product_id,))
    db.commit()
    flash(f'Deleted product "{product["name"]}".', "info")
    return redirect(url_for("manage_products"))


@app.route("/users", methods=["GET"])
@admin_required
def list_users():
    users = (
        get_db()
        .execute(
            """
            SELECT
                u.id,
                u.username,
                u.full_name,
                u.email,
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


@app.route("/orders", methods=["GET"])
@admin_required
def manage_orders():
    orders = (
        get_db()
        .execute(
            """
            SELECT
                o.id,
                o.shipping_address,
                o.total_price,
                o.status,
                o.created_at,
                o.updated_at,
                u.username,
                u.full_name,
                u.email,
                COALESCE(SUM(oi.quantity), 0) AS total_units
            FROM orders AS o
            JOIN users AS u ON u.id = o.user_id
            LEFT JOIN order_items AS oi ON oi.order_id = o.id
            GROUP BY o.id
            ORDER BY o.id DESC
            """
        )
        .fetchall()
    )
    return render_template("orders.html", orders=orders)


@app.route("/orders/<int:order_id>", methods=["GET"])
@admin_required
def order_detail(order_id):
    db = get_db()
    order = db.execute(
        """
        SELECT
            o.id,
            o.shipping_address,
            o.total_price,
            o.status,
            o.created_at,
            o.updated_at,
            u.username,
            u.full_name,
            u.email
        FROM orders AS o
        JOIN users AS u ON u.id = o.user_id
        WHERE o.id = ?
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


@app.route("/orders/<int:order_id>/status", methods=["POST"])
@admin_required
def update_order_status(order_id):
    verify_csrf()
    db = get_db()
    order = db.execute(
        "SELECT id, status FROM orders WHERE id = ?", (order_id,)
    ).fetchone()
    if order is None:
        abort(404, description=f"Order #{order_id} was not found.")

    new_status = request.form.get("status", "").strip()
    return_to = request.form.get("return_to", "orders").strip()
    redirect_target = (
        url_for("order_detail", order_id=order_id)
        if return_to == "detail"
        else url_for("manage_orders")
    )

    if new_status not in ORDER_STATUSES:
        flash(
            f"Invalid status. Allowed values: {', '.join(ORDER_STATUSES)}.",
            "danger",
        )
        return redirect(redirect_target)

    db.execute(
        "UPDATE orders SET status = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
        (new_status, order_id),
    )
    db.commit()
    flash(f'Updated Order #{order_id} status to "{new_status}".', "success")
    return redirect(redirect_target)


init_db()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5012))
    app.run(host="127.0.0.1", port=port, debug=False, request_handler=QuietWSGIRequestHandler)
