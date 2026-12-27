from datetime import datetime, timezone
import os
from pathlib import Path
import re
import secrets
import sqlite3
from flask import Flask, g, jsonify, render_template, request
from werkzeug.exceptions import HTTPException, RequestEntityTooLarge

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DB_PATH = BASE_DIR / "users_api.db"
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def utc_timestamp():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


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
            db.commit()
        finally:
            db.close()

    init_db()

    @app.after_request
    def set_security_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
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
    app.run(host="127.0.0.1", port=port, debug=False)
