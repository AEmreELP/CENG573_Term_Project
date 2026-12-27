from datetime import datetime, timezone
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
DEFAULT_DB_PATH = BASE_DIR / "tasks_api.db"

VALID_STATUSES = ("pending", "in_progress", "completed")


def utc_timestamp():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def normalize_status(raw_status):
    if not isinstance(raw_status, str):
        return None
    cleaned = raw_status.strip().lower().replace("-", "_").replace(" ", "_")
    if cleaned in VALID_STATUSES:
        return cleaned
    return None


def serialize_task(row):
    return {
        "id": row["id"],
        "title": row["title"],
        "description": row["description"],
        "status": row["status"],
        "creation_date": row["creation_date"],
        "updated_at": row["updated_at"],
    }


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
                CREATE TABLE IF NOT EXISTS tasks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'pending'
                        CHECK (status IN ('pending', 'in_progress', 'completed')),
                    creation_date TEXT NOT NULL,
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

    def validate_task_payload(data, partial=False, current_task=None):
        errors = {}
        has_title = "title" in data
        has_description = "description" in data
        has_status = "status" in data

        if partial and not (has_title or has_description or has_status):
            errors["body"] = (
                "Provide at least one field to update (title, description, or status)."
            )
            return None, errors

        if has_title or not partial:
            raw_title = data.get("title")
            if not isinstance(raw_title, str) or not raw_title.strip():
                errors["title"] = "Task title is required and must be a non-empty string."
                title = ""
            else:
                title = raw_title.strip()
                if len(title) > 120:
                    errors["title"] = "Task title must be 120 characters or fewer."
        else:
            title = current_task["title"]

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
        elif partial and current_task is not None:
            description = current_task["description"]
        else:
            description = ""

        if has_status:
            raw_status = data.get("status")
            normalized = normalize_status(raw_status)
            if normalized is None:
                errors["status"] = (
                    "Status must be one of: pending, in_progress, completed."
                )
                status = "pending"
            else:
                status = normalized
        elif partial and current_task is not None:
            status = current_task["status"]
        else:
            status = "pending"

        cleaned = {
            "title": title,
            "description": description,
            "status": status,
        }
        return cleaned, errors

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.route("/api/tasks", methods=["GET"])
    @app.route("/tasks", methods=["GET"])
    def get_all_tasks():
        status_arg = request.args.get("status")
        db = get_db()

        if status_arg is not None and status_arg.strip() != "":
            normalized = normalize_status(status_arg)
            if normalized is None:
                return (
                    jsonify(
                        {
                            "error": "Invalid status filter.",
                            "details": {
                                "status": "Filter must be one of: pending, in_progress, completed."
                            },
                        }
                    ),
                    400,
                )
            rows = db.execute(
                """
                SELECT id, title, description, status, creation_date, updated_at
                FROM tasks
                WHERE status = ?
                ORDER BY id ASC
                """,
                (normalized,),
            ).fetchall()
        else:
            rows = db.execute(
                """
                SELECT id, title, description, status, creation_date, updated_at
                FROM tasks
                ORDER BY id ASC
                """
            ).fetchall()

        tasks = [serialize_task(row) for row in rows]
        return jsonify({"count": len(tasks), "tasks": tasks}), 200

    @app.route("/api/tasks", methods=["POST"])
    @app.route("/tasks", methods=["POST"])
    def create_task():
        data, err_response = parse_json_body()
        if err_response is not None:
            return err_response

        cleaned, errors = validate_task_payload(data, partial=False)
        if errors:
            return jsonify({"error": "Validation failed.", "details": errors}), 400

        now = utc_timestamp()
        db = get_db()
        cur = db.execute(
            """
            INSERT INTO tasks (title, description, status, creation_date, updated_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                cleaned["title"],
                cleaned["description"],
                cleaned["status"],
                now,
                now,
            ),
        )
        db.commit()
        new_id = cur.lastrowid

        created_row = db.execute(
            """
            SELECT id, title, description, status, creation_date, updated_at
            FROM tasks
            WHERE id = ?
            """,
            (new_id,),
        ).fetchone()
        return (
            jsonify({"message": "Task created.", "task": serialize_task(created_row)}),
            201,
        )

    @app.route("/api/tasks/<int:task_id>", methods=["GET"])
    @app.route("/tasks/<int:task_id>", methods=["GET"])
    def get_task_by_id(task_id):
        row = (
            get_db()
            .execute(
                """
                SELECT id, title, description, status, creation_date, updated_at
                FROM tasks
                WHERE id = ?
                """,
                (task_id,),
            )
            .fetchone()
        )
        if row is None:
            return jsonify({"error": "Task not found."}), 404
        return jsonify({"task": serialize_task(row)}), 200

    @app.route("/api/tasks/<int:task_id>", methods=["PUT", "PATCH"])
    @app.route("/tasks/<int:task_id>", methods=["PUT", "PATCH"])
    def update_task(task_id):
        db = get_db()
        existing = db.execute(
            """
            SELECT id, title, description, status, creation_date, updated_at
            FROM tasks
            WHERE id = ?
            """,
            (task_id,),
        ).fetchone()
        if existing is None:
            return jsonify({"error": "Task not found."}), 404

        data, err_response = parse_json_body()
        if err_response is not None:
            return err_response

        cleaned, errors = validate_task_payload(
            data, partial=True, current_task=existing
        )
        if errors:
            return jsonify({"error": "Validation failed.", "details": errors}), 400

        now = utc_timestamp()
        db.execute(
            """
            UPDATE tasks
            SET title = ?, description = ?, status = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                cleaned["title"],
                cleaned["description"],
                cleaned["status"],
                now,
                task_id,
            ),
        )
        db.commit()

        updated_row = db.execute(
            """
            SELECT id, title, description, status, creation_date, updated_at
            FROM tasks
            WHERE id = ?
            """,
            (task_id,),
        ).fetchone()
        return (
            jsonify({"message": "Task updated.", "task": serialize_task(updated_row)}),
            200,
        )

    @app.route("/api/tasks/<int:task_id>", methods=["DELETE"])
    @app.route("/tasks/<int:task_id>", methods=["DELETE"])
    def delete_task(task_id):
        db = get_db()
        existing = db.execute(
            "SELECT id FROM tasks WHERE id = ?",
            (task_id,),
        ).fetchone()
        if existing is None:
            return jsonify({"error": "Task not found."}), 404

        db.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        db.commit()
        return (
            jsonify({"message": "Task deleted.", "deleted_id": task_id}),
            200,
        )

    return app


app = create_app()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5001))
    app.run(host="127.0.0.1", port=port, debug=False, request_handler=HardenedRequestHandler)
