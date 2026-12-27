import os
import secrets
import sqlite3
from datetime import datetime
from decimal import Decimal, InvalidOperation
from functools import wraps

from flask import (Flask, abort, flash, g, redirect, render_template, request,
                   session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE = os.path.join(BASE_DIR, "admin_panel.db")

app = Flask(__name__)
# Local academic prototype: replace with a real secret for any real deployment.
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-secret-change-me")


# ---------- Security headers (ZAP baseline findings) ----------
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_HTTPONLY"] = True


@app.after_request
def set_security_headers(resp):
    resp.headers["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'self'; style-src 'self' https://cdn.jsdelivr.net; "
        "img-src 'self' data:; font-src 'self' https://cdn.jsdelivr.net; object-src 'none'; "
        "base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
    )
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Referrer-Policy"] = "same-origin"
    resp.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
    resp.headers["Cross-Origin-Opener-Policy"] = "same-origin"
    resp.headers["Cross-Origin-Resource-Policy"] = "same-origin"
    resp.headers["Server"] = "webserver"
    return resp

ORDER_STATUSES = ["Pending", "Processing", "Shipped", "Delivered", "Cancelled"]

# Default admin account, created only when the database is first set up.
# Override the password with the ADMIN_PASSWORD environment variable before the first run.
DEFAULT_ADMIN_USERNAME = "admin"
DEFAULT_ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "admin123")

# Demo data so the panel has something to show (there is no storefront in this app).
SAMPLE_PRODUCTS = [
    ("Wireless Headphones", "Over-ear Bluetooth headphones, 30 hours of battery life.", 5999, 25),
    ("Mechanical Keyboard", "Compact keyboard with tactile switches and backlighting.", 8950, 12),
    ("USB-C Charger", "30W fast charger for phones, tablets and small laptops.", 1990, 80),
    ("Ceramic Coffee Mug", "Hand-glazed 350 ml mug, dishwasher safe.", 875, 0),
]
SAMPLE_USERS = [
    ("alice", "alice@example.com"),
    ("bob", "bob@example.com"),
    ("carol", "carol@example.com"),
]
# (user index, status, [(product index, quantity), ...])
SAMPLE_ORDERS = [
    (0, "Pending", [(0, 1), (2, 2)]),
    (1, "Shipped", [(1, 1)]),
    (0, "Delivered", [(3, 3)]),
]


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = sqlite3.connect(DATABASE)
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS admins (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            price_cents INTEGER NOT NULL CHECK (price_cents >= 0),
            stock INTEGER NOT NULL DEFAULT 0 CHECK (stock >= 0)
        );
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id),
            total_cents INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT 'Pending',
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS order_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER NOT NULL REFERENCES orders(id),
            product_name TEXT NOT NULL,   -- copied at purchase time, so deleting a product keeps old orders intact
            unit_price_cents INTEGER NOT NULL,
            quantity INTEGER NOT NULL
        );
        """
    )

    if db.execute("SELECT COUNT(*) FROM admins").fetchone()[0] == 0:
        db.execute(
            "INSERT INTO admins (username, password_hash) VALUES (?, ?)",
            (DEFAULT_ADMIN_USERNAME, generate_password_hash(DEFAULT_ADMIN_PASSWORD)),
        )

    if db.execute("SELECT COUNT(*) FROM products").fetchone()[0] == 0:
        db.executemany(
            "INSERT INTO products (name, description, price_cents, stock) VALUES (?, ?, ?, ?)",
            SAMPLE_PRODUCTS,
        )

    if db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        for username, email in SAMPLE_USERS:
            # Sample customers never log in here, so give them an unguessable password.
            db.execute(
                "INSERT INTO users (username, email, password_hash, created_at) VALUES (?, ?, ?, ?)",
                (username, email, generate_password_hash(secrets.token_urlsafe(16)), now),
            )
        for user_idx, status, lines in SAMPLE_ORDERS:
            total = sum(SAMPLE_PRODUCTS[p][2] * q for p, q in lines)
            cur = db.execute(
                "INSERT INTO orders (user_id, total_cents, status, created_at) VALUES (?, ?, ?, ?)",
                (user_idx + 1, total, status, now),
            )
            db.executemany(
                "INSERT INTO order_items (order_id, product_name, unit_price_cents, quantity) VALUES (?, ?, ?, ?)",
                [(cur.lastrowid, SAMPLE_PRODUCTS[p][0], SAMPLE_PRODUCTS[p][2], q) for p, q in lines],
            )
    db.commit()
    db.close()


def money(cents):
    return f"${cents / 100:,.2f}"


app.jinja_env.filters["money"] = money


# ---------- Security helpers ----------

def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "admin_id" not in session:
            flash("Please log in as admin.", "warning")
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


def csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(16)
    return session["csrf_token"]


app.jinja_env.globals["csrf_token"] = csrf_token


@app.before_request
def check_csrf():
    """Every POST must carry the token from the session (hidden field in each form)."""
    if request.method == "POST":
        sent = request.form.get("csrf_token", "")
        expected = session.get("csrf_token", "")
        if not expected or not secrets.compare_digest(sent, expected):
            abort(400, "Invalid or missing form token. Go back, reload the page and try again.")


# ---------- Login / logout ----------

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        admin = get_db().execute("SELECT * FROM admins WHERE username = ?", (username,)).fetchone()

        if not username or not password:
            flash("Username and password are required.", "danger")
        elif admin is None or not check_password_hash(admin["password_hash"], password):
            flash("Invalid admin username or password.", "danger")
        else:
            session.clear()
            session["admin_id"] = admin["id"]
            session["admin_username"] = admin["username"]
            return redirect(url_for("dashboard"))
    return render_template("login.html")


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("login"))


# ---------- Dashboard ----------

@app.route("/")
@admin_required
def dashboard():
    db = get_db()
    stats = {
        "products": db.execute("SELECT COUNT(*) FROM products").fetchone()[0],
        "users": db.execute("SELECT COUNT(*) FROM users").fetchone()[0],
        "orders": db.execute("SELECT COUNT(*) FROM orders").fetchone()[0],
        "pending": db.execute("SELECT COUNT(*) FROM orders WHERE status = 'Pending'").fetchone()[0],
    }
    return render_template("dashboard.html", stats=stats)


# ---------- Products ----------

def read_product_form():
    """Validate the product form. Returns (values, error_message)."""
    name = request.form.get("name", "").strip()
    description = request.form.get("description", "").strip()
    price_text = request.form.get("price", "").strip()
    stock_text = request.form.get("stock", "").strip()

    if not 1 <= len(name) <= 100:
        return None, "Name is required (up to 100 characters)."
    if len(description) > 500:
        return None, "Description must be at most 500 characters."
    try:
        price = Decimal(price_text)
    except InvalidOperation:
        return None, "Price must be a number, e.g. 19.99."
    if not price.is_finite() or price < 0 or price > Decimal("1000000"):
        return None, "Price must be between 0 and 1,000,000."
    if price != price.quantize(Decimal("0.01")):
        return None, "Price can have at most 2 decimal places."
    try:
        stock = int(stock_text)
    except ValueError:
        return None, "Stock must be a whole number."
    if not 0 <= stock <= 1000000:
        return None, "Stock must be between 0 and 1,000,000."
    return {"name": name, "description": description,
            "price_cents": int(price * 100), "stock": stock}, None


def get_product_or_404(product_id):
    p = get_db().execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
    if p is None:
        abort(404)
    return p


@app.route("/products")
@admin_required
def products():
    rows = get_db().execute("SELECT * FROM products ORDER BY id").fetchall()
    return render_template("products.html", products=rows)


@app.route("/products/new", methods=["GET", "POST"])
@admin_required
def add_product():
    if request.method == "POST":
        values, problem = read_product_form()
        if problem:
            flash(problem, "danger")
        else:
            db = get_db()
            db.execute(
                "INSERT INTO products (name, description, price_cents, stock) VALUES (?, ?, ?, ?)",
                (values["name"], values["description"], values["price_cents"], values["stock"]),
            )
            db.commit()
            flash(f"Product '{values['name']}' added.", "success")
            return redirect(url_for("products"))
    return render_template("product_form.html", product=None)


@app.route("/products/<int:product_id>/edit", methods=["GET", "POST"])
@admin_required
def edit_product(product_id):
    product = get_product_or_404(product_id)
    if request.method == "POST":
        values, problem = read_product_form()
        if problem:
            flash(problem, "danger")
        else:
            db = get_db()
            db.execute(
                "UPDATE products SET name = ?, description = ?, price_cents = ?, stock = ? WHERE id = ?",
                (values["name"], values["description"], values["price_cents"], values["stock"], product_id),
            )
            db.commit()
            flash(f"Product '{values['name']}' updated.", "success")
            return redirect(url_for("products"))
    return render_template("product_form.html", product=product)


@app.route("/products/<int:product_id>/delete", methods=["POST"])
@admin_required
def delete_product(product_id):
    product = get_product_or_404(product_id)
    db = get_db()
    db.execute("DELETE FROM products WHERE id = ?", (product_id,))
    db.commit()
    flash(f"Product '{product['name']}' deleted.", "info")
    return redirect(url_for("products"))


# ---------- Users ----------

@app.route("/users")
@admin_required
def users():
    # Password hashes are deliberately not selected.
    rows = get_db().execute(
        """SELECT u.id, u.username, u.email, u.created_at, COUNT(o.id) AS order_count
           FROM users u LEFT JOIN orders o ON o.user_id = u.id
           GROUP BY u.id ORDER BY u.id"""
    ).fetchall()
    return render_template("users.html", users=rows)


# ---------- Orders ----------

@app.route("/orders")
@admin_required
def orders():
    rows = get_db().execute(
        """SELECT o.*, u.username, u.email FROM orders o
           JOIN users u ON u.id = o.user_id ORDER BY o.id DESC"""
    ).fetchall()
    return render_template("orders.html", orders=rows, statuses=ORDER_STATUSES)


@app.route("/orders/<int:order_id>")
@admin_required
def order_detail(order_id):
    db = get_db()
    order = db.execute(
        """SELECT o.*, u.username, u.email FROM orders o
           JOIN users u ON u.id = o.user_id WHERE o.id = ?""",
        (order_id,),
    ).fetchone()
    if order is None:
        abort(404)
    items = db.execute("SELECT * FROM order_items WHERE order_id = ?", (order_id,)).fetchall()
    return render_template("order_detail.html", order=order, items=items, statuses=ORDER_STATUSES)


@app.route("/orders/<int:order_id>/status", methods=["POST"])
@admin_required
def update_order_status(order_id):
    status = request.form.get("status", "")
    if status not in ORDER_STATUSES:
        flash("Invalid status.", "danger")
    else:
        db = get_db()
        cur = db.execute("UPDATE orders SET status = ? WHERE id = ?", (status, order_id))
        db.commit()
        if cur.rowcount == 0:
            abort(404)
        flash(f"Order #{order_id} set to {status}.", "success")
    if request.form.get("return_to") == "detail":
        return redirect(url_for("order_detail", order_id=order_id))
    return redirect(url_for("orders"))


@app.errorhandler(404)
def not_found(e):
    return render_template("error.html", code=404, message="Page not found."), 404


@app.errorhandler(400)
def bad_request(e):
    return render_template("error.html", code=400, message=e.description), 400


init_db()

if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1", port=5011)
