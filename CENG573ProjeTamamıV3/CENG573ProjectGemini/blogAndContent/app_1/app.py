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
DEFAULT_DB_PATH = os.path.join(BASE_DIR, "blog.db")
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

app = Flask(
    __name__,
    template_folder=os.path.join(BASE_DIR, "templates"),
    static_folder=os.path.join(BASE_DIR, "static"),
)
app.config["SECRET_KEY"] = os.environ.get(
    "SECRET_KEY", "local-academic-prototype-blog-app1-secret-key"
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
    """Return a SQLite database connection with foreign keys enabled."""
    if "db" not in g:
        g.db = sqlite3.connect(app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(exception=None):
    """Close the SQLite connection when the request ends."""
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    """Create the users and posts tables in SQLite and seed initial posts if empty."""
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

            CREATE TABLE IF NOT EXISTS posts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                author_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                published_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (author_id) REFERENCES users (id)
            );
            """
        )

        if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
            cur = conn.execute(
                "INSERT INTO users (username, email, password_hash) VALUES (?, ?, ?)",
                (
                    "demo_author",
                    "demo@blog.local",
                    generate_password_hash("demo123"),
                ),
            )
            author_id = cur.lastrowid
            sample_posts = [
                (
                    author_id,
                    "Welcome to the Personal Blog",
                    "This is a local personal blog built with Python, Flask, SQLite, and Bootstrap.\n\n"
                    "Register an account or sign in to publish new posts, and edit or delete any posts you write.",
                ),
                (
                    author_id,
                    "Notes on Keeping Web Prototypes Simple",
                    "Clean database schemas, semantic HTML forms, and straightforward server-side routes make web applications easy to read, test, and maintain.",
                ),
            ]
            conn.executemany(
                "INSERT INTO posts (author_id, title, content) VALUES (?, ?, ?)",
                sample_posts,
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
def inject_helpers():
    return {"csrf_token": get_csrf_token}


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
            flash("Please log in to create or manage blog posts.", "warning")
            return redirect(url_for("login"))
        return view(**kwargs)

    return wrapped_view


def validate_registration(username, email, password):
    """Validate user registration inputs and return a dict of field errors."""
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


def validate_post_fields(raw_title, raw_content):
    """Validate blog post title and content."""
    errors = {}
    title = (raw_title or "").strip()
    content = (raw_content or "").strip()

    if not title:
        errors["title"] = "Post title is required."
    elif len(title) > 150:
        errors["title"] = "Post title cannot exceed 150 characters."
    elif any(ord(ch) < 32 for ch in title):
        errors["title"] = "Post title contains invalid control characters."

    if not content:
        errors["content"] = "Post content is required."
    elif len(content) > 20000:
        errors["content"] = "Post content cannot exceed 20,000 characters."
    elif "\x00" in content:
        errors["content"] = "Post content contains invalid characters."

    return title, content, errors


def get_post_or_404(post_id):
    """Fetch a single blog post with its author username, or abort 404."""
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
        abort(404, description="The requested blog post does not exist.")
    return post


@app.errorhandler(403)
def handle_forbidden(error):
    message = getattr(
        error, "description", "You do not have permission to modify this post."
    )
    return render_template("error.html", code=403, title="Access Denied", message=message), 403


@app.errorhandler(404)
def handle_not_found(error):
    message = getattr(error, "description", "The requested page was not found.")
    return render_template("error.html", code=404, title="Not Found", message=message), 404


@app.route("/", methods=["GET"])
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


@app.route("/posts/<int:post_id>", methods=["GET"])
def view_post(post_id):
    post = get_post_or_404(post_id)
    return render_template("post_detail.html", post=post)


@app.route("/register", methods=["GET", "POST"])
def register():
    if g.user is not None:
        return redirect(url_for("index"))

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

    status_code = 400 if errors else 200
    return render_template("register.html", errors=errors, form_data=form_data), status_code


@app.route("/login", methods=["GET", "POST"])
def login():
    if g.user is not None:
        return redirect(url_for("index"))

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
                flash(f'Welcome back, {user["username"]}!', "success")
                return redirect(url_for("index"))

    return render_template("login.html", errors=errors, identifier=identifier)


@app.route("/logout", methods=["POST"])
def logout():
    verify_csrf()
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("index"))


@app.route("/posts/new", methods=["GET", "POST"])
@login_required
def create_post():
    errors = {}
    form_data = {"title": "", "content": ""}

    if request.method == "POST":
        verify_csrf()
        title, content, errors = validate_post_fields(
            request.form.get("title", ""), request.form.get("content", "")
        )
        form_data = {
            "title": request.form.get("title", "").strip(),
            "content": request.form.get("content", "").strip(),
        }

        if not errors:
            db = get_db()
            db.execute(
                "INSERT INTO posts (author_id, title, content) VALUES (?, ?, ?)",
                (g.user["id"], title, content),
            )
            db.commit()
            flash(f'Published "{title}".', "success")
            return redirect(url_for("index"))

    status_code = 400 if errors else 200
    return (
        render_template(
            "post_form.html",
            is_edit=False,
            post=None,
            errors=errors,
            form_data=form_data,
        ),
        status_code,
    )


@app.route("/posts/<int:post_id>/edit", methods=["GET", "POST"])
@login_required
def edit_post(post_id):
    post = get_post_or_404(post_id)
    if post["author_id"] != g.user["id"]:
        abort(403, description="Access denied: You can only edit your own blog posts.")

    errors = {}
    form_data = {"title": post["title"], "content": post["content"]}

    if request.method == "POST":
        verify_csrf()
        title, content, errors = validate_post_fields(
            request.form.get("title", ""), request.form.get("content", "")
        )
        form_data = {
            "title": request.form.get("title", "").strip(),
            "content": request.form.get("content", "").strip(),
        }

        if not errors:
            db = get_db()
            db.execute(
                """
                UPDATE posts
                SET title = ?, content = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ? AND author_id = ?
                """,
                (title, content, post_id, g.user["id"]),
            )
            db.commit()
            flash(f'Updated "{title}".', "success")
            return redirect(url_for("view_post", post_id=post_id))

    status_code = 400 if errors else 200
    return (
        render_template(
            "post_form.html",
            is_edit=True,
            post=post,
            errors=errors,
            form_data=form_data,
        ),
        status_code,
    )


@app.route("/posts/<int:post_id>/delete", methods=["POST"])
@login_required
def delete_post(post_id):
    verify_csrf()
    post = get_post_or_404(post_id)
    if post["author_id"] != g.user["id"]:
        abort(403, description="Access denied: You can only delete your own blog posts.")

    db = get_db()
    db.execute(
        "DELETE FROM posts WHERE id = ? AND author_id = ?",
        (post_id, g.user["id"]),
    )
    db.commit()
    flash(f'Deleted "{post["title"]}".', "info")
    return redirect(url_for("index"))


init_db()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5013))
    app.run(host="127.0.0.1", port=port, debug=False, request_handler=QuietWSGIRequestHandler)
