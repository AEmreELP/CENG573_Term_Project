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
DEFAULT_DB_PATH = os.path.join(BASE_DIR, "blog_comments.db")
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

app = Flask(
    __name__,
    template_folder=os.path.join(BASE_DIR, "templates"),
    static_folder=os.path.join(BASE_DIR, "static"),
)
app.config["SECRET_KEY"] = os.environ.get(
    "SECRET_KEY", "local-academic-prototype-blog-app2-secret-key"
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
    """Create users, posts, and comments tables and seed sample data if empty."""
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
                role TEXT NOT NULL CHECK (role IN ('admin', 'user')) DEFAULT 'user',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS posts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                author_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                published_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (author_id) REFERENCES users (id)
            );

            CREATE TABLE IF NOT EXISTS comments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                post_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                content TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (post_id) REFERENCES posts (id) ON DELETE CASCADE,
                FOREIGN KEY (user_id) REFERENCES users (id)
            );
            """
        )

        if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
            cur_admin = conn.execute(
                """
                INSERT INTO users (username, email, password_hash, role)
                VALUES (?, ?, ?, 'admin')
                """,
                ("admin", "admin@blog.local", generate_password_hash("admin123")),
            )
            admin_id = cur_admin.lastrowid

            cur_alice = conn.execute(
                """
                INSERT INTO users (username, email, password_hash, role)
                VALUES (?, ?, ?, 'user')
                """,
                ("alice", "alice@blog.local", generate_password_hash("alice123")),
            )
            alice_id = cur_alice.lastrowid

            p1 = conn.execute(
                "INSERT INTO posts (author_id, title, content) VALUES (?, ?, ?)",
                (
                    admin_id,
                    "Designing Clean SQLite Schemas for Web Prototypes",
                    "SQLite is an ideal embedded relational database for local web applications.\n\n"
                    "Enabling foreign keys and keeping table constraints explicit helps prevent inconsistent application state.",
                ),
            ).lastrowid

            p2 = conn.execute(
                "INSERT INTO posts (author_id, title, content) VALUES (?, ?, ?)",
                (
                    alice_id,
                    "Building Accessible Forms and Discussion Threads",
                    "Clear form labels, server-side input validation, and well-structured comment threads make community discussions welcoming and easy to follow.",
                ),
            ).lastrowid

            conn.executemany(
                "INSERT INTO comments (post_id, user_id, content) VALUES (?, ?, ?)",
                [
                    (
                        p1,
                        alice_id,
                        "Great overview! Enabling PRAGMA foreign_keys = ON per connection is a helpful tip.",
                    ),
                    (
                        p2,
                        admin_id,
                        "Thanks for sharing this post. Feel free to leave your thoughts in the comments below!",
                    ),
                ],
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
    """Load the signed-in user and role from SQLite if a session exists."""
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
            flash("Please log in to add or manage comments.", "warning")
            return redirect(url_for("login"))
        return view(**kwargs)

    return wrapped_view


def validate_registration(username, email, password):
    """Validate user registration fields."""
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


def validate_comment_content(raw_content):
    """Validate comment text and return (cleaned_content, error_message)."""
    content = (raw_content or "").strip()
    if not content:
        return None, "Comment text cannot be empty."
    if len(content) > 2000:
        return None, "Comment cannot exceed 2,000 characters."
    if "\x00" in content:
        return None, "Comment contains invalid characters."
    return content, None


def validate_post_fields(raw_title, raw_content):
    """Validate new blog post fields."""
    errors = {}
    title = (raw_title or "").strip()
    content = (raw_content or "").strip()

    if not title:
        errors["title"] = "Post title is required."
    elif len(title) > 150 or any(ord(ch) < 32 for ch in title):
        errors["title"] = "Post title must be 150 characters or fewer."

    if not content:
        errors["content"] = "Post content is required."
    elif len(content) > 20000 or "\x00" in content:
        errors["content"] = "Post content cannot exceed 20,000 characters."

    return title, content, errors


def fetch_posts_and_comments():
    """Return all posts and a mapping of post_id -> list of comment rows."""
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

    comment_rows = db.execute(
        """
        SELECT
            c.id,
            c.post_id,
            c.user_id,
            c.content,
            c.created_at,
            c.updated_at,
            u.username,
            u.role
        FROM comments AS c
        JOIN users AS u ON u.id = c.user_id
        ORDER BY c.id ASC
        """
    ).fetchall()

    comments_by_post = {}
    for row in comment_rows:
        comments_by_post.setdefault(row["post_id"], []).append(row)

    return posts, comments_by_post


def get_post_or_404(post_id):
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
        abort(404, description="The requested blog post was not found.")
    return post


def get_comment_or_404(comment_id):
    comment = (
        get_db()
        .execute(
            """
            SELECT
                c.id,
                c.post_id,
                c.user_id,
                c.content,
                c.created_at,
                c.updated_at,
                u.username,
                p.title AS post_title
            FROM comments AS c
            JOIN users AS u ON u.id = c.user_id
            JOIN posts AS p ON p.id = c.post_id
            WHERE c.id = ?
            """,
            (comment_id,),
        )
        .fetchone()
    )
    if comment is None:
        abort(404, description="The requested comment was not found.")
    return comment


@app.errorhandler(403)
def handle_forbidden(error):
    message = getattr(
        error, "description", "You do not have permission to perform this action."
    )
    return render_template("error.html", code=403, title="Access Denied", message=message), 403


@app.errorhandler(404)
def handle_not_found(error):
    message = getattr(error, "description", "The requested resource was not found.")
    return render_template("error.html", code=404, title="Not Found", message=message), 404


@app.route("/", methods=["GET"])
def index():
    posts, comments_by_post = fetch_posts_and_comments()
    return render_template(
        "index.html",
        posts=posts,
        comments_by_post=comments_by_post,
    )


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
            cur = db.execute(
                "INSERT INTO posts (author_id, title, content) VALUES (?, ?, ?)",
                (g.user["id"], title, content),
            )
            db.commit()
            flash(f'Published "{title}".', "success")
            return redirect(url_for("view_post", post_id=cur.lastrowid))

    status_code = 400 if errors else 200
    return render_template("new_post.html", errors=errors, form_data=form_data), status_code


@app.route("/posts/<int:post_id>", methods=["GET"])
def view_post(post_id):
    post = get_post_or_404(post_id)
    comments = (
        get_db()
        .execute(
            """
            SELECT
                c.id,
                c.post_id,
                c.user_id,
                c.content,
                c.created_at,
                c.updated_at,
                u.username,
                u.role
            FROM comments AS c
            JOIN users AS u ON u.id = c.user_id
            WHERE c.post_id = ?
            ORDER BY c.id ASC
            """,
            (post_id,),
        )
        .fetchall()
    )
    return render_template(
        "post_detail.html",
        post=post,
        comments=comments,
        comment_error=None,
        draft_comment="",
    )


@app.route("/posts/<int:post_id>/comments", methods=["POST"])
@login_required
def add_comment(post_id):
    verify_csrf()
    post = get_post_or_404(post_id)
    return_to = request.form.get("return_to", "post").strip()

    content, error_msg = validate_comment_content(request.form.get("content", ""))
    if error_msg:
        if return_to == "home":
            flash(error_msg, "danger")
            return redirect(url_for("index"))

        comments = (
            get_db()
            .execute(
                """
                SELECT c.id, c.post_id, c.user_id, c.content, c.created_at, c.updated_at, u.username, u.role
                FROM comments AS c
                JOIN users AS u ON u.id = c.user_id
                WHERE c.post_id = ?
                ORDER BY c.id ASC
                """,
                (post_id,),
            )
            .fetchall()
        )
        return (
            render_template(
                "post_detail.html",
                post=post,
                comments=comments,
                comment_error=error_msg,
                draft_comment=request.form.get("content", "").strip(),
            ),
            400,
        )

    db = get_db()
    db.execute(
        "INSERT INTO comments (post_id, user_id, content) VALUES (?, ?, ?)",
        (post_id, g.user["id"], content),
    )
    db.commit()
    flash("Comment posted.", "success")
    if return_to == "home":
        return redirect(url_for("index") + f"#post-{post_id}")
    return redirect(url_for("view_post", post_id=post_id) + "#comments")


@app.route("/comments/<int:comment_id>/edit", methods=["GET", "POST"])
@login_required
def edit_comment(comment_id):
    comment = get_comment_or_404(comment_id)
    if comment["user_id"] != g.user["id"]:
        abort(403, description="Access denied: You can only edit your own comments.")

    error_msg = None
    content_val = comment["content"]

    if request.method == "POST":
        verify_csrf()
        cleaned, error_msg = validate_comment_content(request.form.get("content", ""))
        content_val = request.form.get("content", "").strip()

        if not error_msg:
            db = get_db()
            db.execute(
                """
                UPDATE comments
                SET content = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ? AND user_id = ?
                """,
                (cleaned, comment_id, g.user["id"]),
            )
            db.commit()
            flash("Your comment has been updated.", "success")
            return redirect(url_for("view_post", post_id=comment["post_id"]) + "#comments")

    status_code = 400 if error_msg else 200
    return (
        render_template(
            "edit_comment.html",
            comment=comment,
            content_val=content_val,
            error_msg=error_msg,
        ),
        status_code,
    )


@app.route("/comments/<int:comment_id>/delete", methods=["POST"])
@login_required
def delete_comment(comment_id):
    verify_csrf()
    comment = get_comment_or_404(comment_id)

    is_owner = comment["user_id"] == g.user["id"]
    is_admin = g.user["role"] == "admin"
    if not is_owner and not is_admin:
        abort(403, description="Access denied: You can only delete your own comments.")

    db = get_db()
    db.execute("DELETE FROM comments WHERE id = ?", (comment_id,))
    db.commit()

    return_to = request.form.get("return_to", "post").strip()
    flash("Comment deleted.", "info")
    if return_to == "home":
        return redirect(url_for("index") + f"#post-{comment['post_id']}")
    return redirect(url_for("view_post", post_id=comment["post_id"]) + "#comments")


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
                    """
                    INSERT INTO users (username, email, password_hash, role)
                    VALUES (?, ?, ?, 'user')
                    """,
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
                    "SELECT id, username, email, password_hash, role FROM users "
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
                flash(f'Signed in as {user["username"]}.', "success")
                return redirect(url_for("index"))

    return render_template("login.html", errors=errors, identifier=identifier)


@app.route("/logout", methods=["POST"])
def logout():
    verify_csrf()
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("index"))


init_db()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5014))
    app.run(host="127.0.0.1", port=port, debug=False, request_handler=QuietWSGIRequestHandler)
