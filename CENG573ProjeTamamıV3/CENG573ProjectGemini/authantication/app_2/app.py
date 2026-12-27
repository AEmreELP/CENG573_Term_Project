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
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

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
DEFAULT_DB_PATH = os.path.join(BASE_DIR, "users.db")
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

ROLE_ADMIN = "admin"
ROLE_USER = "user"
ROLE_LABELS = {
    ROLE_ADMIN: "Admin",
    ROLE_USER: "Regular User",
}

app = Flask(
    __name__,
    template_folder=os.path.join(BASE_DIR, "templates"),
    static_folder=os.path.join(BASE_DIR, "static"),
)
app.config["SECRET_KEY"] = os.environ.get(
    "SECRET_KEY", "local-academic-prototype-app2-secret-key"
)
app.config["DATABASE"] = os.environ.get("DATABASE_PATH", DEFAULT_DB_PATH)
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
    """Return a SQLite database connection for the current request."""
    if "db" not in g:
        g.db = sqlite3.connect(app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(exception=None):
    """Close the SQLite connection at the end of the request."""
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    """Create the users table with role support in SQLite if needed."""
    conn = sqlite3.connect(app.config["DATABASE"])
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE COLLATE NOCASE,
                email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL CHECK (role IN ('admin', 'user')) DEFAULT 'user',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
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
    """Validate the submitted CSRF token on POST requests."""
    if not app.config.get("CSRF_ENABLED", True):
        return
    expected = session.get("csrf_token", "")
    submitted = request.form.get("csrf_token", "")
    if not expected or not submitted or not hmac.compare_digest(expected, submitted):
        abort(400, description="Invalid or missing CSRF token.")


@app.context_processor
def inject_template_helpers():
    return {
        "csrf_token": get_csrf_token,
        "role_label": lambda role: ROLE_LABELS.get(role, role),
    }


@app.before_request
def load_logged_in_user():
    """Load the logged-in user and their role from SQLite."""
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


def login_required(view):
    """Redirect unauthenticated visitors to the login page."""

    @wraps(view)
    def wrapped_view(**kwargs):
        if g.user is None:
            flash("Please log in to access this page.", "warning")
            return redirect(url_for("login"))
        return view(**kwargs)

    return wrapped_view


def admin_required(view):
    """Allow only authenticated Admin users to access the view."""

    @wraps(view)
    @login_required
    def wrapped_view(**kwargs):
        if g.user["role"] != ROLE_ADMIN:
            abort(403, description="Only Admin users can view all registered users.")
        return view(**kwargs)

    return wrapped_view


def normalize_role(raw_role):
    """Map form input to canonical role identifier ('admin' or 'user')."""
    if raw_role is None or raw_role.strip() == "":
        return ROLE_USER
    cleaned = raw_role.strip().lower()
    if cleaned == "admin":
        return ROLE_ADMIN
    if cleaned in {"user", "regular", "regular user", "regular_user"}:
        return ROLE_USER
    return None


def validate_registration(username, email, password, raw_role):
    """Validate registration fields and return (normalized_role, errors)."""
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

    role = normalize_role(raw_role)
    if role is None:
        errors["role"] = "Please choose either Regular User or Admin."

    return role, errors


@app.errorhandler(403)
def forbidden(error):
    message = getattr(error, "description", "You do not have permission to view this page.")
    return render_template("403.html", message=message), 403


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
    form_data = {"username": "", "email": "", "role": ROLE_USER}

    if request.method == "POST":
        verify_csrf()
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        raw_role = request.form.get("role", ROLE_USER)

        role, errors = validate_registration(username, email, password, raw_role)
        form_data = {
            "username": username,
            "email": email,
            "role": role if role in ROLE_LABELS else ROLE_USER,
        }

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
                    "INSERT INTO users (username, email, password_hash, role) "
                    "VALUES (?, ?, ?, ?)",
                    (username, email, generate_password_hash(password), role),
                )
                db.commit()
            except sqlite3.IntegrityError:
                errors["username"] = "Username or email is already registered."
            else:
                flash(
                    f"Account created as {ROLE_LABELS[role]}! Please log in.",
                    "success",
                )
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
            db = get_db()
            user = db.execute(
                "SELECT id, username, email, password_hash, role FROM users "
                "WHERE username = ? OR email = ?",
                (identifier, identifier.lower()),
            ).fetchone()

            if user is None or not check_password_hash(user["password_hash"], password):
                flash("Invalid username/email or password.", "danger")
            else:
                session.clear()
                session["user_id"] = user["id"]
                return redirect(url_for("dashboard"))

    return render_template("login.html", errors=errors, identifier=identifier)


@app.route("/dashboard")
@login_required
def dashboard():
    if g.user["role"] == ROLE_ADMIN:
        db = get_db()
        all_users = db.execute(
            "SELECT id, username, email, role, created_at FROM users ORDER BY id ASC"
        ).fetchall()
        admin_count = sum(1 for u in all_users if u["role"] == ROLE_ADMIN)
        regular_count = len(all_users) - admin_count
        return render_template(
            "dashboard.html",
            user=g.user,
            all_users=all_users,
            stats={
                "total": len(all_users),
                "admins": admin_count,
                "regular_users": regular_count,
            },
        )

    return render_template("dashboard.html", user=g.user, all_users=None, stats=None)


@app.route("/users")
@admin_required
def list_users():
    all_users = (
        get_db()
        .execute(
            "SELECT id, username, email, role, created_at FROM users ORDER BY id ASC"
        )
        .fetchall()
    )
    return render_template("users.html", users=all_users)


@app.route("/profile")
@login_required
def my_profile():
    return render_template("profile.html", profile_user=g.user, is_own_profile=True)


@app.route("/users/<int:user_id>")
@login_required
def view_user_profile(user_id):
    if g.user["role"] != ROLE_ADMIN and g.user["id"] != user_id:
        abort(403, description="Regular users can only view their own profile.")

    target_user = (
        get_db()
        .execute(
            "SELECT id, username, email, role, created_at FROM users WHERE id = ?",
            (user_id,),
        )
        .fetchone()
    )
    if target_user is None:
        abort(404)

    return render_template(
        "profile.html",
        profile_user=target_user,
        is_own_profile=(target_user["id"] == g.user["id"]),
    )


@app.route("/logout", methods=["POST"])
def logout():
    verify_csrf()
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("login"))


init_db()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5002))
    app.run(host="127.0.0.1", port=port, debug=False, request_handler=QuietWSGIRequestHandler)
