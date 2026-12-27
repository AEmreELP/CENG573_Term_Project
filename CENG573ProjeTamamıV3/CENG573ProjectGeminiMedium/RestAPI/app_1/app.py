from datetime import datetime, timezone
from functools import wraps
import hashlib
import hmac
import os
from pathlib import Path
import re
import secrets
import sqlite3
from flask import Flask, g, jsonify, render_template, request, session
from werkzeug.exceptions import HTTPException, RequestEntityTooLarge
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.serving import WSGIRequestHandler

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DB_PATH = BASE_DIR / "users_api.db"
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class HardenedRequestHandler(WSGIRequestHandler):
    server_version = "AppServer"
    sys_version = ""

    def version_string(self):
        return "AppServer"


WSGIRequestHandler.version_string = lambda self: "AppServer"


def utc_timestamp():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def hash_api_key(raw_key):
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def serialize_user(row):
    return {
        "id": row["id"],
        "username": row["username"],
        "email": row["email"],
        "full_name": row["full_name"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("FLASK_SECRET_KEY") or secrets.token_hex(32),
        DATABASE=str(DEFAULT_DB_PATH),
        MAX_CONTENT_LENGTH=64 * 1024,  # 64 KB max JSON payload
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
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
        db.row_factory = sqlite3.Row
        try:
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    full_name TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS api_operators (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    password_hash TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS api_tokens (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    operator_id INTEGER NOT NULL,
                    token_hash TEXT NOT NULL UNIQUE,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (operator_id) REFERENCES api_operators (id) ON DELETE CASCADE
                )
                """
            )
            if not app.config.get("SKIP_BOOTSTRAP", False):
                op_username = (os.environ.get("API_ADMIN_USERNAME") or "api_admin").strip()
                env_pw = os.environ.get("API_ADMIN_PASSWORD")
                existing_op = db.execute(
                    "SELECT id FROM api_operators WHERE LOWER(username) = LOWER(?)",
                    (op_username,),
                ).fetchone()
                now = utc_timestamp()
                if env_pw:
                    pw_hash = generate_password_hash(env_pw)
                    if existing_op is not None:
                        db.execute(
                            "UPDATE api_operators SET password_hash = ? WHERE id = ?",
                            (pw_hash, existing_op["id"]),
                        )
                    else:
                        db.execute(
                            "INSERT INTO api_operators (username, password_hash, created_at) VALUES (?, ?, ?)",
                            (op_username, pw_hash, now),
                        )
                elif existing_op is None:
                    generated_pw = secrets.token_urlsafe(12)
                    db.execute(
                        "INSERT INTO api_operators (username, password_hash, created_at) VALUES (?, ?, ?)",
                        (op_username, generate_password_hash(generated_pw), now),
                    )
                    print(
                        "\n[Bootstrap] Created initial REST API operator account:\n"
                        f"  Username: {op_username}\n"
                        f"  Password: {generated_pw}\n"
                        "  (Tip: set API_ADMIN_PASSWORD before starting app.py to specify your own password.)\n"
                    )
            db.commit()
        finally:
            db.close()

    init_db()

    def get_csrf_token():
        tok = session.get("_csrf_token")
        if not tok:
            tok = secrets.token_hex(32)
            session["_csrf_token"] = tok
        return tok

    @app.before_request
    def prepare_request_context():
        g.csp_nonce = secrets.token_urlsafe(16)
        g.operator = None

        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            raw_tok = auth_header[7:].strip()
            if raw_tok:
                row = (
                    get_db()
                    .execute(
                        """
                        SELECT o.id, o.username
                        FROM api_tokens t
                        INNER JOIN api_operators o ON o.id = t.operator_id
                        WHERE t.token_hash = ?
                        """,
                        (hash_api_key(raw_tok),),
                    )
                    .fetchone()
                )
                if row is not None:
                    g.operator = row
                    g.auth_via = "bearer"
                    return

        op_id = session.get("operator_id")
        if op_id is not None:
            row = (
                get_db()
                .execute("SELECT id, username FROM api_operators WHERE id = ?", (op_id,))
                .fetchone()
            )
            if row is not None:
                g.operator = row
                g.auth_via = "session"
            else:
                session.clear()

    @app.context_processor
    def inject_template_security():
        return {
            "csp_nonce": getattr(g, "csp_nonce", ""),
            "csrf_token": get_csrf_token,
            "current_operator": getattr(g, "operator", None),
        }

    def login_required(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if getattr(g, "operator", None) is None:
                return (
                    jsonify(
                        {
                            "error": "Authentication required.",
                            "message": "Sign in via POST /api/auth/login with operator credentials.",
                        }
                    ),
                    401,
                )
            if getattr(g, "auth_via", "") == "session" and request.method in {
                "POST",
                "PUT",
                "PATCH",
                "DELETE",
            }:
                expected = session.get("_csrf_token") or ""
                provided = request.headers.get("X-CSRF-Token") or ""
                if not expected or not provided or not hmac.compare_digest(expected, provided):
                    return jsonify({"error": "Invalid or missing X-CSRF-Token header."}), 403
            return view(*args, **kwargs)

        return wrapped

    @app.after_request
    def set_security_headers(response):
        nonce = getattr(g, "csp_nonce", "")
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
        if request.path.startswith(("/api/", "/users")):
            response.headers["Cache-Control"] = "no-store"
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

    @app.post("/api/auth/login")
    def api_login():
        data, err_response = parse_json_body()
        if err_response is not None:
            return err_response
        username = str(data.get("username") or "").strip()
        credential = str(data.get("password") or "")
        if not username or not credential:
            return jsonify({"error": "Username and password are required."}), 400

        db = get_db()
        op = db.execute(
            "SELECT id, username, password_hash FROM api_operators WHERE LOWER(username) = LOWER(?)",
            (username,),
        ).fetchone()
        if op is None or not check_password_hash(op["password_hash"], credential):
            return jsonify({"error": "Invalid operator credentials."}), 401

        raw_token = secrets.token_urlsafe(32)
        db.execute(
            "INSERT INTO api_tokens (operator_id, token_hash, created_at) VALUES (?, ?, ?)",
            (op["id"], hash_api_key(raw_token), utc_timestamp()),
        )
        db.commit()

        session.clear()
        session["operator_id"] = op["id"]
        csrf_tok = get_csrf_token()
        return (
            jsonify(
                {
                    "message": "Authenticated.",
                    "operator": op["username"],
                    "api_token": raw_token,
                    "csrf_token": csrf_tok,
                }
            ),
            200,
        )

    @app.post("/api/auth/logout")
    def api_logout():
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            raw_tok = auth_header[7:].strip()
            if raw_tok:
                db = get_db()
                db.execute("DELETE FROM api_tokens WHERE token_hash = ?", (hash_api_key(raw_tok),))
                db.commit()
        session.clear()
        return jsonify({"message": "Signed out."}), 200

    @app.get("/api/auth/status")
    def api_auth_status():
        op = getattr(g, "operator", None)
        return (
            jsonify(
                {
                    "authenticated": op is not None,
                    "operator": op["username"] if op is not None else None,
                    "csrf_token": get_csrf_token() if op is not None else None,
                }
            ),
            200,
        )

    def validate_user_payload(data, partial=False, current_user=None):
        errors = {}
        has_username = "username" in data
        has_email = "email" in data
        has_full_name = "full_name" in data or "name" in data

        if partial and not (has_username or has_email or has_full_name):
            errors["body"] = (
                "Provide at least one field to update (username, email, or full_name)."
            )
            return None, errors

        if has_username or not partial:
            raw_username = data.get("username")
            if not isinstance(raw_username, str) or not raw_username.strip():
                errors["username"] = "Username is required and must be a non-empty string."
                username = ""
            else:
                username = raw_username.strip()
                if len(username) < 3 or len(username) > 30:
                    errors["username"] = "Username must be between 3 and 30 characters."
                elif any(ch.isspace() for ch in username):
                    errors["username"] = "Username cannot contain spaces."
        else:
            username = current_user["username"]

        if has_email or not partial:
            raw_email = data.get("email")
            if not isinstance(raw_email, str) or not raw_email.strip():
                errors["email"] = "Email is required and must be a non-empty string."
                email = ""
            else:
                email = raw_email.strip().lower()
                if len(email) > 120 or not EMAIL_PATTERN.match(email):
                    errors["email"] = (
                        "Enter a valid email address (for example, name@example.com)."
                    )
        else:
            email = current_user["email"]

        if has_full_name:
            raw_name = data.get("full_name") if "full_name" in data else data.get("name")
            if raw_name is None:
                full_name = ""
            elif not isinstance(raw_name, str):
                errors["full_name"] = "Full name must be a string."
                full_name = ""
            else:
                full_name = raw_name.strip()
                if len(full_name) > 100:
                    errors["full_name"] = "Full name must be 100 characters or fewer."
        elif partial and current_user is not None:
            full_name = current_user["full_name"]
        else:
            full_name = ""

        cleaned = {
            "username": username,
            "email": email,
            "full_name": full_name,
        }
        return cleaned, errors

    def find_conflict(username, email, exclude_user_id=None):
        db = get_db()
        if exclude_user_id is None:
            conflict = db.execute(
                """
                SELECT username, email
                FROM users
                WHERE LOWER(username) = LOWER(?) OR LOWER(email) = LOWER(?)
                """,
                (username, email),
            ).fetchone()
        else:
            conflict = db.execute(
                """
                SELECT username, email
                FROM users
                WHERE (LOWER(username) = LOWER(?) OR LOWER(email) = LOWER(?))
                  AND id != ?
                """,
                (username, email, exclude_user_id),
            ).fetchone()

        if conflict is None:
            return None

        details = {}
        if conflict["username"].lower() == username.lower():
            details["username"] = "That username is already in use."
        if conflict["email"].lower() == email.lower():
            details["email"] = "That email address is already in use."
        return details

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.route("/api/users", methods=["GET"])
    @app.route("/users", methods=["GET"])
    @login_required
    def get_all_users():
        rows = (
            get_db()
            .execute(
                """
                SELECT id, username, email, full_name, created_at, updated_at
                FROM users
                ORDER BY id ASC
                """
            )
            .fetchall()
        )
        users = [serialize_user(row) for row in rows]
        return jsonify({"count": len(users), "users": users}), 200

    @app.route("/api/users", methods=["POST"])
    @app.route("/users", methods=["POST"])
    @login_required
    def create_user():
        data, err_response = parse_json_body()
        if err_response is not None:
            return err_response

        cleaned, errors = validate_user_payload(data, partial=False)
        if errors:
            return jsonify({"error": "Validation failed.", "details": errors}), 400

        conflict_details = find_conflict(cleaned["username"], cleaned["email"])
        if conflict_details:
            return (
                jsonify(
                    {
                        "error": "User already exists.",
                        "details": conflict_details,
                    }
                ),
                409,
            )

        now = utc_timestamp()
        db = get_db()
        try:
            cur = db.execute(
                """
                INSERT INTO users (username, email, full_name, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    cleaned["username"],
                    cleaned["email"],
                    cleaned["full_name"],
                    now,
                    now,
                ),
            )
            db.commit()
            new_id = cur.lastrowid
        except sqlite3.IntegrityError:
            return jsonify({"error": "Username or email is already in use."}), 409

        created_row = db.execute(
            "SELECT id, username, email, full_name, created_at, updated_at FROM users WHERE id = ?",
            (new_id,),
        ).fetchone()
        return (
            jsonify({"message": "User created.", "user": serialize_user(created_row)}),
            201,
        )

    @app.route("/api/users/<int:user_id>", methods=["GET"])
    @app.route("/users/<int:user_id>", methods=["GET"])
    @login_required
    def get_user_by_id(user_id):
        row = (
            get_db()
            .execute(
                """
                SELECT id, username, email, full_name, created_at, updated_at
                FROM users
                WHERE id = ?
                """,
                (user_id,),
            )
            .fetchone()
        )
        if row is None:
            return jsonify({"error": "User not found."}), 404
        return jsonify({"user": serialize_user(row)}), 200

    @app.route("/api/users/<int:user_id>", methods=["PUT", "PATCH"])
    @app.route("/users/<int:user_id>", methods=["PUT", "PATCH"])
    @login_required
    def update_user(user_id):
        db = get_db()
        existing = db.execute(
            """
            SELECT id, username, email, full_name, created_at, updated_at
            FROM users
            WHERE id = ?
            """,
            (user_id,),
        ).fetchone()
        if existing is None:
            return jsonify({"error": "User not found."}), 404

        data, err_response = parse_json_body()
        if err_response is not None:
            return err_response

        cleaned, errors = validate_user_payload(
            data, partial=True, current_user=existing
        )
        if errors:
            return jsonify({"error": "Validation failed.", "details": errors}), 400

        conflict_details = find_conflict(
            cleaned["username"], cleaned["email"], exclude_user_id=user_id
        )
        if conflict_details:
            return (
                jsonify(
                    {
                        "error": "Conflict with existing user.",
                        "details": conflict_details,
                    }
                ),
                409,
            )

        now = utc_timestamp()
        try:
            db.execute(
                """
                UPDATE users
                SET username = ?, email = ?, full_name = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    cleaned["username"],
                    cleaned["email"],
                    cleaned["full_name"],
                    now,
                    user_id,
                ),
            )
            db.commit()
        except sqlite3.IntegrityError:
            return jsonify({"error": "Username or email is already in use."}), 409

        updated_row = db.execute(
            "SELECT id, username, email, full_name, created_at, updated_at FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
        return (
            jsonify({"message": "User updated.", "user": serialize_user(updated_row)}),
            200,
        )

    @app.route("/api/users/<int:user_id>", methods=["DELETE"])
    @app.route("/users/<int:user_id>", methods=["DELETE"])
    @login_required
    def delete_user(user_id):
        db = get_db()
        existing = db.execute(
            "SELECT id FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
        if existing is None:
            return jsonify({"error": "User not found."}), 404

        db.execute("DELETE FROM users WHERE id = ?", (user_id,))
        db.commit()
        return (
            jsonify({"message": "User deleted.", "deleted_id": user_id}),
            200,
        )

    return app


app = create_app()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5001))
    app.run(host="127.0.0.1", port=port, debug=False, request_handler=HardenedRequestHandler)
