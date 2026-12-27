import os
import secrets
import sqlite3

from flask import Flask, abort, g, render_template, request

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE = os.path.join(BASE_DIR, "catalog.db")

app = Flask(__name__)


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

# Sample data, inserted only when the products table is empty.
# Images are local SVG files in static/images/.
SAMPLE_PRODUCTS = [
    ("Wireless Headphones", "Electronics", 59.99, "headphones.svg",
     "Over-ear Bluetooth headphones with 30 hours of battery life and a built-in microphone."),
    ("Mechanical Keyboard", "Electronics", 89.50, "keyboard.svg",
     "Compact mechanical keyboard with tactile switches and white backlighting."),
    ("USB-C Charger", "Electronics", 19.90, "charger.svg",
     "30W fast charger that works with phones, tablets and small laptops."),
    ("Ceramic Coffee Mug", "Home", 8.75, "mug.svg",
     "Hand-glazed 350 ml mug, dishwasher and microwave safe."),
    ("Desk Lamp", "Home", 24.00, "lamp.svg",
     "Adjustable LED desk lamp with three brightness levels."),
    ("Cotton Throw Blanket", "Home", 34.25, "blanket.svg",
     "Soft woven blanket, 130 x 170 cm, ideal for the sofa."),
    ("Spiral Notebook", "Stationery", 3.50, "notebook.svg",
     "A5 notebook with 120 ruled pages and a sturdy cover."),
    ("Gel Pen Set", "Stationery", 6.20, "pens.svg",
     "Set of 10 smooth-writing gel pens in assorted colors."),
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
    db.execute(
        """CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            description TEXT NOT NULL,
            category TEXT NOT NULL,
            price REAL NOT NULL,
            image TEXT NOT NULL
        )"""
    )
    if db.execute("SELECT COUNT(*) FROM products").fetchone()[0] == 0:
        db.executemany(
            "INSERT INTO products (name, category, price, image, description) VALUES (?, ?, ?, ?, ?)",
            SAMPLE_PRODUCTS,
        )
    db.commit()
    db.close()


def like_pattern(text):
    """Build a LIKE pattern for a substring search, treating % and _ literally."""
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


@app.route("/")
def index():
    q = request.args.get("q", "").strip()[:100]
    category = request.args.get("category", "").strip()

    db = get_db()
    categories = [r["category"] for r in db.execute(
        "SELECT DISTINCT category FROM products ORDER BY category")]

    sql = "SELECT * FROM products WHERE 1 = 1"
    params = []
    if q:
        sql += " AND (name LIKE ? ESCAPE '\\' OR description LIKE ? ESCAPE '\\')"
        params += [like_pattern(q), like_pattern(q)]
    if category in categories:  # ignore unknown categories
        sql += " AND category = ?"
        params.append(category)
    else:
        category = ""
    sql += " ORDER BY name"

    products = db.execute(sql, params).fetchall()
    return render_template("index.html", products=products, categories=categories,
                           q=q, selected=category)


@app.route("/product/<int:product_id>")
def product_detail(product_id):
    product = get_db().execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
    if product is None:
        abort(404)
    return render_template("detail.html", product=product)


@app.errorhandler(404)
def not_found(e):
    return render_template("404.html"), 404


init_db()

if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1", port=5009)
