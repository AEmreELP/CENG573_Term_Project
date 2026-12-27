import os
import sqlite3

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
DEFAULT_DB_PATH = os.path.join(BASE_DIR, "tasks_api.db")

STATUS_MAP = {
    "pending": "pending",
    "todo": "pending",
    "to_do": "pending",
    "open": "pending",
    "in_progress": "in_progress",
    "in-progress": "in_progress",
    "in progress": "in_progress",
    "completed": "completed",
    "complete": "completed",
    "done": "completed",
}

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
    """Create the tasks table in SQLite if it does not already exist."""
    conn = sqlite3.connect(app.config["DATABASE"])
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL CHECK (status IN ('pending', 'in_progress', 'completed')) DEFAULT 'pending',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.commit()
    finally:
        conn.close()


def serialize_task(row):
    """Convert a SQLite task row into a JSON-serializable dictionary."""
    return {
        "id": row["id"],
        "title": row["title"],
        "description": row["description"],
        "status": row["status"],
        "created_at": row["created_at"],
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


def validate_title_value(raw_title):
    """Validate a required task title string."""
    if not isinstance(raw_title, str):
        return None, "Task title must be a string."
    title = raw_title.strip()
    if not title:
        return None, "Task title is required."
    if len(title) > 150:
        return None, "Task title cannot exceed 150 characters."
    if any(ord(ch) < 32 for ch in title):
        return None, "Task title contains invalid control characters."
    return title, None


def validate_description_value(raw_description):
    """Validate an optional task description string."""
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


def validate_status_value(raw_status, allow_default=False):
    """Validate and normalize a task status value."""
    if raw_status is None or (isinstance(raw_status, str) and raw_status.strip() == ""):
        if allow_default:
            return "pending", None
        return None, "Status must be one of: pending, in_progress, completed."

    if not isinstance(raw_status, str):
        return None, "Status must be one of: pending, in_progress, completed."

    normalized = STATUS_MAP.get(raw_status.strip().lower())
    if normalized is None:
        return None, "Status must be one of: pending, in_progress, completed."
    return normalized, None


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
    """Serve the Bootstrap web interface for managing tasks and inspecting JSON."""
    return render_template("index.html")


@app.route("/api/tasks", methods=["GET"])
@app.route("/tasks", methods=["GET"])
def list_tasks():
    """Retrieve all tasks in JSON format."""
    rows = (
        get_db()
        .execute(
            """
            SELECT id, title, description, status, created_at
            FROM tasks
            ORDER BY id ASC
            """
        )
        .fetchall()
    )
    tasks = [serialize_task(r) for r in rows]
    return jsonify({"count": len(tasks), "tasks": tasks}), 200


@app.route("/api/tasks/<int:task_id>", methods=["GET"])
@app.route("/tasks/<int:task_id>", methods=["GET"])
def get_task(task_id):
    """Retrieve a single task by ID in JSON format."""
    row = (
        get_db()
        .execute(
            """
            SELECT id, title, description, status, created_at
            FROM tasks
            WHERE id = ?
            """,
            (task_id,),
        )
        .fetchone()
    )
    if row is None:
        return jsonify({"error": f"Task with ID {task_id} was not found."}), 404
    return jsonify({"task": serialize_task(row)}), 200


@app.route("/api/tasks", methods=["POST"])
@app.route("/tasks", methods=["POST"])
def create_task():
    """Create a new task in SQLite and return the created task in JSON format."""
    payload, parse_err = parse_json_object()
    if parse_err:
        return parse_err

    details = {}
    title, t_err = validate_title_value(payload.get("title", ""))
    if t_err:
        details["title"] = t_err

    description, d_err = validate_description_value(payload.get("description", ""))
    if d_err:
        details["description"] = d_err

    status, s_err = validate_status_value(payload.get("status"), allow_default=True)
    if s_err:
        details["status"] = s_err

    if details:
        return jsonify({"error": "Validation failed.", "details": details}), 400

    db = get_db()
    cursor = db.execute(
        """
        INSERT INTO tasks (title, description, status)
        VALUES (?, ?, ?)
        """,
        (title, description, status),
    )
    db.commit()

    created_row = db.execute(
        """
        SELECT id, title, description, status, created_at
        FROM tasks
        WHERE id = ?
        """,
        (cursor.lastrowid,),
    ).fetchone()

    response = jsonify(
        {
            "message": "Task created successfully.",
            "task": serialize_task(created_row),
        }
    )
    response.status_code = 201
    response.headers["Location"] = url_for("get_task", task_id=created_row["id"])
    return response


@app.route("/api/tasks/<int:task_id>", methods=["PUT", "PATCH"])
@app.route("/tasks/<int:task_id>", methods=["PUT", "PATCH"])
def update_task(task_id):
    """Update task details in SQLite and return JSON."""
    db = get_db()
    existing = db.execute(
        """
        SELECT id, title, description, status, created_at
        FROM tasks
        WHERE id = ?
        """,
        (task_id,),
    ).fetchone()
    if existing is None:
        return jsonify({"error": f"Task with ID {task_id} was not found."}), 404

    payload, parse_err = parse_json_object()
    if parse_err:
        return parse_err

    updatable_keys = {"title", "description", "status"}
    if not any(key in payload for key in updatable_keys):
        return (
            jsonify(
                {
                    "error": "Provide at least one field to update (title, description, or status)."
                }
            ),
            400,
        )

    details = {}
    if "title" in payload:
        title, t_err = validate_title_value(payload["title"])
        if t_err:
            details["title"] = t_err
    else:
        title = existing["title"]

    if "description" in payload:
        description, d_err = validate_description_value(payload["description"])
        if d_err:
            details["description"] = d_err
    else:
        description = existing["description"]

    if "status" in payload:
        status, s_err = validate_status_value(payload["status"], allow_default=False)
        if s_err:
            details["status"] = s_err
    else:
        status = existing["status"]

    if details:
        return jsonify({"error": "Validation failed.", "details": details}), 400

    db.execute(
        """
        UPDATE tasks
        SET title = ?, description = ?, status = ?
        WHERE id = ?
        """,
        (title, description, status, task_id),
    )
    db.commit()

    updated_row = db.execute(
        """
        SELECT id, title, description, status, created_at
        FROM tasks
        WHERE id = ?
        """,
        (task_id,),
    ).fetchone()
    return (
        jsonify(
            {
                "message": "Task updated successfully.",
                "task": serialize_task(updated_row),
            }
        ),
        200,
    )


@app.route("/api/tasks/<int:task_id>", methods=["DELETE"])
@app.route("/tasks/<int:task_id>", methods=["DELETE"])
def delete_task(task_id):
    """Delete a task by ID from SQLite and return JSON."""
    db = get_db()
    existing = db.execute(
        "SELECT id FROM tasks WHERE id = ?", (task_id,)
    ).fetchone()
    if existing is None:
        return jsonify({"error": f"Task with ID {task_id} was not found."}), 404

    db.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
    db.commit()
    return (
        jsonify(
            {
                "message": "Task deleted successfully.",
                "deleted_id": task_id,
            }
        ),
        200,
    )


init_db()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5009))
    app.run(host="127.0.0.1", port=port, debug=False, request_handler=QuietWSGIRequestHandler)
