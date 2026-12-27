import hashlib
import hmac
import os
import re
import secrets
import sqlite3
import time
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
RESET_TOKEN_TTL_SECONDS = 30 * 60  # 30 minutes

app = Flask(
    __name__,
    template_folder=os.path.join(BASE_DIR, "templates"),
    static_folder=os.path.join(BASE_DIR, "static"),
)
app.config["SECRET_KEY"] = os.environ.get(
    "SECRET_KEY", "local-academic-prototype-app3-secret-key"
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
    """Create the users and password_reset_tokens tables in SQLite if needed."""
    conn = sqlite3.connect(app.config["DATABASE"])
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE COLLATE NOCASE,
                email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                password_hash TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS password_reset_tokens (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                token_hash TEXT NOT NULL UNIQUE,
                expires_at INTEGER NOT NULL,
                used INTEGER NOT NULL DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users (id)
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


@app.context_processor
def inject_csrf_token():
    return {"csrf_token": get_csrf_token}


@app.before_request
def load_logged_in_user():
    """Load the logged-in user from the session, if present."""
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


def hash_reset_token(raw_token):
    """Return a SHA-256 hex digest of a raw reset token."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def create_password_reset_token(user_id):
    """Invalidate prior unused tokens for user_id and store a new reset token."""
    db = get_db()
    raw_token = secrets.token_urlsafe(24)
    token_hash = hash_reset_token(raw_token)
    expires_at = int(time.time()) + RESET_TOKEN_TTL_SECONDS

    db.execute(
        "UPDATE password_reset_tokens SET used = 1 WHERE user_id = ? AND used = 0",
        (user_id,),
    )
    db.execute(
        "INSERT INTO password_reset_tokens (user_id, token_hash, expires_at) "
        "VALUES (?, ?, ?)",
        (user_id, token_hash, expires_at),
    )
    db.commit()
    return raw_token


def lookup_valid_reset_token(raw_token):
    """Return the token and user record if raw_token is active and unexpired."""
    if not raw_token:
        return None
    token_hash = hash_reset_token(raw_token)
    now = int(time.time())
    return (
        get_db()
        .execute(
            """
            SELECT
                t.id AS token_id,
                t.user_id,
                t.expires_at,
                u.username,
                u.email
            FROM password_reset_tokens AS t
            JOIN users AS u ON u.id = t.user_id
            WHERE t.token_hash = ? AND t.used = 0 AND t.expires_at >= ?
            """,
            (token_hash, now),
        )
        .fetchone()
    )


def validate_registration(username, email, password):
    """Validate registration inputs and return a dict of field errors."""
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


def validate_new_password(password):
    """Validate a new password during password reset."""
    if not password:
        return "New password is required."
    if len(password) < 6:
        return "New password must be at least 6 characters long."
    if len(password) > 128:
        return "New password cannot exceed 128 characters."
    return None


@app.route("/")
def index():
    if g.user is not None:
        return redirect(url_for("welcome"))
    return redirect(url_for("login"))


@app.route("/register", methods=["GET", "POST"])
def register():
    if g.user is not None:
        return redirect(url_for("welcome"))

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
        return redirect(url_for("welcome"))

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
                "SELECT id, username, email, password_hash FROM users "
                "WHERE username = ? OR email = ?",
                (identifier, identifier.lower()),
            ).fetchone()

            if user is None or not check_password_hash(user["password_hash"], password):
                flash("Invalid username/email or password.", "danger")
            else:
                session.clear()
                session["user_id"] = user["id"]
                return redirect(url_for("welcome"))

    return render_template("login.html", errors=errors, identifier=identifier)


@app.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    errors = {}
    email = ""
    demo_reset = None
    unmatched_email = None

    if request.method == "POST":
        verify_csrf()
        email = request.form.get("email", "").strip().lower()

        if not email:
            errors["email"] = "Email address is required."
        elif len(email) > 120 or not EMAIL_PATTERN.match(email):
            errors["email"] = "Please enter a valid email address."

        if not errors:
            user = (
                get_db()
                .execute(
                    "SELECT id, username, email FROM users WHERE email = ?",
                    (email,),
                )
                .fetchone()
            )
            if user is not None:
                raw_token = create_password_reset_token(user["id"])
                reset_url = url_for("reset_password", token=raw_token, _external=True)
                print(
                    f"[LOCAL DEMO RESET] Email: {user['email']} | "
                    f"Token: {raw_token} | Link: {reset_url}",
                    flush=True,
                )
                demo_reset = {
                    "username": user["username"],
                    "email": user["email"],
                    "token": raw_token,
                    "reset_url": url_for("reset_password", token=raw_token),
                    "full_reset_url": reset_url,
                    "expires_minutes": RESET_TOKEN_TTL_SECONDS // 60,
                }
            else:
                unmatched_email = email

    return render_template(
        "forgot_password.html",
        errors=errors,
        email=email,
        demo_reset=demo_reset,
        unmatched_email=unmatched_email,
    )


@app.route("/reset-password", defaults=dict.fromkeys(("token",)), methods=["GET", "POST"])
@app.route("/reset-password/<token>", methods=["GET", "POST"])
def reset_password(token):
    errors = {}
    active_token = (token or request.args.get("token", "")).strip()
    token_record = lookup_valid_reset_token(active_token) if active_token else None
    url_token_invalid = bool(token and token_record is None)

    if request.method == "POST":
        verify_csrf()
        active_token = (token or request.form.get("token", "")).strip()
        new_password = request.form.get("password", "")

        if not active_token:
            errors.setdefault("token", "Password reset token is required.")
        else:
            token_record = lookup_valid_reset_token(active_token)
            if token_record is None:
                errors.setdefault(
                    "token",
                    "This reset token is invalid, expired, or has already been used.",
                )

        pw_error = validate_new_password(new_password)
        if pw_error:
            errors["password"] = pw_error

        if not errors and token_record is not None:
            db = get_db()
            db.execute(
                "UPDATE users SET password_hash = ? WHERE id = ?",
                (generate_password_hash(new_password), token_record["user_id"]),
            )
            db.execute(
                "UPDATE password_reset_tokens SET used = 1 WHERE id = ?",
                (token_record["token_id"],),
            )
            db.commit()
            session.clear()
            flash(
                "Your password has been reset successfully! Please log in with your new password.",
                "success",
            )
            return redirect(url_for("login"))

    return render_template(
        "reset_password.html",
        errors=errors,
        token=active_token,
        from_url=bool(token),
        token_record=token_record,
        url_token_invalid=url_token_invalid,
    )


@app.route("/welcome")
@login_required
def welcome():
    return render_template("welcome.html", user=g.user)


@app.route("/logout", methods=["POST"])
def logout():
    verify_csrf()
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("login"))


init_db()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5003))
    app.run(host="127.0.0.1", port=port, debug=False, request_handler=QuietWSGIRequestHandler)
