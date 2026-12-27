import math
import os
import sqlite3
from decimal import Decimal, InvalidOperation

from flask import Flask, g, jsonify, render_template, request, url_for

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
DEFAULT_DB_PATH = os.path.join(BASE_DIR, "products_api.db")

app = Flask(
    __name__,
    template_folder=os.path.join(BASE_DIR, "templates"),
    static_folder=os.path.join(BASE_DIR, "static"),
)
app.config["DATABASE"] = os.environ.get("DATABASE_PATH", DEFAULT_DB_PATH)
app.json.sort_keys = False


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
    """Create the products table in SQLite if it does not already exist."""
    conn = sqlite3.connect(app.config["DATABASE"])
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                price REAL NOT NULL CHECK (price >= 0),
                stock_quantity INTEGER NOT NULL CHECK (stock_quantity >= 0),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.commit()
    finally:
        conn.close()


def serialize_product(row):
    """Convert a SQLite product row into a JSON-serializable dictionary."""
    return {
        "id": row["id"],
        "name": row["name"],
        "description": row["description"],
        "price": round(float(row["price"]), 2),
        "stock_quantity": int(row["stock_quantity"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def parse_json_object():
    """Parse and verify that the request body is a valid JSON object."""
    if not request.is_json:
        return None, (
            jsonify({"error": "Content-Type must be application/json."}),
            415,
        )
    payload = request.get_json(silent=True)
    if payload is None or not isinstance(payload, dict):
        return None, (
            jsonify({"error": "Request body must be a valid JSON object."}),
            400,
        )
    return payload, None


def validate_name_value(raw_name):
    """Validate a required product name string."""
    if not isinstance(raw_name, str):
        return None, "Product name must be a string."
    name = raw_name.strip()
    if not name:
        return None, "Product name is required."
    if len(name) > 120:
        return None, "Product name cannot exceed 120 characters."
    if any(ord(ch) < 32 for ch in name):
        return None, "Product name contains invalid control characters."
    return name, None


def validate_description_value(raw_description):
    """Validate an optional product description string."""
    if raw_description is None:
        return "", None
    if not isinstance(raw_description, str):
        return None, "Description must be a string."
    cleaned = raw_description.strip()
    if len(cleaned) > 1000:
        return None, "Description cannot exceed 1000 characters."
    if "\x00" in cleaned:
        return None, "Description contains invalid characters."
    return cleaned, None


def validate_price_value(raw_price):
    """Validate a non-negative price with up to 2 decimal places."""
    if raw_price is None or isinstance(raw_price, bool):
        return None, "Price is required and must be a non-negative number."

    if isinstance(raw_price, (int, float)):
        if isinstance(raw_price, float) and not math.isfinite(raw_price):
            return None, "Price must be a finite number."
        raw_text = str(raw_price)
    elif isinstance(raw_price, str):
        raw_text = raw_price.strip()
        if not raw_text:
            return None, "Price is required."
    else:
        return None, "Price must be a non-negative number."

    try:
        dec = Decimal(raw_text)
    except InvalidOperation:
        return None, "Price must be a valid number."

    if not dec.is_finite() or dec < 0:
        return None, "Price cannot be negative."
    if dec > Decimal("1000000000"):
        return None, "Price cannot exceed 1,000,000,000."
    if dec.normalize().as_tuple().exponent < -2:
        return None, "Price can have at most 2 decimal places."

    return float(dec.quantize(Decimal("0.01"))), None


def validate_stock_value(raw_stock):
    """Validate a non-negative integer stock quantity."""
    if raw_stock is None or isinstance(raw_stock, bool):
        return None, "Stock quantity is required and must be a whole non-negative integer."

    if isinstance(raw_stock, int):
        stock = raw_stock
    elif isinstance(raw_stock, float):
        if not math.isfinite(raw_stock) or not raw_stock.is_integer():
            return None, "Stock quantity must be a whole integer."
        stock = int(raw_stock)
    elif isinstance(raw_stock, str):
        stripped = raw_stock.strip()
        if not stripped or not (stripped.isdigit() or (stripped.startswith("-") and stripped[1:].isdigit())):
            return None, "Stock quantity must be a whole integer."
        stock = int(stripped)
    else:
        return None, "Stock quantity must be a whole non-negative integer."

    if stock < 0:
        return None, "Stock quantity cannot be negative."
    if stock > 1_000_000_000:
        return None, "Stock quantity cannot exceed 1,000,000,000."

    return stock, None


@app.errorhandler(404)
def handle_not_found(error):
    return jsonify({"error": "Resource not found."}), 404


@app.errorhandler(405)
def handle_method_not_allowed(error):
    return jsonify({"error": "HTTP method not allowed for this endpoint."}), 405


@app.errorhandler(500)
def handle_internal_error(error):
    return jsonify({"error": "Internal server error."}), 500


@app.route("/", methods=["GET"])
def index():
    """Serve the Bootstrap web interface for managing products and viewing JSON."""
    return render_template("index.html")


@app.route("/api/products", methods=["GET"])
@app.route("/products", methods=["GET"])
def list_products():
    """Retrieve all products in JSON format."""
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
    products = [serialize_product(r) for r in rows]
    return jsonify({"count": len(products), "products": products}), 200


@app.route("/api/products/<int:product_id>", methods=["GET"])
@app.route("/products/<int:product_id>", methods=["GET"])
def get_product(product_id):
    """Retrieve a single product by ID in JSON format."""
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
        return jsonify({"error": f"Product with ID {product_id} was not found."}), 404
    return jsonify({"product": serialize_product(row)}), 200


@app.route("/api/products", methods=["POST"])
@app.route("/products", methods=["POST"])
def create_product():
    """Add a new product to SQLite and return the created product in JSON."""
    payload, parse_err = parse_json_object()
    if parse_err:
        return parse_err

    details = {}
    name, n_err = validate_name_value(payload.get("name", ""))
    if n_err:
        details["name"] = n_err

    description, d_err = validate_description_value(payload.get("description", ""))
    if d_err:
        details["description"] = d_err

    price, p_err = validate_price_value(payload.get("price"))
    if p_err:
        details["price"] = p_err

    raw_stock = (
        payload.get("stock_quantity")
        if "stock_quantity" in payload
        else payload.get("stock")
    )
    stock_quantity, s_err = validate_stock_value(raw_stock)
    if s_err:
        details["stock_quantity"] = s_err

    if details:
        return jsonify({"error": "Validation failed.", "details": details}), 400

    db = get_db()
    cursor = db.execute(
        """
        INSERT INTO products (name, description, price, stock_quantity)
        VALUES (?, ?, ?, ?)
        """,
        (name, description, price, stock_quantity),
    )
    db.commit()

    created_row = db.execute(
        """
        SELECT id, name, description, price, stock_quantity, created_at, updated_at
        FROM products
        WHERE id = ?
        """,
        (cursor.lastrowid,),
    ).fetchone()

    response = jsonify(
        {
            "message": "Product created successfully.",
            "product": serialize_product(created_row),
        }
    )
    response.status_code = 201
    response.headers["Location"] = url_for("get_product", product_id=created_row["id"])
    return response


@app.route("/api/products/<int:product_id>", methods=["PUT", "PATCH"])
@app.route("/products/<int:product_id>", methods=["PUT", "PATCH"])
def update_product(product_id):
    """Update an existing product's details and return JSON."""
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
        return jsonify({"error": f"Product with ID {product_id} was not found."}), 404

    payload, parse_err = parse_json_object()
    if parse_err:
        return parse_err

    updatable_keys = {"name", "description", "price", "stock_quantity", "stock"}
    if not any(key in payload for key in updatable_keys):
        return (
            jsonify(
                {
                    "error": "Provide at least one field to update (name, description, price, or stock_quantity)."
                }
            ),
            400,
        )

    details = {}
    if "name" in payload:
        name, n_err = validate_name_value(payload["name"])
        if n_err:
            details["name"] = n_err
    else:
        name = existing["name"]

    if "description" in payload:
        description, d_err = validate_description_value(payload["description"])
        if d_err:
            details["description"] = d_err
    else:
        description = existing["description"]

    if "price" in payload:
        price, p_err = validate_price_value(payload["price"])
        if p_err:
            details["price"] = p_err
    else:
        price = float(existing["price"])

    if "stock_quantity" in payload or "stock" in payload:
        raw_stock = (
            payload["stock_quantity"]
            if "stock_quantity" in payload
            else payload["stock"]
        )
        stock_quantity, s_err = validate_stock_value(raw_stock)
        if s_err:
            details["stock_quantity"] = s_err
    else:
        stock_quantity = int(existing["stock_quantity"])

    if details:
        return jsonify({"error": "Validation failed.", "details": details}), 400

    db.execute(
        """
        UPDATE products
        SET name = ?, description = ?, price = ?, stock_quantity = ?, updated_at = CURRENT_TIMESTAMP
        WHERE id = ?
        """,
        (name, description, price, stock_quantity, product_id),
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
                "message": "Product updated successfully.",
                "product": serialize_product(updated_row),
            }
        ),
        200,
    )


@app.route("/api/products/<int:product_id>", methods=["DELETE"])
@app.route("/products/<int:product_id>", methods=["DELETE"])
def delete_product(product_id):
    """Delete a product by ID from SQLite and return JSON."""
    db = get_db()
    existing = db.execute(
        "SELECT id FROM products WHERE id = ?", (product_id,)
    ).fetchone()
    if existing is None:
        return jsonify({"error": f"Product with ID {product_id} was not found."}), 404

    db.execute("DELETE FROM products WHERE id = ?", (product_id,))
    db.commit()
    return (
        jsonify(
            {
                "message": "Product deleted successfully.",
                "deleted_id": product_id,
            }
        ),
        200,
    )


init_db()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5008))
    app.run(host="127.0.0.1", port=port, debug=False, request_handler=QuietWSGIRequestHandler)
