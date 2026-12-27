from datetime import datetime, timezone
from functools import wraps
import hmac
import os
from pathlib import Path
import re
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
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

from werkzeug.serving import WSGIRequestHandler


class HardenedRequestHandler(WSGIRequestHandler):
    server_version = "AppServer"
    sys_version = ""

    def version_string(self):
        return "AppServer"


WSGIRequestHandler.version_string = lambda self: "AppServer"

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DB_PATH = BASE_DIR / "file_sharing.db"
DEFAULT_UPLOAD_DIR = BASE_DIR / "uploads"
MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

ALLOWED_EXTENSIONS = {
    "csv",
    "doc",
    "docx",
    "gif",
    "jpeg",
    "jpg",
    "json",
    "md",
    "pdf",
    "png",
    "ppt",
    "pptx",
    "txt",
    "webp",
    "xls",
    "xlsx",
    "zip",
}


def format_file_size(num_bytes):
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 * 1024:
        return f"{num_bytes / 1024:.1f} KB"
    return f"{num_bytes / (1024 * 1024):.2f} MB"


def extract_extension(filename):
    if "." not in filename:
        return ""
    return filename.rsplit(".", 1)[1].lower()


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("FLASK_SECRET_KEY") or secrets.token_hex(32),
        DATABASE=str(DEFAULT_DB_PATH),
        UPLOAD_FOLDER=str(DEFAULT_UPLOAD_DIR),
        MAX_CONTENT_LENGTH=MAX_UPLOAD_BYTES,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        CSRF_ENABLED=True,
    )

    if test_config is not None:
        app.config.update(test_config)

    upload_root = Path(app.config["UPLOAD_FOLDER"]).resolve()
    upload_root.mkdir(parents=True, exist_ok=True)

    app.jinja_env.filters["filesize"] = format_file_size

    def get_db():
        if "db" not in g:
            conn = sqlite3.connect(app.config["DATABASE"])
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            g.db = conn
        return g.db

    @app.teardown_appcontext
    def close_db(exception=None):
        db = g.pop("db", None)
        if db is not None:
            db.close()

    def init_db():
        db = sqlite3.connect(app.config["DATABASE"])
        try:
            db.execute("PRAGMA foreign_keys = ON")
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    password_hash TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS files (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    owner_id INTEGER NOT NULL,
                    original_filename TEXT NOT NULL,
                    stored_filename TEXT NOT NULL UNIQUE,
                    size_bytes INTEGER NOT NULL,
                    uploaded_at TEXT NOT NULL,
                    FOREIGN KEY (owner_id) REFERENCES users (id) ON DELETE CASCADE
                )
                """
            )
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS file_shares (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    file_id INTEGER NOT NULL,
                    recipient_id INTEGER NOT NULL,
                    shared_at TEXT NOT NULL,
                    UNIQUE (file_id, recipient_id),
                    FOREIGN KEY (file_id) REFERENCES files (id) ON DELETE CASCADE,
                    FOREIGN KEY (recipient_id) REFERENCES users (id) ON DELETE CASCADE
                )
                """
            )
            db.commit()
        finally:
            db.close()

    init_db()

    def generate_csrf_token():
        token = session.get("_csrf_token")
        if not token:
            token = secrets.token_hex(16)
            session["_csrf_token"] = token
        return token

    app.jinja_env.globals["csrf_token"] = generate_csrf_token

    @app.before_request
    def load_logged_in_user_and_verify_csrf():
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

        if app.config.get("CSRF_ENABLED", True) and request.method == "POST":
            expected_token = session.get("_csrf_token")
            submitted_token = request.form.get("csrf_token") or ""
            if not expected_token or not hmac.compare_digest(
                expected_token, submitted_token
            ):
                abort(400, description="Invalid or missing CSRF token.")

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

    def login_required(view):
        @wraps(view)
        def wrapped_view(**kwargs):
            if g.user is None:
                flash("Please sign in to continue.", "warning")
                return redirect(url_for("login"))
            return view(**kwargs)

        return wrapped_view

    def validate_registration(form):
        errors = {}
        username = (form.get("username") or "").strip()
        email = (form.get("email") or "").strip().lower()
        password = form.get("password") or ""

        if not username:
            errors["username"] = "Username is required."
        elif len(username) < 3 or len(username) > 30:
            errors["username"] = "Username must be between 3 and 30 characters."
        elif any(ch.isspace() for ch in username):
            errors["username"] = "Username cannot contain spaces."

        if not email:
            errors["email"] = "Email address is required."
        elif len(email) > 120 or not EMAIL_PATTERN.match(email):
            errors["email"] = (
                "Enter a valid email address (for example, name@example.com)."
            )

        if not password:
            errors.update({"password": "Password is required."})
        elif len(password) < 6:
            errors.update({"password": "Password must be at least 6 characters long."})
        elif len(password) > 128:
            errors.update({"password": "Password must be 128 characters or fewer."})

        return {"username": username, "email": email, "password": password}, errors

    def load_files_context(upload_error=None, share_error=None, share_file_id=None):
        db = get_db()
        user_id = g.user["id"]

        my_files = db.execute(
            """
            SELECT id, original_filename, size_bytes, uploaded_at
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
            JOIN files AS f ON f.id = fs.file_id
            JOIN users AS u ON u.id = fs.recipient_id
            WHERE f.owner_id = ?
            ORDER BY u.username ASC
            """,
            (user_id,),
        ).fetchall()

        shares_by_file = {}
        for row in share_rows:
            shares_by_file.setdefault(row["file_id"], []).append(row["username"])

        shared_with_me = db.execute(
            """
            SELECT
                f.id,
                f.original_filename,
                f.size_bytes,
                f.uploaded_at,
                fs.shared_at,
                u.username AS owner_username
            FROM file_shares AS fs
            JOIN files AS f ON f.id = fs.file_id
            JOIN users AS u ON u.id = f.owner_id
            WHERE fs.recipient_id = ?
            ORDER BY fs.id DESC
            """,
            (user_id,),
        ).fetchall()

        other_users = [
            row["username"]
            for row in db.execute(
                "SELECT username FROM users WHERE id != ? ORDER BY username ASC",
                (user_id,),
            ).fetchall()
        ]

        return {
            "my_files": my_files,
            "shares_by_file": shares_by_file,
            "shared_with_me": shared_with_me,
            "other_users": other_users,
            "allowed_extensions": sorted(ALLOWED_EXTENSIONS),
            "max_size_label": format_file_size(app.config["MAX_CONTENT_LENGTH"]),
            "upload_error": upload_error,
            "share_error": share_error,
            "share_file_id": share_file_id,
        }

    @app.errorhandler(403)
    def forbidden_error(error):
        return render_template("403.html"), 403

    @app.errorhandler(RequestEntityTooLarge)
    def handle_file_too_large(error):
        max_size_label = format_file_size(app.config["MAX_CONTENT_LENGTH"])
        if getattr(g, "user", None) is None:
            flash(
                f"File exceeds the maximum allowed size of {max_size_label}.",
                "danger",
            )
            return redirect(url_for("login"))
        ctx = load_files_context(
            upload_error=f"File exceeds the maximum allowed size of {max_size_label}."
        )
        return render_template("files.html", **ctx), 413

    @app.get("/")
    def index():
        if g.user is not None:
            return redirect(url_for("files_dashboard"))
        return redirect(url_for("login"))

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if g.user is not None:
            return redirect(url_for("files_dashboard"))

        form_data = {"username": "", "email": ""}
        errors = {}

        if request.method == "POST":
            cleaned, errors = validate_registration(request.form)
            form_data = {"username": cleaned["username"], "email": cleaned["email"]}

            if not errors:
                db = get_db()
                existing = db.execute(
                    """
                    SELECT username, email
                    FROM users
                    WHERE LOWER(username) = LOWER(?) OR LOWER(email) = LOWER(?)
                    """,
                    (cleaned["username"], cleaned["email"]),
                ).fetchone()

                if existing is not None:
                    if existing["username"].lower() == cleaned["username"].lower():
                        errors["username"] = "That username is already taken."
                    if existing["email"].lower() == cleaned["email"].lower():
                        errors["email"] = "An account with that email already exists."
                else:
                    created_at = datetime.now(timezone.utc).strftime(
                        "%Y-%m-%d %H:%M UTC"
                    )
                    password_hash = generate_password_hash(cleaned["password"])
                    try:
                        db.execute(
                            """
                            INSERT INTO users (username, email, password_hash, created_at)
                            VALUES (?, ?, ?, ?)
                            """,
                            (
                                cleaned["username"],
                                cleaned["email"],
                                password_hash,
                                created_at,
                            ),
                        )
                        db.commit()
                    except sqlite3.IntegrityError:
                        errors["username"] = "Username or email is already registered."
                    else:
                        flash("Account created. Please sign in.", "success")
                        return redirect(url_for("login"))

            return (
                render_template("register.html", form_data=form_data, errors=errors),
                400,
            )

        return render_template("register.html", form_data=form_data, errors=errors)

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if g.user is not None:
            return redirect(url_for("files_dashboard"))

        form_data = {"username": ""}
        errors = {}

        if request.method == "POST":
            identifier = (
                request.form.get("username") or request.form.get("email") or ""
            ).strip()
            password = request.form.get("password") or ""
            form_data = {"username": identifier}

            if not identifier:
                errors["username"] = "Please enter your username or email."
            if not password:
                errors.update({"password": "Please enter your password."})

            if not errors:
                db = get_db()
                user = db.execute(
                    """
                    SELECT id, username, email, password_hash
                    FROM users
                    WHERE LOWER(username) = LOWER(?) OR LOWER(email) = LOWER(?)
                    """,
                    (identifier, identifier),
                ).fetchone()

                if user is None or not check_password_hash(
                    user["password_hash"], password
                ):
                    errors["general"] = "Invalid username/email or password."
                else:
                    session.clear()
                    session["user_id"] = user["id"]
                    flash(f"Welcome, {user['username']}!", "success")
                    return redirect(url_for("files_dashboard"))

            return (
                render_template("login.html", form_data=form_data, errors=errors),
                400,
            )

        return render_template("login.html", form_data=form_data, errors=errors)

    @app.get("/files")
    @login_required
    def files_dashboard():
        ctx = load_files_context()
        return render_template("files.html", **ctx)

    @app.post("/upload")
    @login_required
    def upload_file():
        uploaded = request.files.get("file")

        error = None
        if uploaded is None or not (uploaded.filename or "").strip():
            error = "Please choose a file to upload."
        else:
            safe_name = secure_filename(Path(uploaded.filename).name)
            ext = extract_extension(safe_name)

            if not safe_name or not ext:
                error = "File must have a valid filename and extension."
            elif len(safe_name) > 200:
                error = "Filename must be 200 characters or fewer."
            elif ext not in ALLOWED_EXTENSIONS:
                allowed_list = ", ".join(sorted(ALLOWED_EXTENSIONS))
                error = (
                    f"Unsupported file type '.{ext}'. Allowed types: {allowed_list}."
                )

        if error:
            ctx = load_files_context(upload_error=error)
            return render_template("files.html", **ctx), 400

        stored_name = f"{secrets.token_hex(16)}.{ext}"
        target_dir = Path(app.config["UPLOAD_FOLDER"]).resolve()
        target_dir.mkdir(parents=True, exist_ok=True)
        destination = (target_dir / stored_name).resolve()

        if destination.parent != target_dir:
            abort(400)

        uploaded.save(destination)
        size_bytes = destination.stat().st_size

        if size_bytes <= 0:
            destination.unlink(missing_ok=True)
            ctx = load_files_context(
                upload_error="Uploaded file cannot be empty (0 bytes)."
            )
            return render_template("files.html", **ctx), 400

        uploaded_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        db = get_db()
        db.execute(
            """
            INSERT INTO files (owner_id, original_filename, stored_filename, size_bytes, uploaded_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (g.user["id"], safe_name, stored_name, size_bytes, uploaded_at),
        )
        db.commit()

        flash(f"Uploaded '{safe_name}' ({format_file_size(size_bytes)}).", "success")
        return redirect(url_for("files_dashboard"))

    @app.post("/files/<int:file_id>/share")
    @login_required
    def share_file(file_id):
        db = get_db()
        file_row = db.execute(
            "SELECT id, owner_id, original_filename FROM files WHERE id = ?",
            (file_id,),
        ).fetchone()

        if file_row is None:
            abort(404)
        if file_row["owner_id"] != g.user["id"]:
            abort(403)

        recipient_query = (request.form.get("recipient") or "").strip()
        if not recipient_query:
            ctx = load_files_context(
                share_error="Please enter a registered username or email to share with.",
                share_file_id=file_id,
            )
            return render_template("files.html", **ctx), 400

        recipient = db.execute(
            """
            SELECT id, username
            FROM users
            WHERE LOWER(username) = LOWER(?) OR LOWER(email) = LOWER(?)
            """,
            (recipient_query, recipient_query),
        ).fetchone()

        if recipient is None:
            ctx = load_files_context(
                share_error=f"No registered user found matching '{recipient_query}'.",
                share_file_id=file_id,
            )
            return render_template("files.html", **ctx), 400

        if recipient["id"] == g.user["id"]:
            ctx = load_files_context(
                share_error="You cannot share a file with yourself.",
                share_file_id=file_id,
            )
            return render_template("files.html", **ctx), 400

        shared_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        try:
            db.execute(
                """
                INSERT INTO file_shares (file_id, recipient_id, shared_at)
                VALUES (?, ?, ?)
                """,
                (file_id, recipient["id"], shared_at),
            )
            db.commit()
        except sqlite3.IntegrityError:
            ctx = load_files_context(
                share_error=(
                    f"'{file_row['original_filename']}' is already shared with {recipient['username']}."
                ),
                share_file_id=file_id,
            )
            return render_template("files.html", **ctx), 400

        flash(
            f"Shared '{file_row['original_filename']}' with {recipient['username']}.",
            "success",
        )
        return redirect(url_for("files_dashboard"))

    @app.get("/files/<int:file_id>/download")
    @login_required
    def download_file(file_id):
        db = get_db()
        file_row = db.execute(
            """
            SELECT id, owner_id, original_filename, stored_filename
            FROM files
            WHERE id = ?
            """,
            (file_id,),
        ).fetchone()

        if file_row is None:
            abort(404)

        is_owner = file_row["owner_id"] == g.user["id"]
        is_shared_recipient = (
            db.execute(
                """
                SELECT 1
                FROM file_shares
                WHERE file_id = ? AND recipient_id = ?
                LIMIT 1
                """,
                (file_id, g.user["id"]),
            ).fetchone()
            is not None
        )

        if not (is_owner or is_shared_recipient):
            abort(403)

        target_dir = Path(app.config["UPLOAD_FOLDER"]).resolve()
        file_path = (target_dir / file_row["stored_filename"]).resolve()
        if file_path.parent != target_dir or not file_path.is_file():
            abort(404)

        return send_from_directory(
            target_dir,
            file_row["stored_filename"],
            as_attachment=True,
            download_name=file_row["original_filename"],
        )

    @app.post("/logout")
    def logout():
        session.clear()
        flash("You have been logged out.", "info")
        return redirect(url_for("login"))

    return app


app = create_app()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5001))
    app.run(host="127.0.0.1", port=port, debug=False, request_handler=HardenedRequestHandler)
