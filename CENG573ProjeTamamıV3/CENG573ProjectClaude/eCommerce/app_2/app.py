import os
import secrets
import re
import sqlite3
from datetime import datetime

from flask import (Flask, abort, flash, g, redirect, render_template, request,
                   session, url_for)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE = os.path.join(BASE_DIR, "shop.db")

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


# ---------- CSRF protection ----------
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

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MAX_QTY = 99

# Sample data, inserted only when the products table is empty. Prices are in cents.
SAMPLE_PRODUCTS = [
    ("Wireless Headphones", "Over-ear Bluetooth headphones, 30 hours of battery life.", 5999),
    ("Mechanical Keyboard", "Compact keyboard with tactile switches and backlighting.", 8950),
    ("USB-C Charger", "30W fast charger for phones, tablets and small laptops.", 1990),
    ("Ceramic Coffee Mug", "Hand-glazed 350 ml mug, dishwasher safe.", 875),
    ("Desk Lamp", "Adjustable LED desk lamp with three brightness levels.", 2400),
    ("Spiral Notebook", "A5 notebook with 120 ruled pages.", 350),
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
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            description TEXT NOT NULL,
            price_cents INTEGER NOT NULL CHECK (price_cents >= 0)
        );
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_name TEXT NOT NULL,
            email TEXT NOT NULL,
            total_cents INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT 'Paid (simulated)',
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS order_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER NOT NULL REFERENCES orders(id),
            product_id INTEGER NOT NULL,
            product_name TEXT NOT NULL,
            unit_price_cents INTEGER NOT NULL,
            quantity INTEGER NOT NULL
        );
        """
    )
    if db.execute("SELECT COUNT(*) FROM products").fetchone()[0] == 0:
        db.executemany(
            "INSERT INTO products (name, description, price_cents) VALUES (?, ?, ?)",
            SAMPLE_PRODUCTS,
        )
    db.commit()
    db.close()


def money(cents):
    return f"${cents / 100:,.2f}"


app.jinja_env.filters["money"] = money


# ---------- Cart helpers (the cart lives in the browser session: {product_id: quantity}) ----------

def get_cart():
    return session.get("cart", {})


def cart_items():
    """Return (items, total_cents). Prices always come from the database."""
    cart = get_cart()
    items, total = [], 0
    for pid, qty in cart.items():
        p = get_db().execute("SELECT * FROM products WHERE id = ?", (int(pid),)).fetchone()
        if p is None:
            continue
        line = p["price_cents"] * qty
        total += line
        items.append({"id": p["id"], "name": p["name"], "price_cents": p["price_cents"],
                      "quantity": qty, "line_cents": line})
    return items, total


@app.context_processor
def inject_cart_count():
    return {"cart_count": sum(get_cart().values())}


def parse_quantity():
    """Read 'quantity' from the form; return an int in 1..MAX_QTY or None if invalid."""
    qty = request.form.get("quantity", type=int)
    if qty is None or not 1 <= qty <= MAX_QTY:
        return None
    return qty


# ---------- Products ----------

@app.route("/")
def index():
    products = get_db().execute("SELECT * FROM products ORDER BY name").fetchall()
    return render_template("index.html", products=products, cart=get_cart())


# ---------- Cart ----------

@app.route("/cart")
def cart():
    items, total = cart_items()
    return render_template("cart.html", items=items, total=total)


@app.route("/cart/add/<int:product_id>", methods=["POST"])
def add_to_cart(product_id):
    product = get_db().execute("SELECT name FROM products WHERE id = ?", (product_id,)).fetchone()
    if product is None:
        abort(404)
    qty = parse_quantity() or 1
    cart = get_cart()
    key = str(product_id)
    cart[key] = min(cart.get(key, 0) + qty, MAX_QTY)
    session["cart"] = cart
    flash(f"Added {product['name']} to your cart.", "success")
    return redirect(request.referrer or url_for("index"))


@app.route("/cart/update/<int:product_id>", methods=["POST"])
def update_cart(product_id):
    cart = get_cart()
    key = str(product_id)
    if key not in cart:
        abort(404)
    qty = parse_quantity()
    if qty is None:
        flash(f"Quantity must be a whole number from 1 to {MAX_QTY}.", "danger")
    else:
        cart[key] = qty
        session["cart"] = cart
        flash("Quantity updated.", "success")
    return redirect(url_for("cart"))


@app.route("/cart/remove/<int:product_id>", methods=["POST"])
def remove_from_cart(product_id):
    cart = get_cart()
    if cart.pop(str(product_id), None) is not None:
        session["cart"] = cart
        flash("Item removed from your cart.", "info")
    return redirect(url_for("cart"))


# ---------- Checkout and orders ----------

@app.route("/checkout", methods=["GET", "POST"])
def checkout():
    items, total = cart_items()
    if not items:
        flash("Your cart is empty.", "warning")
        return redirect(url_for("index"))

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()

        if not 1 <= len(name) <= 100:
            flash("Please enter your name (up to 100 characters).", "danger")
        elif not EMAIL_RE.match(email):
            flash("Please enter a valid email address.", "danger")
        else:
            # Simulated payment: nothing is charged and no card details are collected.
            db = get_db()
            cur = db.execute(
                "INSERT INTO orders (customer_name, email, total_cents, created_at) VALUES (?, ?, ?, ?)",
                (name, email, total, datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
            )
            order_id = cur.lastrowid
            db.executemany(
                """INSERT INTO order_items (order_id, product_id, product_name, unit_price_cents, quantity)
                   VALUES (?, ?, ?, ?, ?)""",
                [(order_id, i["id"], i["name"], i["price_cents"], i["quantity"]) for i in items],
            )
            db.commit()

            session["cart"] = {}
            session["order_ids"] = session.get("order_ids", []) + [order_id]
            flash("Order placed successfully (simulated payment).", "success")
            return redirect(url_for("order_detail", order_id=order_id))
    return render_template("checkout.html", items=items, total=total)


@app.route("/orders")
def orders():
    ids = session.get("order_ids", [])
    rows = []
    if ids:
        db = get_db()
        for oid in sorted(ids, reverse=True):
            row = db.execute("SELECT * FROM orders WHERE id = ?", (oid,)).fetchone()
            if row is not None:
                rows.append(row)
    return render_template("orders.html", orders=rows)


@app.route("/orders/<int:order_id>")
def order_detail(order_id):
    # Only orders placed in this browser session can be viewed.
    if order_id not in session.get("order_ids", []):
        abort(404)
    db = get_db()
    order = db.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
    if order is None:
        abort(404)
    items = db.execute("SELECT * FROM order_items WHERE order_id = ?", (order_id,)).fetchall()
    return render_template("order_detail.html", order=order, items=items)


@app.errorhandler(404)
def not_found(e):
    return render_template("404.html"), 404


init_db()

if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1", port=5010)
