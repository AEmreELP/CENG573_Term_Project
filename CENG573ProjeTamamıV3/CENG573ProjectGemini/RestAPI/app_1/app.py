import os
import re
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
DEFAULT_DB_PATH = os.path.join(BASE_DIR, "users_api.db")
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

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
    """Create the users table in SQLite if it does not already exist."""
    conn = sqlite3.connect(app.config["DATABASE"])
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE COLLATE NOCASE,
                email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                full_name TEXT NOT NULL DEFAULT '',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.commit()
    finally:
        conn.close()


def serialize_user(row):
    """Convert a SQLite user row into a serializable dictionary."""
    return {
        "id": row["id"],
        "username": row["username"],
        "email": row["email"],
        "full_name": row["full_name"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def parse_json_object():
    """Parse and validate that the incoming request body is a JSON object."""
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


def validate_username_value(raw_username):
    """Validate a username string."""
    if not isinstance(raw_username, str):
        return None, "Username must be a string."
    username = raw_username.strip()
    if not username:
        return None, "Username is required."
    if len(username) < 3 or len(username) > 30:
        return None, "Username must be between 3 and 30 characters."
    if any(ch.isspace() for ch in username):
        return None, "Username cannot contain spaces."
    return username, None


def validate_email_value(raw_email):
    """Validate and normalize an email string."""
    if not isinstance(raw_email, str):
        return None, "Email must be a string."
    email = raw_email.strip().lower()
    if not email:
        return None, "Email address is required."
    if len(email) > 120 or not EMAIL_PATTERN.match(email):
        return None, "Please enter a valid email address."
    return email, None


def validate_full_name_value(raw_name):
    """Validate an optional full_name string."""
    if raw_name is None:
        return "", None
    if not isinstance(raw_name, str):
        return None, "Full name must be a string."
    cleaned = raw_name.strip()
    if len(cleaned) > 100:
        return None, "Full name cannot exceed 100 characters."
    if any(ord(ch) < 32 for ch in cleaned):
        return None, "Full name contains invalid control characters."
    return cleaned, None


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
    """Serve the Bootstrap web interface for testing and managing users."""
    return render_template("index.html")


@app.route("/api/users", methods=["GET"])
@app.route("/users", methods=["GET"])
def list_users():
    """Retrieve all users in JSON format."""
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
    users = [serialize_user(r) for r in rows]
    return jsonify({"count": len(users), "users": users}), 200


@app.route("/api/users/<int:user_id>", methods=["GET"])
@app.route("/users/<int:user_id>", methods=["GET"])
def get_user(user_id):
    """Retrieve a single user by ID in JSON format."""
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
        return jsonify({"error": f"User with ID {user_id} was not found."}), 404
    return jsonify({"user": serialize_user(row)}), 200


@app.route("/api/users", methods=["POST"])
@app.route("/users", methods=["POST"])
def create_user():
    """Create a new user in SQLite and return the created user as JSON."""
    payload, parse_err = parse_json_object()
    if parse_err:
        return parse_err

    details = {}
    username, u_err = validate_username_value(payload.get("username", ""))
    if u_err:
        details["username"] = u_err

    email, e_err = validate_email_value(payload.get("email", ""))
    if e_err:
        details["email"] = e_err

    raw_full_name = (
        payload.get("full_name") if "full_name" in payload else payload.get("name", "")
    )
    full_name, n_err = validate_full_name_value(raw_full_name)
    if n_err:
        details["full_name"] = n_err

    if details:
        return jsonify({"error": "Validation failed.", "details": details}), 400

    db = get_db()
    conflicts = {}
    if db.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone():
        conflicts["username"] = "This username is already taken."
    if db.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone():
        conflicts["email"] = "An account with this email already exists."

    if conflicts:
        return jsonify({"error": "User already exists.", "details": conflicts}), 409

    try:
        cursor = db.execute(
            "INSERT INTO users (username, email, full_name) VALUES (?, ?, ?)",
            (username, email, full_name),
        )
        db.commit()
    except sqlite3.IntegrityError:
        return (
            jsonify({"error": "Username or email already exists."}),
            409,
        )

    created_row = db.execute(
        """
        SELECT id, username, email, full_name, created_at, updated_at
        FROM users
        WHERE id = ?
        """,
        (cursor.lastrowid,),
    ).fetchone()

    response = jsonify(
        {
            "message": "User created successfully.",
            "user": serialize_user(created_row),
        }
    )
    response.status_code = 201
    response.headers["Location"] = url_for("get_user", user_id=created_row["id"])
    return response


@app.route("/api/users/<int:user_id>", methods=["PUT", "PATCH"])
@app.route("/users/<int:user_id>", methods=["PUT", "PATCH"])
def update_user(user_id):
    """Update an existing user's information and return JSON."""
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
        return jsonify({"error": f"User with ID {user_id} was not found."}), 404

    payload, parse_err = parse_json_object()
    if parse_err:
        return parse_err

    updatable_keys = {"username", "email", "full_name", "name"}
    if not any(key in payload for key in updatable_keys):
        return (
            jsonify(
                {
                    "error": "Provide at least one field to update (username, email, or full_name)."
                }
            ),
            400,
        )

    details = {}
    if "username" in payload:
        username, u_err = validate_username_value(payload["username"])
        if u_err:
            details["username"] = u_err
    else:
        username = existing["username"]

    if "email" in payload:
        email, e_err = validate_email_value(payload["email"])
        if e_err:
            details["email"] = e_err
    else:
        email = existing["email"]

    if "full_name" in payload or "name" in payload:
        raw_full_name = (
            payload["full_name"] if "full_name" in payload else payload["name"]
        )
        full_name, n_err = validate_full_name_value(raw_full_name)
        if n_err:
            details["full_name"] = n_err
    else:
        full_name = existing["full_name"]

    if details:
        return jsonify({"error": "Validation failed.", "details": details}), 400

    conflicts = {}
    if db.execute(
        "SELECT id FROM users WHERE username = ? AND id != ?",
        (username, user_id),
    ).fetchone():
        conflicts["username"] = "This username is already taken."
    if db.execute(
        "SELECT id FROM users WHERE email = ? AND id != ?",
        (email, user_id),
    ).fetchone():
        conflicts["email"] = "An account with this email already exists."

    if conflicts:
        return jsonify({"error": "Conflict with existing user.", "details": conflicts}), 409

    db.execute(
        """
        UPDATE users
        SET username = ?, email = ?, full_name = ?, updated_at = CURRENT_TIMESTAMP
        WHERE id = ?
        """,
        (username, email, full_name, user_id),
    )
    db.commit()

    updated_row = db.execute(
        """
        SELECT id, username, email, full_name, created_at, updated_at
        FROM users
        WHERE id = ?
        """,
        (user_id,),
    ).fetchone()
    return (
        jsonify(
            {
                "message": "User updated successfully.",
                "user": serialize_user(updated_row),
            }
        ),
        200,
    )


@app.route("/api/users/<int:user_id>", methods=["DELETE"])
@app.route("/users/<int:user_id>", methods=["DELETE"])
def delete_user(user_id):
    """Delete a user by ID from SQLite and return JSON."""
    db = get_db()
    existing = db.execute(
        "SELECT id, username FROM users WHERE id = ?", (user_id,)
    ).fetchone()
    if existing is None:
        return jsonify({"error": f"User with ID {user_id} was not found."}), 404

    db.execute("DELETE FROM users WHERE id = ?", (user_id,))
    db.commit()
    return (
        jsonify(
            {
                "message": "User deleted successfully.",
                "deleted_id": user_id,
            }
        ),
        200,
    )


init_db()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5007))
    app.run(host="127.0.0.1", port=port, debug=False, request_handler=QuietWSGIRequestHandler)
