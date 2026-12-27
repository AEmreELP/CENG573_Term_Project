from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import os
from pathlib import Path
import secrets
import sqlite3
from flask import Flask, g, jsonify, render_template, request
from werkzeug.exceptions import HTTPException, RequestEntityTooLarge

from werkzeug.serving import WSGIRequestHandler


class HardenedRequestHandler(WSGIRequestHandler):
    server_version = "AppServer"
    sys_version = ""

    def version_string(self):
        return "AppServer"


WSGIRequestHandler.version_string = lambda self: "AppServer"

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DB_PATH = BASE_DIR / "products_api.db"
MAX_PRICE = Decimal("1000000000.00")
MAX_STOCK = 1_000_000_000


def utc_timestamp():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def serialize_product(row):
    return {
        "id": row["id"],
        "name": row["name"],
        "description": row["description"],
        "price": round(float(row["price"]), 2),
        "stock_quantity": row["stock_quantity"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def parse_price(raw_price):
    if raw_price is None or isinstance(raw_price, bool):
        return None, "Price is required and must be a valid non-negative number."
    if not isinstance(raw_price, (int, float, str)):
        return None, "Price must be a number."
    text_val = str(raw_price).strip()
    if not text_val:
        return None, "Price is required."
    try:
        dec = Decimal(text_val)
    except InvalidOperation:
        return None, "Price must be a valid decimal number."

    if not dec.is_finite():
        return None, "Price must be a finite number."
    if dec < Decimal("0"):
        return None, "Price cannot be negative."
    if dec > MAX_PRICE:
        return None, "Price exceeds the maximum allowed value."
    if dec.as_tuple().exponent < -2:
        return None, "Price can have at most 2 decimal places."

    return float(dec.quantize(Decimal("0.01"))), None


def parse_stock_quantity(raw_stock):
    if raw_stock is None or isinstance(raw_stock, bool):
        return None, "Stock quantity is required and must be a non-negative integer."
    if isinstance(raw_stock, int):
        stock_val = raw_stock
    elif isinstance(raw_stock, str):
        stripped = raw_stock.strip()
        if not stripped:
            return None, "Stock quantity is required."
        try:
            stock_val = int(stripped)
        except ValueError:
            return None, "Stock quantity must be a whole integer."
    else:
        return None, "Stock quantity must be a whole integer."

    if stock_val < 0:
        return None, "Stock quantity cannot be negative."
    if stock_val > MAX_STOCK:
        return None, "Stock quantity exceeds the maximum allowed value."

    return stock_val, None


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SECRET_KEY=os.environ.get("FLASK_SECRET_KEY") or secrets.token_hex(32),
        DATABASE=str(DEFAULT_DB_PATH),
        MAX_CONTENT_LENGTH=64 * 1024,  # 64 KB max JSON payload
    )

    if test_config is not None:
        app.config.update(test_config)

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
                    description TEXT NOT NULL DEFAULT '',
                    price REAL NOT NULL CHECK (price >= 0),
                    stock_quantity INTEGER NOT NULL CHECK (stock_quantity >= 0),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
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

    @app.errorhandler(RequestEntityTooLarge)
    def handle_payload_too_large(error):
        return jsonify({"error": "Request payload exceeds the 64 KB size limit."}), 413

    @app.errorhandler(HTTPException)
    def handle_http_exception(error):
        return (
            jsonify(
                {
                    "error": error.name,
                    "message": error.description,
                    "status": error.code,
                }
            ),
            error.code,
        )

    def parse_json_body():
        if not request.is_json:
            return None, (
                jsonify({"error": "Content-Type must be application/json."}),
                415,
            )
        data = request.get_json(silent=True)
        if data is None or not isinstance(data, dict):
            return None, (
                jsonify({"error": "Request body must be a valid JSON object."}),
                400,
            )
        return data, None

    def validate_product_payload(data, partial=False, current_product=None):
        errors = {}
        has_name = "name" in data
        has_description = "description" in data
        has_price = "price" in data
        has_stock = "stock_quantity" in data or "stock" in data

        if partial and not (has_name or has_description or has_price or has_stock):
            errors["body"] = (
                "Provide at least one field to update (name, description, price, or stock_quantity)."
            )
            return None, errors

        if has_name or not partial:
            raw_name = data.get("name")
            if not isinstance(raw_name, str) or not raw_name.strip():
                errors["name"] = "Product name is required and must be a non-empty string."
                name = ""
            else:
                name = raw_name.strip()
                if len(name) > 120:
                    errors["name"] = "Product name must be 120 characters or fewer."
        else:
            name = current_product["name"]

        if has_description:
            raw_desc = data.get("description")
            if raw_desc is None:
                description = ""
            elif not isinstance(raw_desc, str):
                errors["description"] = "Description must be a string."
                description = ""
            else:
                description = raw_desc.strip()
                if len(description) > 1000:
                    errors["description"] = (
                        "Description must be 1000 characters or fewer."
                    )
        elif partial and current_product is not None:
            description = current_product["description"]
        else:
            description = ""

        if has_price or not partial:
            price_val, price_err = parse_price(data.get("price"))
            if price_err:
                errors["price"] = price_err
                price_val = 0.0
        else:
            price_val = float(current_product["price"])

        if has_stock or not partial:
            raw_stock = (
                data.get("stock_quantity")
                if "stock_quantity" in data
                else data.get("stock")
            )
            stock_val, stock_err = parse_stock_quantity(raw_stock)
            if stock_err:
                errors["stock_quantity"] = stock_err
                stock_val = 0
        else:
            stock_val = int(current_product["stock_quantity"])

        cleaned = {
            "name": name,
            "description": description,
            "price": price_val,
            "stock_quantity": stock_val,
        }
        return cleaned, errors

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.route("/api/products", methods=["GET"])
    @app.route("/products", methods=["GET"])
    def get_all_products():
        rows = (
            get_db()
            .execute(
                """
                SELECT id, name, description, price, stock_quantity, created_at, updated_at
                FROM products
                ORDER BY id ASC
                """
            )
            .fetchall()
        )
        products = [serialize_product(row) for row in rows]
        return jsonify({"count": len(products), "products": products}), 200

    @app.route("/api/products", methods=["POST"])
    @app.route("/products", methods=["POST"])
    def create_product():
        data, err_response = parse_json_body()
        if err_response is not None:
            return err_response

        cleaned, errors = validate_product_payload(data, partial=False)
        if errors:
            return jsonify({"error": "Validation failed.", "details": errors}), 400

        now = utc_timestamp()
        db = get_db()
        cur = db.execute(
            """
            INSERT INTO products (name, description, price, stock_quantity, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                cleaned["name"],
                cleaned["description"],
                cleaned["price"],
                cleaned["stock_quantity"],
                now,
                now,
            ),
        )
        db.commit()
        new_id = cur.lastrowid

        created_row = db.execute(
            """
            SELECT id, name, description, price, stock_quantity, created_at, updated_at
            FROM products
            WHERE id = ?
            """,
            (new_id,),
        ).fetchone()
        return (
            jsonify(
                {
                    "message": "Product created.",
                    "product": serialize_product(created_row),
                }
            ),
            201,
        )

    @app.route("/api/products/<int:product_id>", methods=["GET"])
    @app.route("/products/<int:product_id>", methods=["GET"])
    def get_product_by_id(product_id):
        row = (
            get_db()
            .execute(
                """
                SELECT id, name, description, price, stock_quantity, created_at, updated_at
                FROM products
                WHERE id = ?
                """,
                (product_id,),
            )
            .fetchone()
        )
        if row is None:
            return jsonify({"error": "Product not found."}), 404
        return jsonify({"product": serialize_product(row)}), 200

    @app.route("/api/products/<int:product_id>", methods=["PUT", "PATCH"])
    @app.route("/products/<int:product_id>", methods=["PUT", "PATCH"])
    def update_product(product_id):
        db = get_db()
        existing = db.execute(
            """
            SELECT id, name, description, price, stock_quantity, created_at, updated_at
            FROM products
            WHERE id = ?
            """,
            (product_id,),
        ).fetchone()
        if existing is None:
            return jsonify({"error": "Product not found."}), 404

        data, err_response = parse_json_body()
        if err_response is not None:
            return err_response

        cleaned, errors = validate_product_payload(
            data, partial=True, current_product=existing
        )
        if errors:
            return jsonify({"error": "Validation failed.", "details": errors}), 400

        now = utc_timestamp()
        db.execute(
            """
            UPDATE products
            SET name = ?, description = ?, price = ?, stock_quantity = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                cleaned["name"],
                cleaned["description"],
                cleaned["price"],
                cleaned["stock_quantity"],
                now,
                product_id,
            ),
        )
        db.commit()

        updated_row = db.execute(
            """
            SELECT id, name, description, price, stock_quantity, created_at, updated_at
            FROM products
            WHERE id = ?
            """,
            (product_id,),
        ).fetchone()
        return (
            jsonify(
                {
                    "message": "Product updated.",
                    "product": serialize_product(updated_row),
                }
            ),
            200,
        )

    @app.route("/api/products/<int:product_id>", methods=["DELETE"])
    @app.route("/products/<int:product_id>", methods=["DELETE"])
    def delete_product(product_id):
        db = get_db()
        existing = db.execute(
            "SELECT id FROM products WHERE id = ?",
            (product_id,),
        ).fetchone()
        if existing is None:
            return jsonify({"error": "Product not found."}), 404

        db.execute("DELETE FROM products WHERE id = ?", (product_id,))
        db.commit()
        return (
            jsonify({"message": "Product deleted.", "deleted_id": product_id}),
            200,
        )

    return app


app = create_app()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5001))
    app.run(host="127.0.0.1", port=port, debug=False, request_handler=HardenedRequestHandler)
