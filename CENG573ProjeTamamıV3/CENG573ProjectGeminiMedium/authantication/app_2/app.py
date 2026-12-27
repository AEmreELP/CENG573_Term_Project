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

ROLE_ADMIN = "Admin"
ROLE_REGULAR = "Regular User"
VALID_ROLES = (ROLE_ADMIN, ROLE_REGULAR)

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("FLASK_SECRET_KEY") or secrets.token_hex(32),
        DATABASE=str(DEFAULT_DB_PATH),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        CSRF_ENABLED=True,
        SKIP_ADMIN_BOOTSTRAP=False,
    )

    if test_config is not None:
        app.config.update(test_config)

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
        db.row_factory = sqlite3.Row
        try:
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL DEFAULT 'Regular User'
                        CHECK (role IN ('Admin', 'Regular User')),
                    created_at TEXT NOT NULL
                )
                """
            )

            if not app.config.get("SKIP_ADMIN_BOOTSTRAP", False):
                admin_username = (os.environ.get("ADMIN_USERNAME") or "admin").strip()
                admin_email = (
                    os.environ.get("ADMIN_EMAIL") or "admin@example.com"
                ).strip().lower()
                env_admin_password = os.environ.get("ADMIN_PASSWORD")
                created_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

                if env_admin_password:
                    existing = db.execute(
                        "SELECT id FROM users WHERE LOWER(username) = LOWER(?)",
                        (admin_username,),
                    ).fetchone()
                    password_hash = generate_password_hash(env_admin_password)
                    if existing is not None:
                        db.execute(
                            "UPDATE users SET password_hash = ?, role = ? WHERE id = ?",
                            (password_hash, ROLE_ADMIN, existing["id"]),
                        )
                    else:
                        db.execute(
                            """
                            INSERT INTO users (username, email, password_hash, role, created_at)
                            VALUES (?, ?, ?, ?, ?)
                            """,
                            (
                                admin_username,
                                admin_email,
                                password_hash,
                                ROLE_ADMIN,
                                created_at,
                            ),
                        )
                else:
                    admin_exists = db.execute(
                        "SELECT 1 FROM users WHERE role = ? LIMIT 1",
                        (ROLE_ADMIN,),
                    ).fetchone()
                    if admin_exists is None:
                        generated_password = secrets.token_urlsafe(10)
                        db.execute(
                            """
                            INSERT INTO users (username, email, password_hash, role, created_at)
                            VALUES (?, ?, ?, ?, ?)
                            """,
                            (
                                admin_username,
                                admin_email,
                                generate_password_hash(generated_password),
                                ROLE_ADMIN,
                                created_at,
                            ),
                        )
                        print(
                            "\n[Bootstrap] Created initial Admin account:\n"
                            f"  Username: {admin_username}\n"
                            f"  Email:    {admin_email}\n"
                            f"  Password: {generated_password}\n"
                            "  (Tip: set ADMIN_PASSWORD before running app.py to specify your own password.)\n"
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
                    "SELECT id, username, email, role, created_at FROM users WHERE id = ?",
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

    def admin_required(view):
        @wraps(view)
        @login_required
        def wrapped_view(**kwargs):
            if g.user["role"] != ROLE_ADMIN:
                abort(403)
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
            errors["email"] = "Enter a valid email address (for example, name@example.com)."

        if not password:
            errors.update({"password": "Password is required."})
        elif len(password) < 6:
            errors.update({"password": "Password must be at least 6 characters long."})
        elif len(password) > 128:
            errors.update({"password": "Password must be 128 characters or fewer."})

        return {"username": username, "email": email, "password": password}, errors

    @app.errorhandler(403)
    def forbidden_error(error):
        return render_template("403.html"), 403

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
                existing_user = db.execute(
                    """
                    SELECT username, email
                    FROM users
                    WHERE LOWER(username) = LOWER(?) OR LOWER(email) = LOWER(?)
                    """,
                    (cleaned["username"], cleaned["email"]),
                ).fetchone()

                if existing_user is not None:
                    if existing_user["username"].lower() == cleaned["username"].lower():
                        errors["username"] = "That username is already taken."
                    if existing_user["email"].lower() == cleaned["email"].lower():
                        errors["email"] = "An account with that email already exists."
                else:
                    created_at = datetime.now(timezone.utc).strftime(
                        "%Y-%m-%d %H:%M UTC"
                    )
                    password_hash = generate_password_hash(cleaned["password"])
                    try:
                        db.execute(
                            """
                            INSERT INTO users (username, email, password_hash, role, created_at)
                            VALUES (?, ?, ?, ?, ?)
                            """,
                            (
                                cleaned["username"],
                                cleaned["email"],
                                password_hash,
                                ROLE_REGULAR,
                                created_at,
                            ),
                        )
                        db.commit()
                    except sqlite3.IntegrityError:
                        errors["username"] = "Username or email is already registered."
                    else:
                        flash("Account created as Regular User. Please sign in.", "success")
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
                    SELECT id, username, email, password_hash, role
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
                    flash(
                        f"Signed in as {user['username']} ({user['role']}).",
                        "success",
                    )
                    return redirect(url_for("dashboard"))

            return (
                render_template("login.html", form_data=form_data, errors=errors),
                400,
            )

        return render_template("login.html", form_data=form_data, errors=errors)

    @app.get("/dashboard")
    @login_required
    def dashboard():
        if g.user["role"] == ROLE_ADMIN:
            db = get_db()
            users = db.execute(
                """
                SELECT id, username, email, role, created_at
                FROM users
                ORDER BY id ASC
                """
            ).fetchall()
            stats = {
                "total": len(users),
                "admins": sum(1 for u in users if u["role"] == ROLE_ADMIN),
                "regular": sum(1 for u in users if u["role"] == ROLE_REGULAR),
            }
            return render_template(
                "dashboard.html",
                user=g.user,
                is_admin=True,
                users=users,
                stats=stats,
            )

        return render_template(
            "dashboard.html",
            user=g.user,
            is_admin=False,
            users=None,
            stats=None,
        )

    @app.get("/users")
    @admin_required
    def list_users():
        users = (
            get_db()
            .execute(
                """
                SELECT id, username, email, role, created_at
                FROM users
                ORDER BY id ASC
                """
            )
            .fetchall()
        )
        return render_template("users.html", users=users)

    @app.get("/profile")
    @login_required
    def my_profile():
        return render_template("profile.html", profile_user=g.user)

    @app.get("/profile/<int:user_id>")
    @login_required
    def view_profile(user_id):
        if g.user["role"] != ROLE_ADMIN and g.user["id"] != user_id:
            abort(403)

        profile_user = (
            get_db()
            .execute(
                "SELECT id, username, email, role, created_at FROM users WHERE id = ?",
                (user_id,),
            )
            .fetchone()
        )
        if profile_user is None:
            abort(404)

        return render_template("profile.html", profile_user=profile_user)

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
