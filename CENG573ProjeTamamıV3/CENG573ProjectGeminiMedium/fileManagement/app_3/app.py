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
DEFAULT_DB_PATH = BASE_DIR / "personal_files.db"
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
                CREATE TABLE IF NOT EXISTS folders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    owner_id INTEGER NOT NULL,
                    name TEXT NOT NULL COLLATE NOCASE,
                    created_at TEXT NOT NULL,
                    UNIQUE (owner_id, name),
                    FOREIGN KEY (owner_id) REFERENCES users (id) ON DELETE CASCADE
                )
                """
            )
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS files (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    owner_id INTEGER NOT NULL,
                    folder_id INTEGER,
                    display_name TEXT NOT NULL,
                    stored_filename TEXT NOT NULL UNIQUE,
                    size_bytes INTEGER NOT NULL,
                    uploaded_at TEXT NOT NULL,
                    FOREIGN KEY (owner_id) REFERENCES users (id) ON DELETE CASCADE,
                    FOREIGN KEY (folder_id) REFERENCES folders (id) ON DELETE SET NULL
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
                flash("Please sign in to access your files.", "warning")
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

    def get_owned_file(file_id):
        row = (
            get_db()
            .execute(
                """
                SELECT id, owner_id, folder_id, display_name, stored_filename, size_bytes
                FROM files
                WHERE id = ?
                """,
                (file_id,),
            )
            .fetchone()
        )
        if row is None:
            abort(404)
        if row["owner_id"] != g.user["id"]:
            abort(403)
        return row

    def resolve_owned_folder_id(raw_value):
        cleaned = (raw_value or "").strip()
        if cleaned in ("", "root"):
            return None, None
        if not cleaned.isdigit():
            return None, "Invalid folder selection."

        folder_id = int(cleaned)
        folder = (
            get_db()
            .execute(
                "SELECT id, owner_id, name FROM folders WHERE id = ?",
                (folder_id,),
            )
            .fetchone()
        )
        if folder is None:
            return None, "Selected folder does not exist."
        if folder["owner_id"] != g.user["id"]:
            abort(403)
        return folder_id, None

    def load_dashboard_context(
        active_filter="all",
        folder_error=None,
        upload_error=None,
        file_action_error=None,
    ):
        db = get_db()
        user_id = g.user["id"]

        folders = db.execute(
            """
            SELECT
                fl.id,
                fl.name,
                fl.created_at,
                COUNT(fi.id) AS file_count
            FROM folders AS fl
            LEFT JOIN files AS fi ON fi.folder_id = fl.id AND fi.owner_id = ?
            WHERE fl.owner_id = ?
            GROUP BY fl.id
            ORDER BY LOWER(fl.name) ASC
            """,
            (user_id, user_id),
        ).fetchall()

        total_count = db.execute(
            "SELECT COUNT(*) FROM files WHERE owner_id = ?",
            (user_id,),
        ).fetchone()[0]

        root_count = db.execute(
            "SELECT COUNT(*) FROM files WHERE owner_id = ? AND folder_id IS NULL",
            (user_id,),
        ).fetchone()[0]

        selected_folder = None
        if active_filter == "root":
            view_title = "Root (Unfiled)"
            files = db.execute(
                """
                SELECT fi.id, fi.folder_id, fi.display_name, fi.size_bytes, fi.uploaded_at, NULL AS folder_name
                FROM files AS fi
                WHERE fi.owner_id = ? AND fi.folder_id IS NULL
                ORDER BY fi.id DESC
                """,
                (user_id,),
            ).fetchall()
        elif isinstance(active_filter, int) or (
            isinstance(active_filter, str) and active_filter.isdigit()
        ):
            folder_id = int(active_filter)
            selected_folder = db.execute(
                "SELECT id, owner_id, name FROM folders WHERE id = ?",
                (folder_id,),
            ).fetchone()
            if selected_folder is None:
                abort(404)
            if selected_folder["owner_id"] != user_id:
                abort(403)
            active_filter = str(folder_id)
            view_title = f"Folder: {selected_folder['name']}"
            files = db.execute(
                """
                SELECT fi.id, fi.folder_id, fi.display_name, fi.size_bytes, fi.uploaded_at, fl.name AS folder_name
                FROM files AS fi
                LEFT JOIN folders AS fl ON fl.id = fi.folder_id
                WHERE fi.owner_id = ? AND fi.folder_id = ?
                ORDER BY fi.id DESC
                """,
                (user_id, folder_id),
            ).fetchall()
        else:
            active_filter = "all"
            view_title = "All Files"
            files = db.execute(
                """
                SELECT fi.id, fi.folder_id, fi.display_name, fi.size_bytes, fi.uploaded_at, fl.name AS folder_name
                FROM files AS fi
                LEFT JOIN folders AS fl ON fl.id = fi.folder_id
                WHERE fi.owner_id = ?
                ORDER BY fi.id DESC
                """,
                (user_id,),
            ).fetchall()

        return {
            "folders": folders,
            "files": files,
            "total_count": total_count,
            "root_count": root_count,
            "active_filter": active_filter,
            "selected_folder": selected_folder,
            "view_title": view_title,
            "allowed_extensions": sorted(ALLOWED_EXTENSIONS),
            "max_size_label": format_file_size(app.config["MAX_CONTENT_LENGTH"]),
            "folder_error": folder_error,
            "upload_error": upload_error,
            "file_action_error": file_action_error,
        }

    def sanitize_filter_arg(raw_filter):
        val = (raw_filter or "all").strip()
        if val in ("all", "root"):
            return val
        if val.isdigit():
            folder = (
                get_db()
                .execute(
                    "SELECT owner_id FROM folders WHERE id = ?",
                    (int(val),),
                )
                .fetchone()
            )
            if folder is not None and folder["owner_id"] == g.user["id"]:
                return val
        return "all"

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
        ctx = load_dashboard_context(
            upload_error=f"File exceeds the maximum allowed size of {max_size_label}."
        )
        return render_template("dashboard.html", **ctx), 413

    @app.get("/")
    def index():
        if g.user is not None:
            return redirect(url_for("dashboard"))
        return redirect(url_for("login"))

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if g.user is not None:
            return redirect(url_for("dashboard"))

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
            return redirect(url_for("dashboard"))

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
                    flash(f"Signed in as {user['username']}.", "success")
                    return redirect(url_for("dashboard"))

            return (
                render_template("login.html", form_data=form_data, errors=errors),
                400,
            )

        return render_template("login.html", form_data=form_data, errors=errors)

    @app.get("/dashboard")
    @login_required
    def dashboard():
        active_filter = request.args.get("folder", "all").strip() or "all"
        ctx = load_dashboard_context(active_filter=active_filter)
        return render_template("dashboard.html", **ctx)

    @app.post("/folders")
    @login_required
    def create_folder():
        name = (request.form.get("name") or "").strip()
        return_filter = sanitize_filter_arg(request.form.get("current_filter"))

        error = None
        if not name:
            error = "Folder name is required."
        elif len(name) > 60:
            error = "Folder name must be 60 characters or fewer."
        elif "/" in name or "\\" in name or any(ord(c) < 32 for c in name):
            error = "Folder name cannot contain slashes or control characters."

        if error:
            ctx = load_dashboard_context(
                active_filter=return_filter, folder_error=error
            )
            return render_template("dashboard.html", **ctx), 400

        db = get_db()
        created_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        try:
            cur = db.execute(
                """
                INSERT INTO folders (owner_id, name, created_at)
                VALUES (?, ?, ?)
                """,
                (g.user["id"], name, created_at),
            )
            db.commit()
            new_folder_id = cur.lastrowid
        except sqlite3.IntegrityError:
            ctx = load_dashboard_context(
                active_filter=return_filter,
                folder_error=f"A folder named '{name}' already exists.",
            )
            return render_template("dashboard.html", **ctx), 400

        flash(f"Folder '{name}' created.", "success")
        return redirect(url_for("dashboard", folder=new_folder_id))

    @app.post("/upload")
    @login_required
    def upload_file():
        return_filter = sanitize_filter_arg(request.form.get("current_filter"))
        folder_id, folder_err = resolve_owned_folder_id(request.form.get("folder_id"))
        if folder_err:
            ctx = load_dashboard_context(
                active_filter=return_filter, upload_error=folder_err
            )
            return render_template("dashboard.html", **ctx), 400

        uploaded = request.files.get("file")
        error = None
        if uploaded is None or not (uploaded.filename or "").strip():
            error = "Please choose a file to upload."
        else:
            safe_name = secure_filename(Path(uploaded.filename).name)
            ext = extract_extension(safe_name)

            if not safe_name or not ext:
                error = "File must have a valid filename and extension."
            elif len(safe_name) > 150:
                error = "Filename must be 150 characters or fewer."
            elif ext not in ALLOWED_EXTENSIONS:
                allowed_list = ", ".join(sorted(ALLOWED_EXTENSIONS))
                error = (
                    f"Unsupported file type '.{ext}'. Allowed types: {allowed_list}."
                )

        if error:
            ctx = load_dashboard_context(
                active_filter=return_filter, upload_error=error
            )
            return render_template("dashboard.html", **ctx), 400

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
            ctx = load_dashboard_context(
                active_filter=return_filter,
                upload_error="Uploaded file cannot be empty (0 bytes).",
            )
            return render_template("dashboard.html", **ctx), 400

        uploaded_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        db = get_db()
        db.execute(
            """
            INSERT INTO files (owner_id, folder_id, display_name, stored_filename, size_bytes, uploaded_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (g.user["id"], folder_id, safe_name, stored_name, size_bytes, uploaded_at),
        )
        db.commit()

        flash(f"Uploaded '{safe_name}'.", "success")
        target_view = str(folder_id) if folder_id is not None else return_filter
        return redirect(url_for("dashboard", folder=target_view))

    @app.post("/files/<int:file_id>/move")
    @login_required
    def move_file(file_id):
        file_row = get_owned_file(file_id)
        return_filter = sanitize_filter_arg(request.form.get("current_filter"))

        target_folder_id, folder_err = resolve_owned_folder_id(
            request.form.get("folder_id")
        )
        if folder_err:
            ctx = load_dashboard_context(
                active_filter=return_filter, file_action_error=folder_err
            )
            return render_template("dashboard.html", **ctx), 400

        db = get_db()
        db.execute(
            "UPDATE files SET folder_id = ? WHERE id = ? AND owner_id = ?",
            (target_folder_id, file_id, g.user["id"]),
        )
        db.commit()

        if target_folder_id is None:
            destination_label = "Root (Unfiled)"
        else:
            folder_row = db.execute(
                "SELECT name FROM folders WHERE id = ?", (target_folder_id,)
            ).fetchone()
            destination_label = folder_row["name"]

        flash(
            f"Moved '{file_row['display_name']}' to {destination_label}.",
            "info",
        )
        return redirect(url_for("dashboard", folder=return_filter))

    @app.post("/files/<int:file_id>/rename")
    @login_required
    def rename_file(file_id):
        file_row = get_owned_file(file_id)
        return_filter = sanitize_filter_arg(request.form.get("current_filter"))
        raw_new_name = (request.form.get("new_name") or "").strip()

        orig_ext = extract_extension(file_row["stored_filename"])
        error = None
        final_name = ""

        if not raw_new_name:
            error = "New file name cannot be empty."
        elif "/" in raw_new_name or "\\" in raw_new_name:
            error = "File name cannot contain slashes."
        else:
            if "." in raw_new_name:
                stem_part, provided_ext = raw_new_name.rsplit(".", 1)
                if provided_ext.lower() != orig_ext:
                    error = f"File extension must remain '.{orig_ext}'."
            else:
                stem_part = raw_new_name

            if not error:
                clean_stem = secure_filename(stem_part).strip("._-")
                if not clean_stem:
                    error = "Enter a valid file name using letters or numbers."
                else:
                    final_name = f"{clean_stem}.{orig_ext}"
                    if len(final_name) > 150:
                        error = "File name must be 150 characters or fewer."

        if error:
            ctx = load_dashboard_context(
                active_filter=return_filter, file_action_error=error
            )
            return render_template("dashboard.html", **ctx), 400

        db = get_db()
        db.execute(
            "UPDATE files SET display_name = ? WHERE id = ? AND owner_id = ?",
            (final_name, file_id, g.user["id"]),
        )
        db.commit()

        flash(
            f"Renamed '{file_row['display_name']}' to '{final_name}'.",
            "success",
        )
        return redirect(url_for("dashboard", folder=return_filter))

    @app.post("/files/<int:file_id>/delete")
    @login_required
    def delete_file(file_id):
        file_row = get_owned_file(file_id)
        return_filter = sanitize_filter_arg(request.form.get("current_filter"))

        db = get_db()
        db.execute(
            "DELETE FROM files WHERE id = ? AND owner_id = ?",
            (file_id, g.user["id"]),
        )
        db.commit()

        target_dir = Path(app.config["UPLOAD_FOLDER"]).resolve()
        stored_path = (target_dir / file_row["stored_filename"]).resolve()
        if stored_path.parent == target_dir:
            stored_path.unlink(missing_ok=True)

        flash(f"Deleted '{file_row['display_name']}'.", "secondary")
        return redirect(url_for("dashboard", folder=return_filter))

    @app.get("/files/<int:file_id>/download")
    @login_required
    def download_file(file_id):
        file_row = get_owned_file(file_id)
        target_dir = Path(app.config["UPLOAD_FOLDER"]).resolve()
        stored_path = (target_dir / file_row["stored_filename"]).resolve()
        if stored_path.parent != target_dir or not stored_path.is_file():
            abort(404)

        return send_from_directory(
            target_dir,
            file_row["stored_filename"],
            as_attachment=True,
            download_name=file_row["display_name"],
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
