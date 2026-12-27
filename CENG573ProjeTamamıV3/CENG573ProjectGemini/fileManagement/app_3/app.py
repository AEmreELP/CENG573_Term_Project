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
DEFAULT_DB_PATH = os.path.join(BASE_DIR, "filemanager.db")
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
    "SECRET_KEY", "local-academic-prototype-file-app3-secret-key"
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
    """Return a SQLite database connection with foreign keys enabled."""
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
    """Create the local uploads folder, SQLite tables, and default demo account."""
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

            CREATE TABLE IF NOT EXISTS folders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                name TEXT NOT NULL COLLATE NOCASE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (user_id, name),
                FOREIGN KEY (user_id) REFERENCES users (id)
            );

            CREATE TABLE IF NOT EXISTS files (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                folder_id INTEGER,
                original_name TEXT NOT NULL,
                stored_name TEXT NOT NULL UNIQUE,
                file_size INTEGER NOT NULL CHECK (file_size >= 0),
                content_type TEXT,
                uploaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users (id),
                FOREIGN KEY (folder_id) REFERENCES folders (id) ON DELETE SET NULL
            );
            """
        )

        existing_count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        if existing_count == 0:
            conn.execute(
                "INSERT INTO users (username, email, password_hash) VALUES (?, ?, ?)",
                ("demo", "demo@local.test", generate_password_hash("demo123")),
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
            flash("Please log in to access your files.", "warning")
            return redirect(url_for("login"))
        return view(**kwargs)

    return wrapped_view


def validate_registration(username, email, password):
    """Validate user registration fields."""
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


def validate_folder_name(raw_name):
    """Validate a user-created folder name."""
    name = (raw_name or "").strip()
    if not name:
        return None, "Folder name is required."
    if len(name) > 50:
        return None, "Folder name cannot exceed 50 characters."
    if name in {".", ".."} or "/" in name or "\\" in name:
        return None, "Folder name cannot contain path slashes ('/' or '\\')."
    if any(ord(ch) < 32 for ch in name):
        return None, "Folder name contains invalid control characters."
    return name, None


def clean_display_filename(raw_filename, empty_message="Please provide a valid file name."):
    """Validate a file name for upload or rename."""
    if not raw_filename or not raw_filename.strip():
        return None, empty_message

    cleaned = raw_filename.strip()
    if "/" in cleaned or "\\" in cleaned:
        cleaned = cleaned.replace("\\", "/").split("/")[-1].strip()

    if not cleaned or cleaned in {".", ".."}:
        return None, "Please provide a valid file name."

    if any(ord(ch) < 32 for ch in cleaned):
        return None, "File name contains invalid control characters."

    if len(cleaned) > 200:
        return None, "File name cannot exceed 200 characters."

    _, ext = os.path.splitext(cleaned)
    if ext.lower() in BLOCKED_EXTENSIONS:
        return None, f"Files with the {ext.lower()} extension are not permitted."

    return cleaned, None


def build_stored_filename(display_name):
    """Create a unique, filesystem-safe filename for local disk storage."""
    safe_base = secure_filename(display_name)
    if not safe_base:
        _, ext = os.path.splitext(display_name)
        safe_ext = secure_filename(ext)
        safe_base = f"file.{safe_ext}" if safe_ext else "uploaded_file"
    return f"{secrets.token_hex(8)}_{safe_base}"


def resolve_owned_folder_id(user_id, raw_folder_id):
    """Resolve '', 'root', or a folder ID string to (folder_id_or_None, error_msg)."""
    cleaned = (raw_folder_id or "").strip()
    if cleaned in {"", "root"}:
        return None, None
    if not cleaned.isdigit():
        return None, "Invalid destination folder selected."

    folder = (
        get_db()
        .execute(
            "SELECT id FROM folders WHERE id = ? AND user_id = ?",
            (int(cleaned), user_id),
        )
        .fetchone()
    )
    if folder is None:
        return None, "Selected folder does not exist in your account."
    return folder["id"], None


def safe_return_filter(raw_filter):
    """Normalize a dashboard folder filter query string."""
    val = (raw_filter or "all").strip()
    if val in {"all", "root"} or val.isdigit():
        return val
    return "all"


def build_dashboard_context(
    user_id,
    active_filter="all",
    folder_error=None,
    upload_error=None,
):
    """Query folders, counts, and filtered personal files for the dashboard."""
    db = get_db()
    active_filter = safe_return_filter(active_filter)

    folders = db.execute(
        """
        SELECT
            fd.id,
            fd.name,
            fd.created_at,
            COUNT(fl.id) AS file_count
        FROM folders AS fd
        LEFT JOIN files AS fl ON fl.folder_id = fd.id AND fl.user_id = fd.user_id
        WHERE fd.user_id = ?
        GROUP BY fd.id
        ORDER BY fd.name COLLATE NOCASE ASC
        """,
        (user_id,),
    ).fetchall()

    total_files = db.execute(
        "SELECT COUNT(*) FROM files WHERE user_id = ?", (user_id,)
    ).fetchone()[0]
    root_files = db.execute(
        "SELECT COUNT(*) FROM files WHERE user_id = ? AND folder_id IS NULL",
        (user_id,),
    ).fetchone()[0]

    selected_folder = None
    if active_filter == "root":
        files = db.execute(
            """
            SELECT fl.id, fl.original_name, fl.file_size, fl.uploaded_at, fl.folder_id, NULL AS folder_name
            FROM files AS fl
            WHERE fl.user_id = ? AND fl.folder_id IS NULL
            ORDER BY fl.id DESC
            """,
            (user_id,),
        ).fetchall()
        heading_label = "Root (Unfiled)"
    elif active_filter.isdigit():
        selected_folder = db.execute(
            "SELECT id, name FROM folders WHERE id = ? AND user_id = ?",
            (int(active_filter), user_id),
        ).fetchone()
        if selected_folder is None:
            active_filter = "all"
            files = db.execute(
                """
                SELECT fl.id, fl.original_name, fl.file_size, fl.uploaded_at, fl.folder_id, fd.name AS folder_name
                FROM files AS fl
                LEFT JOIN folders AS fd ON fd.id = fl.folder_id
                WHERE fl.user_id = ?
                ORDER BY fl.id DESC
                """,
                (user_id,),
            ).fetchall()
            heading_label = "All Personal Files"
        else:
            files = db.execute(
                """
                SELECT fl.id, fl.original_name, fl.file_size, fl.uploaded_at, fl.folder_id, fd.name AS folder_name
                FROM files AS fl
                JOIN folders AS fd ON fd.id = fl.folder_id
                WHERE fl.user_id = ? AND fl.folder_id = ?
                ORDER BY fl.id DESC
                """,
                (user_id, selected_folder["id"]),
            ).fetchall()
            heading_label = f"Folder: {selected_folder['name']}"
    else:
        files = db.execute(
            """
            SELECT fl.id, fl.original_name, fl.file_size, fl.uploaded_at, fl.folder_id, fd.name AS folder_name
            FROM files AS fl
            LEFT JOIN folders AS fd ON fd.id = fl.folder_id
            WHERE fl.user_id = ?
            ORDER BY fl.id DESC
            """,
            (user_id,),
        ).fetchall()
        heading_label = "All Personal Files"

    return {
        "folders": folders,
        "files": files,
        "total_files": total_files,
        "root_files": root_files,
        "active_filter": active_filter,
        "selected_folder": selected_folder,
        "heading_label": heading_label,
        "folder_error": folder_error,
        "upload_error": upload_error,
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
        error, "description", "You do not have permission to perform this action."
    )
    return render_template("error.html", code=403, title="Access Denied", message=message), 403


@app.errorhandler(404)
def handle_not_found(error):
    message = getattr(error, "description", "The requested item was not found.")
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
                flash("Account created! Please log in.", "success")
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
    active_filter = request.args.get("folder", "all")
    ctx = build_dashboard_context(g.user["id"], active_filter=active_filter)
    return render_template("dashboard.html", **ctx)


@app.route("/folders", methods=["POST"])
@login_required
def create_folder():
    verify_csrf()
    return_filter = safe_return_filter(request.form.get("return_folder", "all"))
    folder_name, name_error = validate_folder_name(request.form.get("name", ""))

    if name_error:
        ctx = build_dashboard_context(
            g.user["id"], active_filter=return_filter, folder_error=name_error
        )
        return render_template("dashboard.html", **ctx), 400

    db = get_db()
    if db.execute(
        "SELECT id FROM folders WHERE user_id = ? AND name = ?",
        (g.user["id"], folder_name),
    ).fetchone():
        ctx = build_dashboard_context(
            g.user["id"],
            active_filter=return_filter,
            folder_error=f'A folder named "{folder_name}" already exists.',
        )
        return render_template("dashboard.html", **ctx), 400

    cursor = db.execute(
        "INSERT INTO folders (user_id, name) VALUES (?, ?)",
        (g.user["id"], folder_name),
    )
    db.commit()
    flash(f'Created folder "{folder_name}".', "success")
    return redirect(url_for("dashboard", folder=cursor.lastrowid))


@app.route("/files/upload", methods=["POST"])
@login_required
def upload_file():
    verify_csrf()
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    return_filter = safe_return_filter(request.form.get("return_folder", "all"))

    folder_id, folder_err = resolve_owned_folder_id(
        g.user["id"], request.form.get("folder_id", "")
    )
    if folder_err:
        ctx = build_dashboard_context(
            g.user["id"], active_filter=return_filter, upload_error=folder_err
        )
        return render_template("dashboard.html", **ctx), 400

    uploaded = request.files.get("file")
    if uploaded is None or not uploaded.filename or not uploaded.filename.strip():
        ctx = build_dashboard_context(
            g.user["id"],
            active_filter=return_filter,
            upload_error="Please select a file before clicking Upload.",
        )
        return render_template("dashboard.html", **ctx), 400

    display_name, name_error = clean_display_filename(uploaded.filename)
    if name_error:
        ctx = build_dashboard_context(
            g.user["id"], active_filter=return_filter, upload_error=name_error
        )
        return render_template("dashboard.html", **ctx), 400

    stored_name = build_stored_filename(display_name)
    dest_path = os.path.join(app.config["UPLOAD_FOLDER"], stored_name)
    uploaded.save(dest_path)

    file_size = os.path.getsize(dest_path)
    if file_size == 0:
        os.remove(dest_path)
        ctx = build_dashboard_context(
            g.user["id"],
            active_filter=return_filter,
            upload_error="Uploaded file cannot be empty (0 bytes).",
        )
        return render_template("dashboard.html", **ctx), 400

    db = get_db()
    try:
        db.execute(
            """
            INSERT INTO files (user_id, folder_id, original_name, stored_name, file_size, content_type)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                g.user["id"],
                folder_id,
                display_name,
                stored_name,
                file_size,
                uploaded.mimetype,
            ),
        )
        db.commit()
    except Exception:
        if os.path.exists(dest_path):
            os.remove(dest_path)
        raise

    flash(f'Uploaded "{display_name}" ({format_file_size(file_size)}).', "success")
    target_view = str(folder_id) if folder_id is not None else return_filter
    return redirect(url_for("dashboard", folder=target_view))


def get_owned_file_or_abort(file_id):
    """Fetch a file record and verify ownership by the signed-in user."""
    record = (
        get_db()
        .execute(
            "SELECT id, user_id, folder_id, original_name, stored_name FROM files WHERE id = ?",
            (file_id,),
        )
        .fetchone()
    )
    if record is None:
        abort(404, description="No file exists with that ID.")
    if record["user_id"] != g.user["id"]:
        abort(403, description="Access denied: You can only manage your own files.")
    return record


@app.route("/files/<int:file_id>/move", methods=["POST"])
@login_required
def move_file(file_id):
    verify_csrf()
    return_filter = safe_return_filter(request.form.get("return_folder", "all"))
    record = get_owned_file_or_abort(file_id)

    target_folder_id, folder_err = resolve_owned_folder_id(
        g.user["id"], request.form.get("folder_id", "")
    )
    if folder_err:
        flash(folder_err, "danger")
        return redirect(url_for("dashboard", folder=return_filter))

    db = get_db()
    db.execute(
        "UPDATE files SET folder_id = ? WHERE id = ? AND user_id = ?",
        (target_folder_id, record["id"], g.user["id"]),
    )
    db.commit()

    if target_folder_id is None:
        dest_label = "Root (Unfiled)"
    else:
        dest_row = db.execute(
            "SELECT name FROM folders WHERE id = ?", (target_folder_id,)
        ).fetchone()
        dest_label = dest_row["name"] if dest_row else "folder"

    flash(f'Moved "{record["original_name"]}" to {dest_label}.', "success")
    return redirect(url_for("dashboard", folder=return_filter))


@app.route("/files/<int:file_id>/rename", methods=["POST"])
@login_required
def rename_file(file_id):
    verify_csrf()
    return_filter = safe_return_filter(request.form.get("return_folder", "all"))
    record = get_owned_file_or_abort(file_id)

    raw_new_name = request.form.get("new_name", "")
    if "/" in raw_new_name or "\\" in raw_new_name:
        flash("File name cannot contain path slashes ('/' or '\\').", "danger")
        return redirect(url_for("dashboard", folder=return_filter))

    new_name, name_error = clean_display_filename(
        raw_new_name, empty_message="New file name cannot be empty."
    )
    if name_error:
        flash(name_error, "danger")
        return redirect(url_for("dashboard", folder=return_filter))

    db = get_db()
    db.execute(
        "UPDATE files SET original_name = ? WHERE id = ? AND user_id = ?",
        (new_name, record["id"], g.user["id"]),
    )
    db.commit()

    flash(f'Renamed "{record["original_name"]}" to "{new_name}".', "success")
    return redirect(url_for("dashboard", folder=return_filter))


@app.route("/files/<int:file_id>/delete", methods=["POST"])
@login_required
def delete_file(file_id):
    verify_csrf()
    return_filter = safe_return_filter(request.form.get("return_folder", "all"))
    record = get_owned_file_or_abort(file_id)

    db = get_db()
    db.execute(
        "DELETE FROM files WHERE id = ? AND user_id = ?",
        (record["id"], g.user["id"]),
    )
    db.commit()

    disk_path = os.path.join(app.config["UPLOAD_FOLDER"], record["stored_name"])
    if os.path.isfile(disk_path):
        os.remove(disk_path)

    flash(f'Deleted "{record["original_name"]}".', "info")
    return redirect(url_for("dashboard", folder=return_filter))


@app.route("/download/<int:file_id>", methods=["GET"])
@login_required
def download_file(file_id):
    record = get_owned_file_or_abort(file_id)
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
    port = int(os.environ.get("PORT", 5006))
    app.run(host="127.0.0.1", port=port, debug=False, request_handler=QuietWSGIRequestHandler)
