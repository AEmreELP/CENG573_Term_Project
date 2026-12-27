import hmac
import os
import secrets
import sqlite3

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
DEFAULT_DB_PATH = os.path.join(BASE_DIR, "files.db")
DEFAULT_UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")

MAX_UPLOAD_MB = 16
MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024
BLOCKED_EXTENSIONS = {".exe", ".bat", ".cmd", ".com", ".scr", ".msi", ".dll"}

app = Flask(
    __name__,
    template_folder=os.path.join(BASE_DIR, "templates"),
    static_folder=os.path.join(BASE_DIR, "static"),
)
app.config["SECRET_KEY"] = os.environ.get(
    "SECRET_KEY", "local-academic-prototype-file-app1-secret-key"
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
    """Return a SQLite connection for the current request."""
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


def init_storage():
    """Ensure the local uploads directory and SQLite table exist."""
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    conn = sqlite3.connect(app.config["DATABASE"])
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS uploaded_files (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                original_name TEXT NOT NULL,
                stored_name TEXT NOT NULL UNIQUE,
                file_size INTEGER NOT NULL CHECK (file_size >= 0),
                content_type TEXT,
                uploaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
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
    """Validate the CSRF token submitted with POST requests."""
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


def clean_display_filename(raw_filename):
    """Extract and validate a clean display filename without path segments."""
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
    """Build a unique, filesystem-safe filename for the local uploads folder."""
    safe_base = secure_filename(display_name)
    if not safe_base:
        _, ext = os.path.splitext(display_name)
        safe_ext = secure_filename(ext)
        safe_base = f"file.{safe_ext}" if safe_ext else "uploaded_file"
    return f"{secrets.token_hex(8)}_{safe_base}"


def fetch_uploaded_files():
    """Return all uploaded file records ordered from newest to oldest."""
    return (
        get_db()
        .execute(
            """
            SELECT id, original_name, stored_name, file_size, content_type, uploaded_at
            FROM uploaded_files
            ORDER BY id DESC
            """
        )
        .fetchall()
    )


@app.errorhandler(RequestEntityTooLarge)
def handle_file_too_large(error):
    error_msg = f"File is too large. Maximum allowed size is {MAX_UPLOAD_MB} MB."
    return (
        render_template(
            "index.html",
            files=fetch_uploaded_files(),
            upload_error=error_msg,
        ),
        413,
    )


@app.errorhandler(404)
def handle_not_found(error):
    message = getattr(error, "description", "The requested file could not be found.")
    return render_template("404.html", message=message), 404


@app.route("/", methods=["GET"])
def index():
    return render_template(
        "index.html",
        files=fetch_uploaded_files(),
        upload_error=None,
    )


@app.route("/upload", methods=["POST"])
def upload_file():
    verify_csrf()
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    uploaded = request.files.get("file")
    if uploaded is None or not uploaded.filename or not uploaded.filename.strip():
        return (
            render_template(
                "index.html",
                files=fetch_uploaded_files(),
                upload_error="Please select a file before clicking Upload.",
            ),
            400,
        )

    display_name, name_error = clean_display_filename(uploaded.filename)
    if name_error:
        return (
            render_template(
                "index.html",
                files=fetch_uploaded_files(),
                upload_error=name_error,
            ),
            400,
        )

    stored_name = build_stored_filename(display_name)
    dest_path = os.path.join(app.config["UPLOAD_FOLDER"], stored_name)
    uploaded.save(dest_path)

    file_size = os.path.getsize(dest_path)
    if file_size == 0:
        os.remove(dest_path)
        return (
            render_template(
                "index.html",
                files=fetch_uploaded_files(),
                upload_error="Uploaded file cannot be empty (0 bytes).",
            ),
            400,
        )

    db = get_db()
    try:
        db.execute(
            """
            INSERT INTO uploaded_files (original_name, stored_name, file_size, content_type)
            VALUES (?, ?, ?, ?)
            """,
            (display_name, stored_name, file_size, uploaded.mimetype),
        )
        db.commit()
    except Exception:
        if os.path.exists(dest_path):
            os.remove(dest_path)
        raise

    flash(f'Uploaded "{display_name}" ({format_file_size(file_size)}).', "success")
    return redirect(url_for("index"))


@app.route("/download/<int:file_id>", methods=["GET"])
def download_file(file_id):
    record = (
        get_db()
        .execute(
            "SELECT id, original_name, stored_name FROM uploaded_files WHERE id = ?",
            (file_id,),
        )
        .fetchone()
    )
    if record is None:
        abort(404, description="No uploaded file exists with that ID.")

    full_path = os.path.join(app.config["UPLOAD_FOLDER"], record["stored_name"])
    if not os.path.isfile(full_path):
        abort(404, description="The stored file is missing from the local uploads directory.")

    response = send_from_directory(
        app.config["UPLOAD_FOLDER"],
        record["stored_name"],
        as_attachment=True,
        download_name=record["original_name"],
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


init_storage()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5004))
    app.run(host="127.0.0.1", port=port, debug=False, request_handler=QuietWSGIRequestHandler)
