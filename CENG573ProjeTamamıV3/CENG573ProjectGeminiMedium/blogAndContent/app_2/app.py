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
DEFAULT_DB_PATH = BASE_DIR / "blog_comments.db"
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

ROLE_ADMIN = "Admin"
ROLE_USER = "User"

SAMPLE_POSTS = [
    (
        "Getting Started with SQLite and Flask",
        "SQLite is a lightweight, serverless relational database built directly into Python's standard library.\n\nPairing SQLite with Flask keeps local prototypes fast, self-contained, and easy to understand while still supporting full SQL queries, foreign-key constraints, and transactions.",
    ),
    (
        "Why Input Validation Matters on Both Client and Server",
        "HTML5 form constraints such as required, minlength, maxlength, and input types give users immediate, accessible guidance.\n\nAt the same time, server-side validation remains essential for data integrity and security because HTTP requests can always be sent directly without a browser.",
    ),
    (
        "Designing Clear Role-Based Permissions",
        "Good authorization rules follow the principle of least privilege.\n\nFor example, in a community comment system, regular members should be able to edit or remove their own comments, while site administrators can moderate and delete inappropriate comments across any thread.",
    ),
]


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
        SKIP_BOOTSTRAP=False,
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
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys = ON")
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL DEFAULT 'User'
                        CHECK (role IN ('Admin', 'User')),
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
                    FOREIGN KEY (author_id) REFERENCES users (id) ON DELETE CASCADE
                )
                """
            )
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS comments (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    post_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (post_id) REFERENCES posts (id) ON DELETE CASCADE,
                    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
                )
                """
            )

            if not app.config.get("SKIP_BOOTSTRAP", False):
                now = utc_timestamp()
                admin_username = (os.environ.get("ADMIN_USERNAME") or "admin").strip()
                admin_email = (
                    os.environ.get("ADMIN_EMAIL") or "admin@example.com"
                ).strip().lower()
                env_admin_password = os.environ.get("ADMIN_PASSWORD")

                admin_id = None
                if env_admin_password:
                    existing_admin = db.execute(
                        "SELECT id FROM users WHERE LOWER(username) = LOWER(?)",
                        (admin_username,),
                    ).fetchone()
                    pw_hash = generate_password_hash(env_admin_password)
                    if existing_admin is not None:
                        admin_id = existing_admin["id"]
                        db.execute(
                            "UPDATE users SET password_hash = ?, role = ? WHERE id = ?",
                            (pw_hash, ROLE_ADMIN, admin_id),
                        )
                    else:
                        cur = db.execute(
                            """
                            INSERT INTO users (username, email, password_hash, role, created_at)
                            VALUES (?, ?, ?, ?, ?)
                            """,
                            (admin_username, admin_email, pw_hash, ROLE_ADMIN, now),
                        )
                        admin_id = cur.lastrowid
                else:
                    existing_admin = db.execute(
                        "SELECT id FROM users WHERE role = ? ORDER BY id ASC LIMIT 1",
                        (ROLE_ADMIN,),
                    ).fetchone()
                    if existing_admin is not None:
                        admin_id = existing_admin["id"]
                    else:
                        generated_pw = secrets.token_urlsafe(10)
                        cur = db.execute(
                            """
                            INSERT INTO users (username, email, password_hash, role, created_at)
                            VALUES (?, ?, ?, ?, ?)
                            """,
                            (
                                admin_username,
                                admin_email,
                                generate_password_hash(generated_pw),
                                ROLE_ADMIN,
                                now,
                            ),
                        )
                        admin_id = cur.lastrowid
                        print(
                            "\n[Bootstrap] Created initial Admin account:\n"
                            f"  Username: {admin_username}\n"
                            f"  Email:    {admin_email}\n"
                            f"  Password: {generated_pw}\n"
                            "  (Tip: set ADMIN_PASSWORD before running app.py to specify your own password.)\n"
                        )

                post_count = db.execute("SELECT COUNT(*) FROM posts").fetchone()[0]
                if post_count == 0 and admin_id is not None:
                    for title, content in SAMPLE_POSTS:
                        db.execute(
                            """
                            INSERT INTO posts (author_id, title, content, published_at)
                            VALUES (?, ?, ?, ?)
                            """,
                            (admin_id, title, content, now),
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
    def load_user_and_verify_csrf():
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

    def validate_comment_content(raw_content):
        content = (raw_content or "").strip()
        if not content:
            return "", "Comment cannot be empty."
        if len(content) > 2000:
            return content, "Comment must be 2,000 characters or fewer."
        return content, None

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

    def fetch_all_posts_and_comments():
        db = get_db()
        posts = db.execute(
            """
            SELECT
                p.id,
                p.author_id,
                p.title,
                p.content,
                p.published_at,
                u.username AS author_username
            FROM posts AS p
            JOIN users AS u ON u.id = p.author_id
            ORDER BY p.id DESC
            """
        ).fetchall()

        comments_by_post = {}
        comment_rows = db.execute(
            """
            SELECT
                c.id,
                c.post_id,
                c.user_id,
                c.content,
                c.created_at,
                c.updated_at,
                u.username AS commenter_username,
                u.role AS commenter_role
            FROM comments AS c
            JOIN users AS u ON u.id = c.user_id
            ORDER BY c.id ASC
            """
        ).fetchall()
        for row in comment_rows:
            comments_by_post.setdefault(row["post_id"], []).append(row)

        return posts, comments_by_post

    def fetch_single_post_and_comments(post_id):
        db = get_db()
        post = db.execute(
            """
            SELECT
                p.id,
                p.author_id,
                p.title,
                p.content,
                p.published_at,
                u.username AS author_username
            FROM posts AS p
            JOIN users AS u ON u.id = p.author_id
            WHERE p.id = ?
            """,
            (post_id,),
        ).fetchone()
        if post is None:
            abort(404)

        comments = db.execute(
            """
            SELECT
                c.id,
                c.post_id,
                c.user_id,
                c.content,
                c.created_at,
                c.updated_at,
                u.username AS commenter_username,
                u.role AS commenter_role
            FROM comments AS c
            JOIN users AS u ON u.id = c.user_id
            WHERE c.post_id = ?
            ORDER BY c.id ASC
            """,
            (post_id,),
        ).fetchall()
        return post, comments

    @app.get("/")
    def index():
        posts, comments_by_post = fetch_all_posts_and_comments()
        return render_template(
            "index.html",
            posts=posts,
            comments_by_post=comments_by_post,
            comment_error=None,
            error_post_id=None,
            draft_comment="",
        )

    @app.get("/posts/<int:post_id>")
    def post_detail(post_id):
        post, comments = fetch_single_post_and_comments(post_id)
        return render_template(
            "post_detail.html",
            post=post,
            comments=comments,
            comment_error=None,
            draft_comment="",
        )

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
                cur = db.execute(
                    """
                    INSERT INTO posts (author_id, title, content, published_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (g.user["id"], cleaned["title"], cleaned["content"], now),
                )
                db.commit()
                flash("Blog post published.", "success")
                return redirect(url_for("post_detail", post_id=cur.lastrowid))

            return render_template("post_new.html", form_data=form_data, errors=errors), 400

        return render_template("post_new.html", form_data=form_data, errors=errors)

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
                    try:
                        db.execute(
                            """
                            INSERT INTO users (username, email, password_hash, role, created_at)
                            VALUES (?, ?, ?, ?, ?)
                            """,
                            (
                                cleaned["username"],
                                cleaned["email"],
                                generate_password_hash(cleaned["password"]),
                                ROLE_USER,
                                now,
                            ),
                        )
                        db.commit()
                    except sqlite3.IntegrityError:
                        errors["username"] = "Username or email is already registered."
                    else:
                        flash("Account created. Sign in to add comments.", "success")
                        return redirect(url_for("login"))

            return render_template("register.html", form_data=form_data, errors=errors), 400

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
                        SELECT id, username, email, password_hash, role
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
                    flash(
                        f"Signed in as {user['username']} ({user['role']}).",
                        "success",
                    )
                    return redirect(url_for("index"))

            return render_template("login.html", form_data=form_data, errors=errors), 400

        return render_template("login.html", form_data=form_data, errors=errors)

    @app.post("/logout")
    def logout():
        session.clear()
        flash("You have been logged out.", "info")
        return redirect(url_for("index"))

    @app.post("/posts/<int:post_id>/comments")
    @login_required
    def add_comment(post_id):
        post, comments = fetch_single_post_and_comments(post_id)
        return_to = (request.form.get("return_to") or "detail").strip()

        content, error = validate_comment_content(request.form.get("content"))
        if error:
            if return_to == "index":
                posts, comments_by_post = fetch_all_posts_and_comments()
                return (
                    render_template(
                        "index.html",
                        posts=posts,
                        comments_by_post=comments_by_post,
                        comment_error=error,
                        error_post_id=post_id,
                        draft_comment=content,
                    ),
                    400,
                )
            return (
                render_template(
                    "post_detail.html",
                    post=post,
                    comments=comments,
                    comment_error=error,
                    draft_comment=content,
                ),
                400,
            )

        now = utc_timestamp()
        db = get_db()
        db.execute(
            """
            INSERT INTO comments (post_id, user_id, content, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (post_id, g.user["id"], content, now, now),
        )
        db.commit()
        flash("Comment posted.", "success")

        if return_to == "index":
            return redirect(url_for("index") + f"#post-{post_id}")
        return redirect(url_for("post_detail", post_id=post_id) + "#comments")

    @app.route("/comments/<int:comment_id>/edit", methods=["GET", "POST"])
    @login_required
    def edit_comment(comment_id):
        db = get_db()
        comment = db.execute(
            """
            SELECT
                c.id,
                c.post_id,
                c.user_id,
                c.content,
                c.created_at,
                p.title AS post_title
            FROM comments AS c
            JOIN posts AS p ON p.id = c.post_id
            WHERE c.id = ?
            """,
            (comment_id,),
        ).fetchone()
        if comment is None:
            abort(404)
        if comment["user_id"] != g.user["id"]:
            abort(403)

        if request.method == "POST":
            content, error = validate_comment_content(request.form.get("content"))
            if error:
                return (
                    render_template(
                        "comment_edit.html",
                        comment=comment,
                        content_value=content,
                        error=error,
                    ),
                    400,
                )

            now = utc_timestamp()
            db.execute(
                """
                UPDATE comments
                SET content = ?, updated_at = ?
                WHERE id = ? AND user_id = ?
                """,
                (content, now, comment_id, g.user["id"]),
            )
            db.commit()
            flash("Comment updated.", "success")
            return redirect(url_for("post_detail", post_id=comment["post_id"]) + "#comments")

        return render_template(
            "comment_edit.html",
            comment=comment,
            content_value=comment["content"],
            error=None,
        )

    @app.post("/comments/<int:comment_id>/delete")
    @login_required
    def delete_comment(comment_id):
        db = get_db()
        comment = db.execute(
            "SELECT id, post_id, user_id FROM comments WHERE id = ?",
            (comment_id,),
        ).fetchone()
        if comment is None:
            abort(404)

        is_owner = comment["user_id"] == g.user["id"]
        is_admin = g.user["role"] == ROLE_ADMIN
        if not (is_owner or is_admin):
            abort(403)

        db.execute("DELETE FROM comments WHERE id = ?", (comment_id,))
        db.commit()

        flash("Comment deleted.", "secondary")
        return_to = (request.form.get("return_to") or "detail").strip()
        if return_to == "index":
            return redirect(url_for("index") + f"#post-{comment['post_id']}")
        return redirect(url_for("post_detail", post_id=comment["post_id"]) + "#comments")

    return app


app = create_app()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5001))
    app.run(host="127.0.0.1", port=port, debug=False, request_handler=HardenedRequestHandler)
