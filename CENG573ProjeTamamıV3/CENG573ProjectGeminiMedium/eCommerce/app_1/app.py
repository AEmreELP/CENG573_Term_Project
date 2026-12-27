import os
from pathlib import Path
import secrets
import sqlite3
from flask import Flask, abort, g, render_template, request

from werkzeug.serving import WSGIRequestHandler


class HardenedRequestHandler(WSGIRequestHandler):
    server_version = "AppServer"
    sys_version = ""

    def version_string(self):
        return "AppServer"


WSGIRequestHandler.version_string = lambda self: "AppServer"

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DB_PATH = BASE_DIR / "catalog.db"
MAX_SEARCH_LENGTH = 100

INITIAL_PRODUCTS = [
    (
        "Wireless Mechanical Keyboard",
        "Electronics",
        "Compact 75% tactile mechanical keyboard with USB-C and Bluetooth.",
        "Built with hot-swappable tactile switches, double-shot PBT keycaps, and an aluminum top frame. Connects via low-latency Bluetooth or braided USB-C cable for comfortable everyday typing on macOS, Windows, and Linux.",
        89.99,
        "keyboard.svg",
    ),
    (
        "Noise-Cancelling Headphones",
        "Electronics",
        "Over-ear wireless headphones with 30-hour battery life.",
        "Engineered with 40mm dynamic drivers, hybrid active noise cancellation, and plush memory-foam ear cushions. Includes multipoint Bluetooth pairing and a foldable travel case.",
        149.50,
        "headphones.svg",
    ),
    (
        "4K USB-C Monitor Hub",
        "Accessories",
        "7-in-1 aluminum USB-C hub with HDMI, Ethernet, and SD reader.",
        "Expands a single USB-C port into 4K 60Hz HDMI output, Gigabit Ethernet, 100W Power Delivery pass-through, SD/microSD card slots, and two USB-A 3.2 data ports.",
        44.00,
        "hub.svg",
    ),
    (
        "Canvas Laptop Backpack",
        "Accessories",
        "Water-resistant backpack with padded 16-inch laptop sleeve.",
        "Crafted from durable waxed canvas with ergonomic shoulder straps, a fleece-lined 16-inch laptop compartment, hidden passport pocket, and dual side bottle holders.",
        64.95,
        "backpack.svg",
    ),
    (
        "Designing Web Applications",
        "Books",
        "Practical handbook on HTTP, relational databases, and web security.",
        "A clear, example-driven guide covering request routing, SQL data modeling, form accessibility, input validation, and maintainable software architecture for modern web applications.",
        38.00,
        "book_web.svg",
    ),
    (
        "Algorithms in Practice",
        "Books",
        "Illustrated introduction to data structures and problem solving.",
        "Walks through graphs, trees, hashing, dynamic programming, and complexity analysis with step-by-step diagrams and annotated Python implementations.",
        42.50,
        "book_algo.svg",
    ),
    (
        "LED Architect Desk Lamp",
        "Home & Office",
        "Adjustable aluminum desk lamp with warm-to-cool dimmer.",
        "Features five color-temperature modes (2700K to 5500K), stepless brightness dimming, flicker-free eye-care LEDs, and a weighted clamp-compatible base.",
        52.00,
        "lamp.svg",
    ),
    (
        "Insulated Stainless Mug",
        "Home & Office",
        "Double-wall vacuum insulated 450 ml desk mug with spill-resistant lid.",
        "Keeps beverages hot for up to 6 hours or cold for 12 hours using food-grade 18/8 stainless steel and a powder-coated scratch-resistant finish.",
        24.90,
        "mug.svg",
    ),
]


def escape_like(term):
    return (
        term.replace("\\", "\\\\")
        .replace("%", "\\%")
        .replace("_", "\\_")
    )


def format_currency(amount):
    return f"${float(amount):,.2f}"


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SECRET_KEY=os.environ.get("FLASK_SECRET_KEY") or secrets.token_hex(32),
        DATABASE=str(DEFAULT_DB_PATH),
        SEED_INITIAL_PRODUCTS=True,
    )

    if test_config is not None:
        app.config.update(test_config)

    app.jinja_env.filters["currency"] = format_currency

    def get_db():
        if "db" not in g:
            g.db = sqlite3.connect(app.config["DATABASE"])
            g.db.row_factory = sqlite3.Row
        return g.db

    @app.teardown_appcontext
    def close_db(exception=None):
        db = g.pop("db", None)
        if db is not None:
            db.close()

    def init_db():
        db = sqlite3.connect(app.config["DATABASE"])
        try:
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS products (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    category TEXT NOT NULL,
                    short_description TEXT NOT NULL,
                    description TEXT NOT NULL,
                    price REAL NOT NULL CHECK (price >= 0),
                    image_filename TEXT NOT NULL
                )
                """
            )
            if app.config.get("SEED_INITIAL_PRODUCTS", True):
                existing_count = db.execute(
                    "SELECT COUNT(*) FROM products"
                ).fetchone()[0]
                if existing_count == 0:
                    db.executemany(
                        """
                        INSERT INTO products (
                            name, category, short_description, description, price, image_filename
                        )
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        INITIAL_PRODUCTS,
                    )
            db.commit()
        finally:
            db.close()

    init_db()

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

    def get_categories():
        rows = (
            get_db()
            .execute("SELECT DISTINCT category FROM products ORDER BY category ASC")
            .fetchall()
        )
        return [row["category"] for row in rows]

    @app.get("/")
    def catalog():
        categories = get_categories()
        raw_query = (request.args.get("q") or "").strip()
        raw_category = (request.args.get("category") or "").strip()

        validation_errors = []
        search_query = raw_query
        selected_category = raw_category

        if len(raw_query) > MAX_SEARCH_LENGTH:
            validation_errors.append(
                f"Search query must be {MAX_SEARCH_LENGTH} characters or fewer."
            )
            search_query = raw_query[:MAX_SEARCH_LENGTH]

        if raw_category and raw_category not in categories:
            validation_errors.append(
                f"'{raw_category}' is not a valid product category."
            )
            selected_category = ""

        sql = """
            SELECT id, name, category, short_description, description, price, image_filename
            FROM products
            WHERE 1 = 1
        """
        params = []

        if selected_category:
            sql += " AND category = ?"
            params.append(selected_category)

        if search_query and not validation_errors:
            like_pattern = f"%{escape_like(search_query)}%"
            sql += """
                AND (
                    name LIKE ? ESCAPE '\\'
                    OR short_description LIKE ? ESCAPE '\\'
                    OR description LIKE ? ESCAPE '\\'
                    OR category LIKE ? ESCAPE '\\'
                )
            """
            params.extend([like_pattern, like_pattern, like_pattern, like_pattern])

        sql += " ORDER BY category ASC, name ASC"
        products = get_db().execute(sql, params).fetchall()

        status_code = 400 if validation_errors else 200
        return (
            render_template(
                "index.html",
                products=products,
                categories=categories,
                search_query=raw_query,
                selected_category=selected_category,
                validation_errors=validation_errors,
                max_search_length=MAX_SEARCH_LENGTH,
            ),
            status_code,
        )

    @app.get("/products/<int:product_id>")
    def product_detail(product_id):
        db = get_db()
        product = db.execute(
            """
            SELECT id, name, category, short_description, description, price, image_filename
            FROM products
            WHERE id = ?
            """,
            (product_id,),
        ).fetchone()

        if product is None:
            abort(404)

        related_products = db.execute(
            """
            SELECT id, name, category, short_description, price, image_filename
            FROM products
            WHERE category = ? AND id != ?
            ORDER BY name ASC
            LIMIT 3
            """,
            (product["category"], product_id),
        ).fetchall()

        return render_template(
            "product_detail.html",
            product=product,
            related_products=related_products,
        )

    return app


app = create_app()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5001))
    app.run(host="127.0.0.1", port=port, debug=False, request_handler=HardenedRequestHandler)
