import os
import secrets
import sqlite3

from flask import Flask, g, jsonify, request
from werkzeug.exceptions import HTTPException

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE = os.path.join(BASE_DIR, "tasks.db")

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

STATUSES = ("pending", "in_progress", "done")
COLUMNS = "id, title, description, status, created_at"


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
        """CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'pending'
                CHECK (status IN ('pending', 'in_progress', 'done')),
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
    When require_all is True, title is mandatory (description defaults to '',
    status to 'pending'). created_at is set by the server and cannot be changed."""
    clean = {}
    if require_all and "title" not in data:
        return None, "Missing field(s): title"

    if "title" in data:
        title = data["title"]
        if not isinstance(title, str) or not 1 <= len(title.strip()) <= 100:
            return None, "title must be a string of 1-100 characters."
        clean["title"] = title.strip()

    if "description" in data:
        description = data["description"]
        if not isinstance(description, str) or len(description) > 500:
            return None, "description must be a string of at most 500 characters."
        clean["description"] = description.strip()

    if "status" in data:
        status = data["status"]
        if status not in STATUSES:
            return None, "status must be one of: " + ", ".join(STATUSES) + "."
        clean["status"] = status

    if not clean:
        return None, "Provide at least one of: title, description, status."
    return clean, None


def fetch_task(task_id):
    return get_db().execute(
        "SELECT id, title, description, status, created_at FROM tasks WHERE id = ?", (task_id,)
    ).fetchone()


# ---------- Endpoints ----------

@app.route("/tasks", methods=["POST"])
def create_task():
    data = get_json_body()
    if data is None:
        return error("Request body must be a JSON object.", 400)
    clean, problem = validate(data, require_all=True)
    if problem:
        return error(problem, 400)

    db = get_db()
    cur = db.execute(
        "INSERT INTO tasks (title, description, status) VALUES (?, ?, ?)",
        (clean["title"], clean.get("description", ""), clean.get("status", "pending")),
    )
    db.commit()
    return jsonify(dict(fetch_task(cur.lastrowid))), 201


@app.route("/tasks", methods=["GET"])
def list_tasks():
    rows = get_db().execute("SELECT id, title, description, status, created_at FROM tasks ORDER BY id").fetchall()
    return jsonify([dict(r) for r in rows])


@app.route("/tasks/<int:task_id>", methods=["GET"])
def get_task(task_id):
    task = fetch_task(task_id)
    if task is None:
        return error("Task not found.", 404)
    return jsonify(dict(task))


@app.route("/tasks/<int:task_id>", methods=["PUT", "PATCH"])
def update_task(task_id):
    if fetch_task(task_id) is None:
        return error("Task not found.", 404)
    data = get_json_body()
    if data is None:
        return error("Request body must be a JSON object.", 400)
    clean, problem = validate(data, require_all=False)
    if problem:
        return error(problem, 400)

    db = get_db()
    db.execute(
        "UPDATE tasks SET title = COALESCE(?, title), description = COALESCE(?, description), "
        "status = COALESCE(?, status) WHERE id = ?",
        (clean.get("title"), clean.get("description"), clean.get("status"), task_id),
    )
    db.commit()
    return jsonify(dict(fetch_task(task_id)))


@app.route("/tasks/<int:task_id>", methods=["DELETE"])
def delete_task(task_id):
    db = get_db()
    cur = db.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
    db.commit()
    if cur.rowcount == 0:
        return error("Task not found.", 404)
    return jsonify({"message": f"Task {task_id} deleted."})


@app.errorhandler(HTTPException)
def handle_http_error(e):
    # Make built-in errors (404 unknown URL, 405 wrong method, ...) JSON too.
    return error(e.description, e.code)


init_db()

if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1", port=5008)
