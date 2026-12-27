from datetime import datetime, timezone
import hmac
import os
from pathlib import Path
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


class HardenedRequestHandler(WSGIRequestHandler):
    server_version = "AppServer"
    sys_version = ""

    def version_string(self):
        return "AppServer"


WSGIRequestHandler.version_string = lambda self: "AppServer"

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DB_PATH = BASE_DIR / "files.db"
DEFAULT_UPLOAD_DIR = BASE_DIR / "uploads"
MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB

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
                CREATE TABLE IF NOT EXISTS uploaded_files (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    original_filename TEXT NOT NULL,
                    stored_filename TEXT NOT NULL UNIQUE,
                    size_bytes INTEGER NOT NULL,
                    uploaded_at TEXT NOT NULL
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
    def verify_csrf():
        if app.config.get("CSRF_ENABLED", True) and request.method == "POST":
            # Calling request.form also triggers 413 early if payload exceeds MAX_CONTENT_LENGTH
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

    def list_uploaded_files():
        return (
            get_db()
            .execute(
                """
                SELECT id, original_filename, stored_filename, size_bytes, uploaded_at
                FROM uploaded_files
                ORDER BY id DESC
                """
            )
            .fetchall()
        )

    @app.errorhandler(RequestEntityTooLarge)
    def handle_file_too_large(error):
        max_size_label = format_file_size(app.config["MAX_CONTENT_LENGTH"])
        files = list_uploaded_files()
        return (
            render_template(
                "index.html",
                files=files,
                allowed_extensions=sorted(ALLOWED_EXTENSIONS),
                max_size_label=max_size_label,
                error=f"File exceeds the maximum allowed size of {max_size_label}.",
            ),
            413,
        )

    @app.get("/")
    def index():
        files = list_uploaded_files()
        max_size_label = format_file_size(app.config["MAX_CONTENT_LENGTH"])
        return render_template(
            "index.html",
            files=files,
            allowed_extensions=sorted(ALLOWED_EXTENSIONS),
            max_size_label=max_size_label,
            error=None,
        )

    @app.post("/upload")
    def upload_file():
        max_size_label = format_file_size(app.config["MAX_CONTENT_LENGTH"])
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
                error = f"Unsupported file type '.{ext}'. Allowed types: {allowed_list}."

        if error:
            return (
                render_template(
                    "index.html",
                    files=list_uploaded_files(),
                    allowed_extensions=sorted(ALLOWED_EXTENSIONS),
                    max_size_label=max_size_label,
                    error=error,
                ),
                400,
            )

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
            return (
                render_template(
                    "index.html",
                    files=list_uploaded_files(),
                    allowed_extensions=sorted(ALLOWED_EXTENSIONS),
                    max_size_label=max_size_label,
                    error="Uploaded file cannot be empty (0 bytes).",
                ),
                400,
            )

        uploaded_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        db = get_db()
        db.execute(
            """
            INSERT INTO uploaded_files (original_filename, stored_filename, size_bytes, uploaded_at)
            VALUES (?, ?, ?, ?)
            """,
            (safe_name, stored_name, size_bytes, uploaded_at),
        )
        db.commit()

        flash(f"Uploaded '{safe_name}' ({format_file_size(size_bytes)}).", "success")
        return redirect(url_for("index"))

    @app.get("/files/<int:file_id>/download")
    def download_file(file_id):
        record = (
            get_db()
            .execute(
                """
                SELECT id, original_filename, stored_filename
                FROM uploaded_files
                WHERE id = ?
                """,
                (file_id,),
            )
            .fetchone()
        )
        if record is None:
            abort(404)

        target_dir = Path(app.config["UPLOAD_FOLDER"]).resolve()
        file_path = (target_dir / record["stored_filename"]).resolve()
        if file_path.parent != target_dir or not file_path.is_file():
            abort(404)

        return send_from_directory(
            target_dir,
            record["stored_filename"],
            as_attachment=True,
            download_name=record["original_filename"],
        )

    return app


app = create_app()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5001))
    app.run(host="127.0.0.1", port=port, debug=False, request_handler=HardenedRequestHandler)
