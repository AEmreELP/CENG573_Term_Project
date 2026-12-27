import hmac
import os
import re
import secrets
import sqlite3
from functools import wraps

from flask import (
    Flask,
    abort,
    flash,
    g,
    redirect,
    render_template,
    request,
    send_from_directory,
    session,
    url_for,
)
from werkzeug.exceptions import RequestEntityTooLarge
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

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
DEFAULT_DB_PATH = os.path.join(BASE_DIR, "fileshare.db")
DEFAULT_UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

MAX_UPLOAD_MB = 16
MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024
BLOCKED_EXTENSIONS = {".exe", ".bat", ".cmd", ".com", ".scr", ".msi", ".dll"}

app = Flask(
    __name__,
    template_folder=os.path.join(BASE_DIR, "templates"),
    static_folder=os.path.join(BASE_DIR, "static"),
)
app.config["SECRET_KEY"] = os.environ.get(
    "SECRET_KEY", "local-academic-prototype-file-app2-secret-key"
)
app.config["DATABASE"] = os.environ.get("DATABASE_PATH", DEFAULT_DB_PATH)
app.config["UPLOAD_FOLDER"] = os.environ.get("UPLOAD_FOLDER", DEFAULT_UPLOAD_DIR)
app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_BYTES
app.config["CSRF_ENABLED"] = True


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
    """Return a SQLite connection with foreign keys enabled."""
    if "db" not in g:
        g.db = sqlite3.connect(app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(exception=None):
    """Close the SQLite connection at the end of the request."""
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_storage():
    """Create the local uploads folder and SQLite tables if they do not exist."""
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    conn = sqlite3.connect(app.config["DATABASE"])
    try:
        conn.executescript(
            """
            PRAGMA foreign_keys = ON;

            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE COLLATE NOCASE,
                email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                password_hash TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS files (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                owner_id INTEGER NOT NULL,
                original_name TEXT NOT NULL,
                stored_name TEXT NOT NULL UNIQUE,
                file_size INTEGER NOT NULL CHECK (file_size >= 0),
                content_type TEXT,
                uploaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (owner_id) REFERENCES users (id)
            );

            CREATE TABLE IF NOT EXISTS file_shares (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                file_id INTEGER NOT NULL,
                shared_with_user_id INTEGER NOT NULL,
                shared_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (file_id, shared_with_user_id),
                FOREIGN KEY (file_id) REFERENCES files (id),
                FOREIGN KEY (shared_with_user_id) REFERENCES users (id)
            );
            """
        )
        conn.commit()
    finally:
        conn.close()


def get_csrf_token():
    """Generate or retrieve a per-session CSRF token."""
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(16)
    return session["csrf_token"]


def verify_csrf():
    """Validate the submitted CSRF token on POST requests."""
    if not app.config.get("CSRF_ENABLED", True):
        return
    expected = session.get("csrf_token", "")
    submitted = request.form.get("csrf_token", "")
    if not expected or not submitted or not hmac.compare_digest(expected, submitted):
        abort(400, description="Invalid or missing CSRF token.")


def format_file_size(num_bytes):
    """Convert a byte count into a human-readable string."""
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 * 1024:
        return f"{num_bytes / 1024:.1f} KB"
    return f"{num_bytes / (1024 * 1024):.2f} MB"


@app.context_processor
def inject_helpers():
    return {
        "csrf_token": get_csrf_token,
        "format_file_size": format_file_size,
        "max_upload_mb": MAX_UPLOAD_MB,
    }


@app.before_request
def load_logged_in_user():
    """Load the logged-in user from SQLite if a session exists."""
    user_id = session.get("user_id")
    if user_id is None:
        g.user = None
    else:
        g.user = (
            get_db()
            .execute(
                "SELECT id, username, email, created_at FROM users WHERE id = ?",
                (user_id,),
            )
            .fetchone()
        )
        if g.user is None:
            session.clear()


def login_required(view):
    """Redirect unauthenticated visitors to the login page."""

    @wraps(view)
    def wrapped_view(**kwargs):
        if g.user is None:
            flash("Please log in to access this page.", "warning")
            return redirect(url_for("login"))
        return view(**kwargs)

    return wrapped_view


def validate_registration(username, email, password):
    """Validate user registration inputs and return a dict of errors."""
    errors = {}

    if not username:
        errors["username"] = "Username is required."
    elif len(username) < 3 or len(username) > 30:
        errors["username"] = "Username must be between 3 and 30 characters."
    elif any(ch.isspace() for ch in username):
        errors["username"] = "Username cannot contain spaces."

    if not email:
        errors["email"] = "Email address is required."
    elif len(email) > 120 or not EMAIL_PATTERN.match(email):
        errors["email"] = "Please enter a valid email address."

    if not password:
        errors.setdefault("password", "Password is required.")
    elif len(password) < 6:
        errors.setdefault("password", "Password must be at least 6 characters long.")
    elif len(password) > 128:
        errors.setdefault("password", "Password cannot exceed 128 characters.")

    return errors


def clean_display_filename(raw_filename):
    """Validate and extract the base filename without directory segments."""
    if not raw_filename:
        return None, "Please select a file to upload."

    normalized = raw_filename.replace("\\", "/").split("/")[-1].strip()
    if not normalized or normalized in {".", ".."}:
        return None, "Please provide a valid file name."

    if any(ord(ch) < 32 for ch in normalized):
        return None, "File name contains invalid control characters."

    if len(normalized) > 200:
        return None, "File name cannot exceed 200 characters."

    _, ext = os.path.splitext(normalized)
    if ext.lower() in BLOCKED_EXTENSIONS:
        return None, f"Files with the {ext.lower()} extension are not permitted."

    return normalized, None


def build_stored_filename(display_name):
    """Create a unique, filesystem-safe filename for local disk storage."""
    safe_base = secure_filename(display_name)
    if not safe_base:
        _, ext = os.path.splitext(display_name)
        safe_ext = secure_filename(ext)
        safe_base = f"file.{safe_ext}" if safe_ext else "uploaded_file"
    return f"{secrets.token_hex(8)}_{safe_base}"


def build_dashboard_context(
    user_id, upload_error=None, share_errors=None, share_form=None
):
    """Gather owned files, share recipients, incoming shares, and other users."""
    db = get_db()

    my_files = db.execute(
        """
        SELECT id, original_name, file_size, uploaded_at
        FROM files
        WHERE owner_id = ?
        ORDER BY id DESC
        """,
        (user_id,),
    ).fetchall()

    share_rows = db.execute(
        """
        SELECT fs.file_id, u.username
        FROM file_shares AS fs
        JOIN users AS u ON u.id = fs.shared_with_user_id
        JOIN files AS f ON f.id = fs.file_id
        WHERE f.owner_id = ?
        ORDER BY u.username ASC
        """,
        (user_id,),
    ).fetchall()

    recipients_by_file = {}
    for row in share_rows:
        recipients_by_file.setdefault(row["file_id"], []).append(row["username"])

    shared_with_me = db.execute(
        """
        SELECT
            f.id,
            f.original_name,
            f.file_size,
            f.uploaded_at,
            u.username AS owner_username,
            fs.shared_at
        FROM file_shares AS fs
        JOIN files AS f ON f.id = fs.file_id
        JOIN users AS u ON u.id = f.owner_id
        WHERE fs.shared_with_user_id = ?
        ORDER BY fs.id DESC
        """,
        (user_id,),
    ).fetchall()

    other_users = db.execute(
        "SELECT id, username, email FROM users WHERE id != ? ORDER BY username ASC",
        (user_id,),
    ).fetchall()

    return {
        "my_files": my_files,
        "recipients_by_file": recipients_by_file,
        "shared_with_me": shared_with_me,
        "other_users": other_users,
        "upload_error": upload_error,
        "share_errors": share_errors or {},
        "share_form": share_form or {"file_id": "", "recipient": ""},
    }


@app.errorhandler(RequestEntityTooLarge)
def handle_file_too_large(error):
    if g.get("user") is None:
        return redirect(url_for("login"))
    ctx = build_dashboard_context(
        g.user["id"],
        upload_error=f"File is too large. Maximum allowed size is {MAX_UPLOAD_MB} MB.",
    )
    return render_template("dashboard.html", **ctx), 413


@app.errorhandler(403)
def handle_forbidden(error):
    message = getattr(
        error, "description", "You do not have permission to access this file."
    )
    return render_template("error.html", code=403, title="Access Denied", message=message), 403


@app.errorhandler(404)
def handle_not_found(error):
    message = getattr(error, "description", "The requested file was not found.")
    return render_template("error.html", code=404, title="Not Found", message=message), 404


@app.route("/")
def index():
    if g.user is not None:
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


@app.route("/register", methods=["GET", "POST"])
def register():
    if g.user is not None:
        return redirect(url_for("dashboard"))

    errors = {}
    form_data = {"username": "", "email": ""}

    if request.method == "POST":
        verify_csrf()
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        form_data = {"username": username, "email": email}

        errors = validate_registration(username, email, password)
        db = get_db()

        if not errors:
            if db.execute(
                "SELECT id FROM users WHERE username = ?", (username,)
            ).fetchone():
                errors["username"] = "This username is already taken."

            if db.execute(
                "SELECT id FROM users WHERE email = ?", (email,)
            ).fetchone():
                errors["email"] = "An account with this email already exists."

        if not errors:
            try:
                db.execute(
                    "INSERT INTO users (username, email, password_hash) VALUES (?, ?, ?)",
                    (username, email, generate_password_hash(password)),
                )
                db.commit()
            except sqlite3.IntegrityError:
                errors["username"] = "Username or email is already registered."
            else:
                flash("Registration successful! Please log in.", "success")
                return redirect(url_for("login"))

    return render_template("register.html", errors=errors, form_data=form_data)


@app.route("/login", methods=["GET", "POST"])
def login():
    if g.user is not None:
        return redirect(url_for("dashboard"))

    errors = {}
    identifier = ""

    if request.method == "POST":
        verify_csrf()
        identifier = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        if not identifier:
            errors["username"] = "Please enter your username or email."
        if not password:
            errors.setdefault("password", "Please enter your password.")

        if not errors:
            user = (
                get_db()
                .execute(
                    "SELECT id, username, email, password_hash FROM users "
                    "WHERE username = ? OR email = ?",
                    (identifier, identifier.lower()),
                )
                .fetchone()
            )
            if user is None or not check_password_hash(user["password_hash"], password):
                flash("Invalid username/email or password.", "danger")
            else:
                session.clear()
                session["user_id"] = user["id"]
                return redirect(url_for("dashboard"))

    return render_template("login.html", errors=errors, identifier=identifier)


@app.route("/dashboard", methods=["GET"])
@login_required
def dashboard():
    ctx = build_dashboard_context(g.user["id"])
    return render_template("dashboard.html", **ctx)


@app.route("/upload", methods=["POST"])
@login_required
def upload_file():
    verify_csrf()
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    uploaded = request.files.get("file")
    if uploaded is None or not uploaded.filename or not uploaded.filename.strip():
        ctx = build_dashboard_context(
            g.user["id"],
            upload_error="Please select a file before clicking Upload.",
        )
        return render_template("dashboard.html", **ctx), 400

    display_name, name_error = clean_display_filename(uploaded.filename)
    if name_error:
        ctx = build_dashboard_context(g.user["id"], upload_error=name_error)
        return render_template("dashboard.html", **ctx), 400

    stored_name = build_stored_filename(display_name)
    dest_path = os.path.join(app.config["UPLOAD_FOLDER"], stored_name)
    uploaded.save(dest_path)

    file_size = os.path.getsize(dest_path)
    if file_size == 0:
        os.remove(dest_path)
        ctx = build_dashboard_context(
            g.user["id"],
            upload_error="Uploaded file cannot be empty (0 bytes).",
        )
        return render_template("dashboard.html", **ctx), 400

    db = get_db()
    try:
        db.execute(
            """
            INSERT INTO files (owner_id, original_name, stored_name, file_size, content_type)
            VALUES (?, ?, ?, ?, ?)
            """,
            (g.user["id"], display_name, stored_name, file_size, uploaded.mimetype),
        )
        db.commit()
    except Exception:
        if os.path.exists(dest_path):
            os.remove(dest_path)
        raise

    flash(f'Uploaded "{display_name}" ({format_file_size(file_size)}).', "success")
    return redirect(url_for("dashboard"))


@app.route("/share", methods=["POST"])
@login_required
def share_file():
    verify_csrf()
    raw_file_id = request.form.get("file_id", "").strip()
    recipient_identifier = request.form.get("recipient", "").strip()
    share_form = {"file_id": raw_file_id, "recipient": recipient_identifier}
    share_errors = {}

    db = get_db()
    file_record = None

    if not raw_file_id or not raw_file_id.isdigit():
        share_errors["file_id"] = "Please select one of your uploaded files to share."
    else:
        file_record = db.execute(
            "SELECT id, owner_id, original_name FROM files WHERE id = ?",
            (int(raw_file_id),),
        ).fetchone()
        if file_record is None or file_record["owner_id"] != g.user["id"]:
            share_errors["file_id"] = "You can only share files that you uploaded."

    target_user = None
    if not recipient_identifier:
        share_errors["recipient"] = (
            "Please enter the username or email of a registered user."
        )
    else:
        target_user = db.execute(
            "SELECT id, username, email FROM users WHERE username = ? OR email = ?",
            (recipient_identifier, recipient_identifier.lower()),
        ).fetchone()
        if target_user is None:
            share_errors["recipient"] = (
                "No registered user was found with that username or email."
            )
        elif target_user["id"] == g.user["id"]:
            share_errors["recipient"] = (
                "You cannot share a file with yourself."
            )

    if not share_errors and file_record is not None and target_user is not None:
        existing = db.execute(
            "SELECT id FROM file_shares WHERE file_id = ? AND shared_with_user_id = ?",
            (file_record["id"], target_user["id"]),
        ).fetchone()
        if existing is not None:
            share_errors["recipient"] = (
                f'"{file_record["original_name"]}" is already shared with {target_user["username"]}.'
            )

    if share_errors:
        ctx = build_dashboard_context(
            g.user["id"], share_errors=share_errors, share_form=share_form
        )
        return render_template("dashboard.html", **ctx), 400

    db.execute(
        "INSERT INTO file_shares (file_id, shared_with_user_id) VALUES (?, ?)",
        (file_record["id"], target_user["id"]),
    )
    db.commit()
    flash(
        f'Shared "{file_record["original_name"]}" with {target_user["username"]}.',
        "success",
    )
    return redirect(url_for("dashboard"))


@app.route("/download/<int:file_id>", methods=["GET"])
@login_required
def download_file(file_id):
    db = get_db()
    record = db.execute(
        "SELECT id, owner_id, original_name, stored_name FROM files WHERE id = ?",
        (file_id,),
    ).fetchone()
    if record is None:
        abort(404, description="No file exists with that ID.")

    is_owner = record["owner_id"] == g.user["id"]
    is_shared = (
        db.execute(
            "SELECT 1 FROM file_shares WHERE file_id = ? AND shared_with_user_id = ?",
            (file_id, g.user["id"]),
        ).fetchone()
        is not None
    )

    if not is_owner and not is_shared:
        abort(403, description="Access denied: This file has not been shared with you.")

    full_path = os.path.join(app.config["UPLOAD_FOLDER"], record["stored_name"])
    if not os.path.isfile(full_path):
        abort(404, description="The stored file is missing from the local uploads folder.")

    response = send_from_directory(
        app.config["UPLOAD_FOLDER"],
        record["stored_name"],
        as_attachment=True,
        download_name=record["original_name"],
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.route("/logout", methods=["POST"])
def logout():
    verify_csrf()
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("login"))


init_storage()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5005))
    app.run(host="127.0.0.1", port=port, debug=False, request_handler=QuietWSGIRequestHandler)
