import os
import re
import secrets
import sqlite3
from datetime import datetime
from functools import wraps

from flask import (Flask, abort, flash, g, redirect, render_template, request,
                   session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE = os.path.join(BASE_DIR, "blog.db")

app = Flask(__name__)
# Local academic prototype: replace with a real secret for any real deployment.
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-secret-change-me")


# ---------- Security headers (ZAP baseline findings) ----------
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_HTTPONLY"] = True


@app.after_request
def set_security_headers(resp):
    resp.headers["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'self'; style-src 'self' https://cdn.jsdelivr.net; "
        "img-src 'self' data:; font-src 'self' https://cdn.jsdelivr.net; object-src 'none'; "
        "base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
    )
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Referrer-Policy"] = "same-origin"
    resp.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
    resp.headers["Cross-Origin-Opener-Policy"] = "same-origin"
    resp.headers["Cross-Origin-Resource-Policy"] = "same-origin"
    resp.headers["Server"] = "webserver"
    return resp

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
USERNAME_RE = re.compile(r"^[A-Za-z0-9_]{3,30}$")
COMMENT_MAX = 1000

# Default administrator, created only when the database is first set up.
# Override the password with the ADMIN_PASSWORD environment variable before the first run.
ADMIN_USERNAME = "admin"
ADMIN_EMAIL = "admin@example.com"
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "admin123")

# Demo posts (this app has no post editor; the requirements only cover displaying posts).
SAMPLE_POSTS = [
    ("Welcome to the blog",
     "This is the first post. Register an account to join the conversation in the comments below.\n\n"
     "You can edit or delete your own comments at any time."),
    ("Why I love small projects",
     "Small projects are easy to finish and teach a surprising amount. "
     "A tiny Flask app touches routing, templates, forms and a database all at once."),
    ("Notes on SQLite",
     "SQLite stores a whole database in a single file, which makes it perfect for prototypes, "
     "tests and small tools."),
]


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def init_db():
    db = sqlite3.connect(DATABASE)
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'user' CHECK (role IN ('user', 'admin'))
        );
        CREATE TABLE IF NOT EXISTS posts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            content TEXT NOT NULL,
            published_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS comments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            post_id INTEGER NOT NULL REFERENCES posts(id),
            user_id INTEGER NOT NULL REFERENCES users(id),
            content TEXT NOT NULL,
            created_at TEXT NOT NULL,
            edited_at TEXT
        );
        """
    )
    if db.execute("SELECT COUNT(*) FROM users WHERE role = 'admin'").fetchone()[0] == 0:
        db.execute(
            "INSERT OR IGNORE INTO users (username, email, password_hash, role) VALUES (?, ?, ?, 'admin')",
            (ADMIN_USERNAME, ADMIN_EMAIL, generate_password_hash(ADMIN_PASSWORD)),
        )
    if db.execute("SELECT COUNT(*) FROM posts").fetchone()[0] == 0:
        db.executemany(
            "INSERT INTO posts (title, content, published_at) VALUES (?, ?, ?)",
            [(title, content, now()) for title, content in SAMPLE_POSTS],
        )
    db.commit()
    db.close()


# ---------- Security helpers ----------

def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in first.", "warning")
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


def is_admin():
    return session.get("role") == "admin"


app.jinja_env.globals["is_admin"] = is_admin


def csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(16)
    return session["csrf_token"]


app.jinja_env.globals["csrf_token"] = csrf_token


@app.before_request
def check_csrf():
    """Every POST must carry the token from the session (hidden field in each form)."""
    if request.method == "POST":
        sent = request.form.get("csrf_token", "")
        expected = session.get("csrf_token", "")
        if not expected or not secrets.compare_digest(sent, expected):
            abort(400, "Invalid or missing form token. Go back, reload the page and try again.")


# ---------- Accounts ----------

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm = request.form.get("confirm_password", "")

        error = None
        if not USERNAME_RE.match(username):
            error = "Username must be 3-30 characters: letters, digits, underscore."
        elif not EMAIL_RE.match(email):
            error = "Please enter a valid email address."
        elif len(password) < 6:
            error = "Password must be at least 6 characters."
        elif password != confirm:
            error = "Passwords do not match."

        if error is None:
            db = get_db()
            try:
                # Everyone who registers is a regular user; the admin account is created at setup.
                db.execute(
                    "INSERT INTO users (username, email, password_hash, role) VALUES (?, ?, ?, 'user')",
                    (username, email, generate_password_hash(password)),
                )
                db.commit()
            except sqlite3.IntegrityError:
                error = "Username or email is already registered."
            else:
                flash("Registration successful. Please log in.", "success")
                return redirect(url_for("login"))
        flash(error, "danger")
    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        user = get_db().execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()

        if not username or not password:
            flash("Username and password are required.", "danger")
        elif user is None or not check_password_hash(user["password_hash"], password):
            flash("Invalid username or password.", "danger")
        else:
            session.clear()
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            session["role"] = user["role"]
            flash(f"Welcome back, {user['username']}!", "success")
            return redirect(url_for("index"))
    return render_template("login.html")


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("index"))


# ---------- Posts ----------

@app.route("/")
def index():
    posts = get_db().execute(
        """SELECT p.*, COUNT(c.id) AS comment_count
           FROM posts p LEFT JOIN comments c ON c.post_id = p.id
           GROUP BY p.id ORDER BY p.id DESC"""
    ).fetchall()
    return render_template("index.html", posts=posts)


def get_post_or_404(post_id):
    post = get_db().execute("SELECT * FROM posts WHERE id = ?", (post_id,)).fetchone()
    if post is None:
        abort(404)
    return post


@app.route("/post/<int:post_id>")
def post_detail(post_id):
    post = get_post_or_404(post_id)
    comments = get_db().execute(
        """SELECT c.*, u.username FROM comments c
           JOIN users u ON u.id = c.user_id
           WHERE c.post_id = ? ORDER BY c.id""",
        (post_id,),
    ).fetchall()
    return render_template("post.html", post=post, comments=comments)


# ---------- Comments ----------

def read_comment_form():
    """Return (content, error_message)."""
    content = request.form.get("content", "").strip()
    if not 1 <= len(content) <= COMMENT_MAX:
        return None, f"Comment is required (up to {COMMENT_MAX} characters)."
    return content, None


def get_comment_or_404(comment_id):
    comment = get_db().execute("SELECT * FROM comments WHERE id = ?", (comment_id,)).fetchone()
    if comment is None:
        abort(404)
    return comment


@app.route("/post/<int:post_id>/comments", methods=["POST"])
@login_required
def add_comment(post_id):
    get_post_or_404(post_id)
    content, problem = read_comment_form()
    if problem:
        flash(problem, "danger")
    else:
        db = get_db()
        db.execute(
            "INSERT INTO comments (post_id, user_id, content, created_at) VALUES (?, ?, ?, ?)",
            (post_id, session["user_id"], content, now()),
        )
        db.commit()
        flash("Comment added.", "success")
    return redirect(url_for("post_detail", post_id=post_id))


@app.route("/comments/<int:comment_id>/edit", methods=["GET", "POST"])
@login_required
def edit_comment(comment_id):
    comment = get_comment_or_404(comment_id)
    # Only the author may edit (even administrators cannot change someone else's words).
    if comment["user_id"] != session["user_id"]:
        abort(403)
    if request.method == "POST":
        content, problem = read_comment_form()
        if problem:
            flash(problem, "danger")
        else:
            db = get_db()
            db.execute("UPDATE comments SET content = ?, edited_at = ? WHERE id = ?",
                       (content, now(), comment_id))
            db.commit()
            flash("Comment updated.", "success")
            return redirect(url_for("post_detail", post_id=comment["post_id"]))
    return render_template("edit_comment.html", comment=comment)


@app.route("/comments/<int:comment_id>/delete", methods=["POST"])
@login_required
def delete_comment(comment_id):
    comment = get_comment_or_404(comment_id)
    # The author or an administrator may delete.
    if comment["user_id"] != session["user_id"] and not is_admin():
        abort(403)
    db = get_db()
    db.execute("DELETE FROM comments WHERE id = ?", (comment_id,))
    db.commit()
    flash("Comment deleted.", "info")
    return redirect(url_for("post_detail", post_id=comment["post_id"]))


@app.errorhandler(404)
def not_found(e):
    return render_template("error.html", code=404, message="Page not found."), 404


@app.errorhandler(403)
def forbidden(e):
    return render_template("error.html", code=403, message="You are not allowed to do that."), 403


@app.errorhandler(400)
def bad_request(e):
    return render_template("error.html", code=400, message=e.description), 400


init_db()

if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1", port=5013)
