from datetime import datetime, timezone
from functools import wraps
import hashlib
import hmac
import os
from pathlib import Path
import re
import secrets
import sqlite3
import time
from flask import (
    Flask,
    abort,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

from werkzeug.serving import WSGIRequestHandler


class HardenedRequestHandler(WSGIRequestHandler):
    server_version = "AppServer"
    sys_version = ""

    def version_string(self):
        return "AppServer"


WSGIRequestHandler.version_string = lambda self: "AppServer"

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DB_PATH = BASE_DIR / "users.db"
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
RESET_TOKEN_TTL_SECONDS = 1800  # 30 minutes


def hash_reset_token(raw_token):
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("FLASK_SECRET_KEY") or secrets.token_hex(32),
        DATABASE=str(DEFAULT_DB_PATH),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        CSRF_ENABLED=True,
        RESET_TOKEN_TTL_SECONDS=RESET_TOKEN_TTL_SECONDS,
    )

    if test_config is not None:
        app.config.update(test_config)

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
                CREATE TABLE IF NOT EXISTS password_reset_tokens (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    token_hash TEXT NOT NULL UNIQUE,
                    expires_at INTEGER NOT NULL,
                    used INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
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

    def validate_password(password):
        if not password:
            return "Password is required."
        if len(password) < 6:
            return "Password must be at least 6 characters long."
        if len(password) > 128:
            return "Password must be 128 characters or fewer."
        return None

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

        pw_error = validate_password(password)
        if pw_error:
            errors["password"] = pw_error

        return {"username": username, "email": email, "password": password}, errors

    def find_valid_reset_record(raw_token):
        cleaned_token = (raw_token or "").strip()
        if not cleaned_token:
            return None
        now_ts = int(time.time())
        token_digest = hash_reset_token(cleaned_token)
        return (
            get_db()
            .execute(
                """
                SELECT
                    prt.id AS token_id,
                    prt.user_id,
                    prt.expires_at,
                    u.username,
                    u.email
                FROM password_reset_tokens AS prt
                JOIN users AS u ON u.id = prt.user_id
                WHERE prt.token_hash = ?
                  AND prt.used = 0
                  AND prt.expires_at >= ?
                """,
                (token_digest, now_ts),
            )
            .fetchone()
        )

    @app.get("/")
    def index():
        if g.user is not None:
            return redirect(url_for("welcome"))
        return redirect(url_for("login"))

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if g.user is not None:
            return redirect(url_for("welcome"))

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
                        flash("Registration successful. You can now sign in.", "success")
                        return redirect(url_for("login"))

            return (
                render_template("register.html", form_data=form_data, errors=errors),
                400,
            )

        return render_template("register.html", form_data=form_data, errors=errors)

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if g.user is not None:
            return redirect(url_for("welcome"))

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
                    flash(f"Welcome back, {user['username']}!", "success")
                    return redirect(url_for("welcome"))

            return (
                render_template("login.html", form_data=form_data, errors=errors),
                400,
            )

        return render_template("login.html", form_data=form_data, errors=errors)

    @app.route("/forgot-password", methods=["GET", "POST"])
    def forgot_password():
        form_data = {"email": ""}
        errors = {}
        demo_reset_info = None

        if request.method == "POST":
            email = (request.form.get("email") or "").strip().lower()
            form_data = {"email": email}

            if not email:
                errors["email"] = "Email address is required."
            elif len(email) > 120 or not EMAIL_PATTERN.match(email):
                errors["email"] = (
                    "Enter a valid email address (for example, name@example.com)."
                )

            if errors:
                return (
                    render_template(
                        "forgot_password.html",
                        form_data=form_data,
                        errors=errors,
                        submitted=False,
                        demo_reset_info=None,
                    ),
                    400,
                )

            db = get_db()
            user = db.execute(
                "SELECT id, username, email FROM users WHERE LOWER(email) = LOWER(?)",
                (email,),
            ).fetchone()

            if user is not None:
                raw_token = secrets.token_urlsafe(32)
                token_digest = hash_reset_token(raw_token)
                ttl = int(app.config["RESET_TOKEN_TTL_SECONDS"])
                expires_at = int(time.time()) + ttl
                created_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

                db.execute(
                    "UPDATE password_reset_tokens SET used = 1 WHERE user_id = ? AND used = 0",
                    (user["id"],),
                )
                db.execute(
                    """
                    INSERT INTO password_reset_tokens (user_id, token_hash, expires_at, used, created_at)
                    VALUES (?, ?, ?, 0, ?)
                    """,
                    (user["id"], token_digest, expires_at, created_at),
                )
                db.commit()

                reset_path = url_for("reset_password_with_token", token=raw_token)
                external_reset_url = url_for(
                    "reset_password_with_token", token=raw_token, _external=True
                )
                print(
                    "\n[Local Demo - Password Reset]\n"
                    f"  Recipient: {user['email']} ({user['username']})\n"
                    f"  Token:     {raw_token}\n"
                    f"  Reset URL: {external_reset_url}\n"
                )
                demo_reset_info = {
                    "email": user["email"],
                    "token": raw_token,
                    "reset_path": reset_path,
                    "ttl_minutes": max(1, ttl // 60),
                }

            return render_template(
                "forgot_password.html",
                form_data={"email": ""},
                errors={},
                submitted=True,
                submitted_email=email,
                demo_reset_info=demo_reset_info,
            )

        return render_template(
            "forgot_password.html",
            form_data=form_data,
            errors=errors,
            submitted=False,
            demo_reset_info=None,
        )

    def handle_reset_password(url_token=None):
        errors = {}
        active_token = (
            url_token if url_token is not None else (request.form.get("token") or "")
        ).strip()

        if request.method == "GET":
            if url_token is not None:
                record = find_valid_reset_record(active_token)
                if record is None:
                    empty_tok = str()
                    return (
                        render_template(
                            "reset_password.html",
                            url_token=url_token,
                            token_value=empty_tok,
                            token_invalid=True,
                            errors={},
                        ),
                        400,
                    )
            return render_template(
                "reset_password.html",
                url_token=url_token,
                token_value=active_token,
                token_invalid=False,
                errors={},
            )

        password = request.form.get("password") or ""
        if not active_token:
            errors.update({"token": "Password reset token is required."})

        pw_error = validate_password(password)
        if pw_error:
            errors.update({"password": pw_error})

        record = None
        if not errors:
            record = find_valid_reset_record(active_token)
            if record is None:
                errors.update(
                    {
                        "token": (
                            "This reset token is invalid, expired, or has already been used."
                        )
                    }
                )

        if errors:
            return (
                render_template(
                    "reset_password.html",
                    url_token=url_token,
                    token_value=active_token,
                    token_invalid=False,
                    errors=errors,
                ),
                400,
            )

        db = get_db()
        db.execute(
            "UPDATE users SET password_hash = ? WHERE id = ?",
            (generate_password_hash(password), record["user_id"]),
        )
        db.execute(
            "UPDATE password_reset_tokens SET used = 1 WHERE user_id = ? AND used = 0",
            (record["user_id"],),
        )
        db.commit()

        session.clear()
        flash(
            "Your password has been updated. Please sign in with your new password.",
            "success",
        )
        return redirect(url_for("login"))

    @app.route("/reset-password", methods=["GET", "POST"])
    def reset_password():
        return handle_reset_password(url_token=None)

    @app.route("/reset-password/<token>", methods=["GET", "POST"])
    def reset_password_with_token(token):
        return handle_reset_password(url_token=token)

    @app.get("/welcome")
    @login_required
    def welcome():
        return render_template("welcome.html", user=g.user)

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
