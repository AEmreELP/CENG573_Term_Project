import os
import secrets
import re
import sqlite3
import uuid
from datetime import datetime
from functools import wraps

from flask import (Flask, abort, flash, g, redirect, render_template, request,
                   send_from_directory, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE = os.path.join(BASE_DIR, "sharing.db")
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-secret-change-me")
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024  # 10 MB limit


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


# ---------- CSRF protection ----------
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

ALLOWED_EXTENSIONS = {"txt", "pdf", "png", "jpg", "jpeg", "gif", "csv", "doc", "docx", "xls", "xlsx", "zip"}
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
USERNAME_RE = re.compile(r"^[A-Za-z0-9_]{3,30}$")

os.makedirs(UPLOAD_DIR, exist_ok=True)


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = sqlite3.connect(DATABASE)
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS files (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            owner_id INTEGER NOT NULL REFERENCES users(id),
            original_name TEXT NOT NULL,
            stored_name TEXT NOT NULL UNIQUE,
            size INTEGER NOT NULL,
            uploaded_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS shares (
            file_id INTEGER NOT NULL REFERENCES files(id),
            user_id INTEGER NOT NULL REFERENCES users(id),
            shared_at TEXT NOT NULL,
            PRIMARY KEY (file_id, user_id)
        );
        """
    )
    db.commit()
    db.close()


def human_size(num):
    for unit in ("B", "KB", "MB"):
        if num < 1024:
            return f"{num:.0f} {unit}" if unit == "B" else f"{num:.1f} {unit}"
        num /= 1024
    return f"{num:.1f} GB"


app.jinja_env.filters["human_size"] = human_size


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in first.", "warning")
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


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
                db.execute(
                    "INSERT INTO users (username, email, password_hash) VALUES (?, ?, ?)",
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
            return redirect(url_for("index"))
    return render_template("login.html")


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("login"))


# ---------- Files ----------

@app.route("/")
@login_required
def index():
    db = get_db()
    uid = session["user_id"]
    my_files = db.execute(
        "SELECT * FROM files WHERE owner_id = ? ORDER BY id DESC", (uid,)
    ).fetchall()
    # For each of my files, list the usernames it is shared with.
    shared_with = {}
    for row in db.execute(
        """SELECT s.file_id, u.username FROM shares s
           JOIN users u ON u.id = s.user_id
           JOIN files f ON f.id = s.file_id
           WHERE f.owner_id = ? ORDER BY u.username""",
        (uid,),
    ):
        shared_with.setdefault(row["file_id"], []).append(row["username"])
    shared_to_me = db.execute(
        """SELECT f.id, f.original_name, f.size, s.shared_at, u.username AS owner
           FROM shares s
           JOIN files f ON f.id = s.file_id
           JOIN users u ON u.id = f.owner_id
           WHERE s.user_id = ? ORDER BY s.shared_at DESC""",
        (uid,),
    ).fetchall()
    return render_template("index.html", my_files=my_files, shared_with=shared_with,
                           shared_to_me=shared_to_me)


@app.route("/upload", methods=["POST"])
@login_required
def upload():
    file = request.files.get("file")
    if file is None or file.filename == "":
        flash("Please choose a file to upload.", "danger")
        return redirect(url_for("index"))

    original = secure_filename(file.filename)
    ext = original.rsplit(".", 1)[-1].lower() if "." in original else ""
    if not original or ext not in ALLOWED_EXTENSIONS:
        flash("File type not allowed. Allowed: " + ", ".join(sorted(ALLOWED_EXTENSIONS)), "danger")
        return redirect(url_for("index"))

    stored = f"{uuid.uuid4().hex}.{ext}"
    path = os.path.join(UPLOAD_DIR, stored)
    file.save(path)

    db = get_db()
    db.execute(
        "INSERT INTO files (owner_id, original_name, stored_name, size, uploaded_at) VALUES (?, ?, ?, ?, ?)",
        (session["user_id"], original, stored, os.path.getsize(path), now()),
    )
    db.commit()
    flash(f"Uploaded {original}.", "success")
    return redirect(url_for("index"))


@app.route("/share/<int:file_id>", methods=["POST"])
@login_required
def share(file_id):
    db = get_db()
    f = db.execute(
        "SELECT * FROM files WHERE id = ? AND owner_id = ?", (file_id, session["user_id"])
    ).fetchone()
    if f is None:
        abort(404)

    username = request.form.get("username", "").strip()
    target = db.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
    if not username:
        flash("Enter a username to share with.", "danger")
    elif target is None:
        flash(f"No registered user named '{username}'.", "danger")
    elif target["id"] == session["user_id"]:
        flash("You already own this file.", "warning")
    else:
        try:
            db.execute(
                "INSERT INTO shares (file_id, user_id, shared_at) VALUES (?, ?, ?)",
                (file_id, target["id"], now()),
            )
            db.commit()
            flash(f"Shared '{f['original_name']}' with {username}.", "success")
        except sqlite3.IntegrityError:
            flash(f"Already shared with {username}.", "warning")
    return redirect(url_for("index"))


@app.route("/download/<int:file_id>")
@login_required
def download(file_id):
    db = get_db()
    uid = session["user_id"]
    # Allowed only for the owner or a user the file was shared with.
    f = db.execute(
        """SELECT * FROM files WHERE id = ? AND (owner_id = ? OR EXISTS
           (SELECT 1 FROM shares WHERE file_id = files.id AND user_id = ?))""",
        (file_id, uid, uid),
    ).fetchone()
    if f is None or not os.path.exists(os.path.join(UPLOAD_DIR, f["stored_name"])):
        abort(404)
    return send_from_directory(
        UPLOAD_DIR, f["stored_name"], as_attachment=True, download_name=f["original_name"]
    )


@app.errorhandler(404)
def not_found(e):
    return render_template("404.html"), 404


@app.errorhandler(413)
def too_large(e):
    flash("File is too large (max 10 MB).", "danger")
    return redirect(url_for("index"))


init_db()

if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1", port=5004)
