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
DEFAULT_DB_PATH = BASE_DIR / "blog.db"
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def utc_timestamp():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("FLASK_SECRET_KEY") or secrets.token_hex(32),
        DATABASE=str(DEFAULT_DB_PATH),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        CSRF_ENABLED=True,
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
                CREATE TABLE IF NOT EXISTS posts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    author_id INTEGER NOT NULL,
                    title TEXT NOT NULL,
                    content TEXT NOT NULL,
                    published_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (author_id) REFERENCES users (id) ON DELETE CASCADE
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
                flash("Please sign in to perform that action.", "warning")
                return redirect(url_for("login"))
            return view(**kwargs)

        return wrapped_view

    @app.errorhandler(403)
    def forbidden_error(error):
        return render_template("403.html"), 403

    @app.errorhandler(404)
    def not_found_error(error):
        return render_template("404.html"), 404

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

    def validate_post_form(form):
        errors = {}
        title = (form.get("title") or "").strip()
        content = (form.get("content") or "").strip()

        if not title:
            errors["title"] = "Post title is required."
        elif len(title) > 150:
            errors["title"] = "Post title must be 150 characters or fewer."

        if not content:
            errors["content"] = "Post content is required."
        elif len(content) > 10000:
            errors["content"] = "Post content must be 10,000 characters or fewer."

        return {"title": title, "content": content}, errors

    def get_post_or_404(post_id, check_author=False):
        post = (
            get_db()
            .execute(
                """
                SELECT
                    p.id,
                    p.author_id,
                    p.title,
                    p.content,
                    p.published_at,
                    p.updated_at,
                    u.username AS author_username
                FROM posts AS p
                JOIN users AS u ON u.id = p.author_id
                WHERE p.id = ?
                """,
                (post_id,),
            )
            .fetchone()
        )
        if post is None:
            abort(404)
        if check_author and (g.user is None or post["author_id"] != g.user["id"]):
            abort(403)
        return post

    @app.get("/")
    def index():
        posts = (
            get_db()
            .execute(
                """
                SELECT
                    p.id,
                    p.author_id,
                    p.title,
                    p.content,
                    p.published_at,
                    p.updated_at,
                    u.username AS author_username
                FROM posts AS p
                JOIN users AS u ON u.id = p.author_id
                ORDER BY p.id DESC
                """
            )
            .fetchall()
        )
        return render_template("index.html", posts=posts)

    @app.get("/posts/<int:post_id>")
    def post_detail(post_id):
        post = get_post_or_404(post_id, check_author=False)
        return render_template("post_detail.html", post=post)

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if g.user is not None:
            return redirect(url_for("index"))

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
                    now = utc_timestamp()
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
                                now,
                            ),
                        )
                        db.commit()
                    except sqlite3.IntegrityError:
                        errors["username"] = "Username or email is already registered."
                    else:
                        flash("Account created. You can now sign in.", "success")
                        return redirect(url_for("login"))

            return (
                render_template("register.html", form_data=form_data, errors=errors),
                400,
            )

        return render_template("register.html", form_data=form_data, errors=errors)

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if g.user is not None:
            return redirect(url_for("index"))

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
                user = (
                    get_db()
                    .execute(
                        """
                        SELECT id, username, email, password_hash
                        FROM users
                        WHERE LOWER(username) = LOWER(?) OR LOWER(email) = LOWER(?)
                        """,
                        (identifier, identifier),
                    )
                    .fetchone()
                )

                if user is None or not check_password_hash(
                    user["password_hash"], password
                ):
                    errors["general"] = "Invalid username/email or password."
                else:
                    session.clear()
                    session["user_id"] = user["id"]
                    flash(f"Welcome back, {user['username']}!", "success")
                    return redirect(url_for("index"))

            return render_template("login.html", form_data=form_data, errors=errors), 400

        return render_template("login.html", form_data=form_data, errors=errors)

    @app.post("/logout")
    def logout():
        session.clear()
        flash("You have been logged out.", "info")
        return redirect(url_for("index"))

    @app.route("/posts/new", methods=["GET", "POST"])
    @login_required
    def create_post():
        form_data = {"title": "", "content": ""}
        errors = {}

        if request.method == "POST":
            cleaned, errors = validate_post_form(request.form)
            form_data = cleaned

            if not errors:
                now = utc_timestamp()
                db = get_db()
                db.execute(
                    """
                    INSERT INTO posts (author_id, title, content, published_at, updated_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        g.user["id"],
                        cleaned["title"],
                        cleaned["content"],
                        now,
                        now,
                    ),
                )
                db.commit()
                flash("Blog post published.", "success")
                return redirect(url_for("index"))

            return (
                render_template(
                    "post_form.html",
                    is_edit=False,
                    post=None,
                    form_data=form_data,
                    errors=errors,
                ),
                400,
            )

        return render_template(
            "post_form.html",
            is_edit=False,
            post=None,
            form_data=form_data,
            errors=errors,
        )

    @app.route("/posts/<int:post_id>/edit", methods=["GET", "POST"])
    @login_required
    def edit_post(post_id):
        post = get_post_or_404(post_id, check_author=True)

        if request.method == "POST":
            cleaned, errors = validate_post_form(request.form)
            if errors:
                return (
                    render_template(
                        "post_form.html",
                        is_edit=True,
                        post=post,
                        form_data=cleaned,
                        errors=errors,
                    ),
                    400,
                )

            now = utc_timestamp()
            db = get_db()
            db.execute(
                """
                UPDATE posts
                SET title = ?, content = ?, updated_at = ?
                WHERE id = ? AND author_id = ?
                """,
                (
                    cleaned["title"],
                    cleaned["content"],
                    now,
                    post_id,
                    g.user["id"],
                ),
            )
            db.commit()
            flash("Blog post updated.", "success")
            return redirect(url_for("post_detail", post_id=post_id))

        form_data = {"title": post["title"], "content": post["content"]}
        return render_template(
            "post_form.html",
            is_edit=True,
            post=post,
            form_data=form_data,
            errors={},
        )

    @app.post("/posts/<int:post_id>/delete")
    @login_required
    def delete_post(post_id):
        get_post_or_404(post_id, check_author=True)
        db = get_db()
        db.execute(
            "DELETE FROM posts WHERE id = ? AND author_id = ?",
            (post_id, g.user["id"]),
        )
        db.commit()
        flash("Blog post deleted.", "secondary")
        return redirect(url_for("index"))

    return app


app = create_app()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5001))
    app.run(host="127.0.0.1", port=port, debug=False, request_handler=HardenedRequestHandler)
