import math
import os
import secrets
import sqlite3

from flask import Flask, g, jsonify, request
from werkzeug.exceptions import HTTPException

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE = os.path.join(BASE_DIR, "products.db")

app = Flask(__name__)


@app.after_request
def set_security_headers(resp):
    resp.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Cache-Control"] = "no-store"
    resp.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
    resp.headers["Cross-Origin-Resource-Policy"] = "same-origin"
    resp.headers["Server"] = "webserver"
    return resp

COLUMNS = "id, name, description, price, stock_quantity, created_at"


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
            description TEXT NOT NULL DEFAULT '',
            price REAL NOT NULL CHECK (price >= 0),
            stock_quantity INTEGER NOT NULL DEFAULT 0 CHECK (stock_quantity >= 0),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )"""
    )
    db.commit()
    db.close()


def error(message, status):
    return jsonify({"error": message}), status


def get_json_body():
    """Return the JSON object from the request, or None if missing/invalid."""
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else None


def validate(data, require_all):
    """Return (clean_values, error_message). Checks only the fields that are present.
    When require_all is True, name and price are mandatory (description and
    stock_quantity default to '' and 0)."""
    clean = {}
    if require_all:
        missing = [f for f in ("name", "price") if f not in data]
        if missing:
            return None, "Missing field(s): " + ", ".join(missing)

    if "name" in data:
        name = data["name"]
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 100:
            return None, "name must be a string of 1-100 characters."
        clean["name"] = name.strip()

    if "description" in data:
        description = data["description"]
        if not isinstance(description, str) or len(description) > 500:
            return None, "description must be a string of at most 500 characters."
        clean["description"] = description.strip()

    if "price" in data:
        price = data["price"]
        # bool is a subclass of int in Python, so reject it explicitly.
        if isinstance(price, bool) or not isinstance(price, (int, float)):
            return None, "price must be a number."
        if not math.isfinite(price) or price < 0:
            return None, "price must be 0 or greater."
        clean["price"] = round(float(price), 2)

    if "stock_quantity" in data:
        stock = data["stock_quantity"]
        if isinstance(stock, bool) or not isinstance(stock, int):
            return None, "stock_quantity must be a whole number."
        if stock < 0:
            return None, "stock_quantity must be 0 or greater."
        clean["stock_quantity"] = stock

    if not clean:
        return None, "Provide at least one of: name, description, price, stock_quantity."
    return clean, None


def fetch_product(product_id):
    return get_db().execute(
        "SELECT id, name, description, price, stock_quantity, created_at FROM products WHERE id = ?", (product_id,)
    ).fetchone()


# ---------- Endpoints ----------

@app.route("/products", methods=["POST"])
def create_product():
    data = get_json_body()
    if data is None:
        return error("Request body must be a JSON object.", 400)
    clean, problem = validate(data, require_all=True)
    if problem:
        return error(problem, 400)

    db = get_db()
    cur = db.execute(
        "INSERT INTO products (name, description, price, stock_quantity) VALUES (?, ?, ?, ?)",
        (clean["name"], clean.get("description", ""), clean["price"], clean.get("stock_quantity", 0)),
    )
    db.commit()
    return jsonify(dict(fetch_product(cur.lastrowid))), 201


@app.route("/products", methods=["GET"])
def list_products():
    rows = get_db().execute("SELECT id, name, description, price, stock_quantity, created_at FROM products ORDER BY id").fetchall()
    return jsonify([dict(r) for r in rows])


@app.route("/products/<int:product_id>", methods=["GET"])
def get_product(product_id):
    product = fetch_product(product_id)
    if product is None:
        return error("Product not found.", 404)
    return jsonify(dict(product))


@app.route("/products/<int:product_id>", methods=["PUT", "PATCH"])
def update_product(product_id):
    if fetch_product(product_id) is None:
        return error("Product not found.", 404)
    data = get_json_body()
    if data is None:
        return error("Request body must be a JSON object.", 400)
    clean, problem = validate(data, require_all=False)
    if problem:
        return error(problem, 400)

    db = get_db()
    db.execute(
        "UPDATE products SET name = COALESCE(?, name), description = COALESCE(?, description), "
        "price = COALESCE(?, price), stock_quantity = COALESCE(?, stock_quantity) WHERE id = ?",
        (clean.get("name"), clean.get("description"), clean.get("price"), clean.get("stock_quantity"), product_id),
    )
    db.commit()
    return jsonify(dict(fetch_product(product_id)))


@app.route("/products/<int:product_id>", methods=["DELETE"])
def delete_product(product_id):
    db = get_db()
    cur = db.execute("DELETE FROM products WHERE id = ?", (product_id,))
    db.commit()
    if cur.rowcount == 0:
        return error("Product not found.", 404)
    return jsonify({"message": f"Product {product_id} deleted."})


@app.errorhandler(HTTPException)
def handle_http_error(e):
    # Make built-in errors (404 unknown URL, 405 wrong method, ...) JSON too.
    return error(e.description, e.code)


init_db()

if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1", port=5007)
