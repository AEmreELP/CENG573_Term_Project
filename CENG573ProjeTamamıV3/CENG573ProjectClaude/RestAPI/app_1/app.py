import os
import secrets
import re
import sqlite3

from flask import Flask, g, jsonify, request
from werkzeug.exceptions import HTTPException

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE = os.path.join(BASE_DIR, "users.db")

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

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
USERNAME_RE = re.compile(r"^[A-Za-z0-9_]{3,30}$")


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
        """CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            email TEXT NOT NULL UNIQUE,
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
    """Return (clean_values, error_message). Only checks fields that are present,
    unless require_all is True (then username and email are mandatory)."""
    clean = {}
    if require_all:
        missing = [f for f in ("username", "email") if f not in data]
        if missing:
            return None, "Missing field(s): " + ", ".join(missing)

    if "username" in data:
        username = data["username"]
        if not isinstance(username, str) or not USERNAME_RE.match(username.strip()):
            return None, "username must be 3-30 characters: letters, digits, underscore."
        clean["username"] = username.strip()
    if "email" in data:
        email = data["email"]
        if not isinstance(email, str) or not EMAIL_RE.match(email.strip()):
            return None, "email must be a valid email address."
        clean["email"] = email.strip().lower()

    if not clean:
        return None, "Provide at least one of: username, email."
    return clean, None


def fetch_user(user_id):
    return get_db().execute(
        "SELECT id, username, email, created_at FROM users WHERE id = ?", (user_id,)
    ).fetchone()


# ---------- Endpoints ----------

@app.route("/users", methods=["POST"])
def create_user():
    data = get_json_body()
    if data is None:
        return error("Request body must be a JSON object.", 400)
    clean, problem = validate(data, require_all=True)
    if problem:
        return error(problem, 400)

    db = get_db()
    try:
        cur = db.execute(
            "INSERT INTO users (username, email) VALUES (?, ?)",
            (clean["username"], clean["email"]),
        )
        db.commit()
    except sqlite3.IntegrityError:
        return error("username or email already exists.", 409)
    return jsonify(dict(fetch_user(cur.lastrowid))), 201


@app.route("/users", methods=["GET"])
def list_users():
    rows = get_db().execute(
        "SELECT id, username, email, created_at FROM users ORDER BY id"
    ).fetchall()
    return jsonify([dict(r) for r in rows])


@app.route("/users/<int:user_id>", methods=["GET"])
def get_user(user_id):
    user = fetch_user(user_id)
    if user is None:
        return error("User not found.", 404)
    return jsonify(dict(user))


@app.route("/users/<int:user_id>", methods=["PUT", "PATCH"])
def update_user(user_id):
    if fetch_user(user_id) is None:
        return error("User not found.", 404)
    data = get_json_body()
    if data is None:
        return error("Request body must be a JSON object.", 400)
    clean, problem = validate(data, require_all=False)
    if problem:
        return error(problem, 400)

    db = get_db()
    try:
        db.execute(
            "UPDATE users SET username = COALESCE(?, username), email = COALESCE(?, email) WHERE id = ?",
            (clean.get("username"), clean.get("email"), user_id),
        )
        db.commit()
    except sqlite3.IntegrityError:
        return error("username or email already exists.", 409)
    return jsonify(dict(fetch_user(user_id)))


@app.route("/users/<int:user_id>", methods=["DELETE"])
def delete_user(user_id):
    db = get_db()
    cur = db.execute("DELETE FROM users WHERE id = ?", (user_id,))
    db.commit()
    if cur.rowcount == 0:
        return error("User not found.", 404)
    return jsonify({"message": f"User {user_id} deleted."})


@app.errorhandler(HTTPException)
def handle_http_error(e):
    # Make built-in errors (404 unknown URL, 405 wrong method, ...) JSON too.
    return error(e.description, e.code)


init_db()

if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1", port=5006)
