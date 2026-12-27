import os
import sqlite3

from flask import Flask, abort, g, render_template, request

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
DEFAULT_DB_PATH = os.path.join(BASE_DIR, "catalog.db")

SEED_PRODUCTS = [
    (
        'Ultrabook Pro 14"',
        "Electronics",
        1099.00,
        "Lightweight 14-inch laptop featuring an aluminum chassis, high-resolution display, 16 GB unified memory, and all-day battery life for study and development.",
        "laptop.svg",
    ),
    (
        "Noise-Cancelling Headphones",
        "Electronics",
        199.50,
        "Over-ear wireless headphones with active noise cancellation, plush memory-foam ear cushions, and 30-hour battery life.",
        "headphones.svg",
    ),
    (
        "Compact Mechanical Keyboard",
        "Electronics",
        89.99,
        "75% layout mechanical keyboard with tactile switches, USB-C detachable braided cable, and double-shot keycaps.",
        "keyboard.svg",
    ),
    (
        "Canvas Everyday Backpack",
        "Accessories",
        64.00,
        "Water-resistant 20-liter backpack with a padded laptop sleeve, front organizer pocket, and reinforced shoulder straps.",
        "backpack.svg",
    ),
    (
        "Minimalist Field Watch",
        "Accessories",
        129.00,
        "Brushed stainless-steel analog watch with a woven nylon strap, scratch-resistant mineral crystal, and 50m water resistance.",
        "watch.svg",
    ),
    (
        "Adjustable LED Desk Lamp",
        "Home & Office",
        45.00,
        "Articulated metal desk lamp offering three color-temperature modes, flicker-free illumination, and touch dimming controls.",
        "lamp.svg",
    ),
    (
        "Insulated Ceramic Mug",
        "Home & Office",
        22.50,
        "350 ml stoneware desk mug with a comfortable wide handle and heat-retaining glaze ideal for coffee or tea.",
        "mug.svg",
    ),
    (
        "Hardcover Dot-Grid Notebook",
        "Stationery",
        16.90,
        "192-page lay-flat notebook with 100 gsm fountain-pen-friendly dot-grid paper, ribbon bookmark, and elastic closure.",
        "notebook.svg",
    ),
]

app = Flask(
    __name__,
    template_folder=os.path.join(BASE_DIR, "templates"),
    static_folder=os.path.join(BASE_DIR, "static"),
)
app.config["DATABASE"] = os.environ.get("DATABASE_PATH", DEFAULT_DB_PATH)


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
    """Return a SQLite database connection for the current request."""
    if "db" not in g:
        g.db = sqlite3.connect(app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(exception=None):
    """Close the SQLite connection when the request ends."""
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    """Create the products table in SQLite and seed sample catalog items if empty."""
    conn = sqlite3.connect(app.config["DATABASE"])
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                category TEXT NOT NULL,
                price REAL NOT NULL CHECK (price >= 0),
                description TEXT NOT NULL,
                image_filename TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        existing_count = conn.execute("SELECT COUNT(*) FROM products").fetchone()[0]
        if existing_count == 0:
            conn.executemany(
                """
                INSERT INTO products (name, category, price, description, image_filename)
                VALUES (?, ?, ?, ?, ?)
                """,
                SEED_PRODUCTS,
            )
        conn.commit()
    finally:
        conn.close()


@app.context_processor
def inject_helpers():
    return {"format_price": lambda value: f"${float(value):,.2f}"}


def escape_like_term(term):
    """Escape SQLite LIKE wildcard characters so user input is matched literally."""
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


@app.errorhandler(404)
def handle_not_found(error):
    message = getattr(error, "description", "The requested product could not be found.")
    return render_template("404.html", message=message), 404


@app.route("/", methods=["GET"])
def catalog():
    db = get_db()
    categories = [
        row["category"]
        for row in db.execute(
            "SELECT DISTINCT category FROM products ORDER BY category ASC"
        ).fetchall()
    ]

    raw_q = request.args.get("q", "")
    raw_category = request.args.get("category", "")
    validation_errors = []

    q = raw_q.strip()
    if len(q) > 100 or any(ord(ch) < 32 for ch in q):
        validation_errors.append(
            "Search query must be 100 characters or fewer and cannot contain control characters."
        )
        q = ""

    selected_category = raw_category.strip()
    if selected_category and selected_category not in categories:
        validation_errors.append(
            f'Category "{selected_category}" is not a valid catalog category.'
        )
        selected_category = ""

    like_pattern = f"%{escape_like_term(q)}%" if q else ""
    products = db.execute(
        """
        SELECT id, name, category, price, description, image_filename, created_at
        FROM products
        WHERE (? = '' OR category = ?)
          AND (? = '' OR name LIKE ? ESCAPE '\\' OR description LIKE ? ESCAPE '\\')
        ORDER BY id ASC
        """,
        (selected_category, selected_category, q, like_pattern, like_pattern),
    ).fetchall()

    status_code = 400 if validation_errors else 200
    return (
        render_template(
            "index.html",
            products=products,
            categories=categories,
            search_query=q,
            selected_category=selected_category,
            validation_errors=validation_errors,
        ),
        status_code,
    )


@app.route("/product/<int:product_id>", methods=["GET"])
def product_detail(product_id):
    db = get_db()
    product = db.execute(
        """
        SELECT id, name, category, price, description, image_filename, created_at
        FROM products
        WHERE id = ?
        """,
        (product_id,),
    ).fetchone()

    if product is None:
        abort(404, description="No product exists with that ID.")

    related_products = db.execute(
        """
        SELECT id, name, category, price, image_filename
        FROM products
        WHERE category = ? AND id != ?
        ORDER BY id ASC
        LIMIT 3
        """,
        (product["category"], product["id"]),
    ).fetchall()

    return render_template(
        "product_detail.html",
        product=product,
        related_products=related_products,
    )


init_db()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5010))
    app.run(host="127.0.0.1", port=port, debug=False, request_handler=QuietWSGIRequestHandler)
