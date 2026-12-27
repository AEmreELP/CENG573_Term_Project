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
DATABASE = os.path.join(BASE_DIR, "filemanager.db")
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
FOLDER_RE = re.compile(r"^[A-Za-z0-9 _-]{1,50}$")

os.makedirs(UPLOAD_DIR, exist_ok=True)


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
        CREATE TABLE IF NOT EXISTS folders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            owner_id INTEGER NOT NULL REFERENCES users(id),
            name TEXT NOT NULL,
            UNIQUE (owner_id, name)
        );
        CREATE TABLE IF NOT EXISTS files (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            owner_id INTEGER NOT NULL REFERENCES users(id),
            folder_id INTEGER REFERENCES folders(id),  -- NULL = top level
            name TEXT NOT NULL,
            stored_name TEXT NOT NULL UNIQUE,
            size INTEGER NOT NULL,
            uploaded_at TEXT NOT NULL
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


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in first.", "warning")
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


def get_owned_folder(folder_id):
    """Return the folder if it belongs to the current user, else None."""
    if folder_id is None:
        return None
    return get_db().execute(
        "SELECT * FROM folders WHERE id = ? AND owner_id = ?", (folder_id, session["user_id"])
    ).fetchone()


def get_owned_file(file_id):
    """Return the file if it belongs to the current user, else 404."""
    f = get_db().execute(
        "SELECT * FROM files WHERE id = ? AND owner_id = ?", (file_id, session["user_id"])
    ).fetchone()
    if f is None:
        abort(404)
    return f


def back_to(folder_id):
    return redirect(url_for("dashboard", folder=folder_id) if folder_id else url_for("dashboard"))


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
            return redirect(url_for("dashboard"))
    return render_template("login.html")


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("login"))


# ---------- Dashboard ----------

@app.route("/")
def index():
    return redirect(url_for("dashboard"))


@app.route("/dashboard")
@login_required
def dashboard():
    db = get_db()
    uid = session["user_id"]
    folder_id = request.args.get("folder", type=int)
    current = get_owned_folder(folder_id)
    if folder_id is not None and current is None:
        abort(404)

    folders = db.execute(
        """SELECT f.id, f.name, COUNT(fi.id) AS file_count
           FROM folders f LEFT JOIN files fi ON fi.folder_id = f.id
           WHERE f.owner_id = ? GROUP BY f.id ORDER BY f.name""",
        (uid,),
    ).fetchall()
    if current is None:
        files = db.execute(
            "SELECT * FROM files WHERE owner_id = ? AND folder_id IS NULL ORDER BY name", (uid,)
        ).fetchall()
    else:
        files = db.execute(
            "SELECT * FROM files WHERE owner_id = ? AND folder_id = ? ORDER BY name",
            (uid, current["id"]),
        ).fetchall()
    return render_template("dashboard.html", folders=folders, files=files, current=current)


# ---------- Folders ----------

@app.route("/folders", methods=["POST"])
@login_required
def create_folder():
    name = request.form.get("name", "").strip()
    if not FOLDER_RE.match(name):
        flash("Folder name: 1-50 characters, letters, digits, spaces, _ or -.", "danger")
    else:
        try:
            db = get_db()
            db.execute("INSERT INTO folders (owner_id, name) VALUES (?, ?)", (session["user_id"], name))
            db.commit()
            flash(f"Folder '{name}' created.", "success")
        except sqlite3.IntegrityError:
            flash("You already have a folder with that name.", "danger")
    return redirect(url_for("dashboard"))


# ---------- Files ----------

@app.route("/upload", methods=["POST"])
@login_required
def upload():
    folder_id = request.form.get("folder_id", type=int)
    if folder_id is not None and get_owned_folder(folder_id) is None:
        abort(404)

    file = request.files.get("file")
    if file is None or file.filename == "":
        flash("Please choose a file to upload.", "danger")
        return back_to(folder_id)

    name = secure_filename(file.filename)
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if not name or ext not in ALLOWED_EXTENSIONS:
        flash("File type not allowed. Allowed: " + ", ".join(sorted(ALLOWED_EXTENSIONS)), "danger")
        return back_to(folder_id)

    stored = f"{uuid.uuid4().hex}.{ext}"
    path = os.path.join(UPLOAD_DIR, stored)
    file.save(path)

    db = get_db()
    db.execute(
        "INSERT INTO files (owner_id, folder_id, name, stored_name, size, uploaded_at) VALUES (?, ?, ?, ?, ?, ?)",
        (session["user_id"], folder_id, name, stored, os.path.getsize(path),
         datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
    )
    db.commit()
    flash(f"Uploaded {name}.", "success")
    return back_to(folder_id)


@app.route("/files/<int:file_id>/rename", methods=["POST"])
@login_required
def rename_file(file_id):
    f = get_owned_file(file_id)
    new_name = secure_filename(request.form.get("name", "").strip())
    ext = new_name.rsplit(".", 1)[-1].lower() if "." in new_name else ""
    if not new_name or ext not in ALLOWED_EXTENSIONS:
        flash("Invalid name. It must have an allowed file extension, e.g. notes.txt.", "danger")
    else:
        db = get_db()
        db.execute("UPDATE files SET name = ? WHERE id = ?", (new_name, file_id))
        db.commit()
        flash(f"Renamed to {new_name}.", "success")
    return back_to(f["folder_id"])


@app.route("/files/<int:file_id>/move", methods=["POST"])
@login_required
def move_file(file_id):
    f = get_owned_file(file_id)
    target = request.form.get("folder_id", type=int)  # empty value = top level
    if target is not None and get_owned_folder(target) is None:
        abort(404)
    db = get_db()
    db.execute("UPDATE files SET folder_id = ? WHERE id = ?", (target, file_id))
    db.commit()
    flash(f"Moved '{f['name']}'.", "success")
    return back_to(f["folder_id"])


@app.route("/files/<int:file_id>/delete", methods=["POST"])
@login_required
def delete_file(file_id):
    f = get_owned_file(file_id)
    path = os.path.join(UPLOAD_DIR, f["stored_name"])
    if os.path.exists(path):
        os.remove(path)
    db = get_db()
    db.execute("DELETE FROM files WHERE id = ?", (file_id,))
    db.commit()
    flash(f"Deleted '{f['name']}'.", "info")
    return back_to(f["folder_id"])


@app.route("/files/<int:file_id>/download")
@login_required
def download(file_id):
    f = get_owned_file(file_id)
    if not os.path.exists(os.path.join(UPLOAD_DIR, f["stored_name"])):
        abort(404)
    return send_from_directory(UPLOAD_DIR, f["stored_name"], as_attachment=True, download_name=f["name"])


@app.errorhandler(404)
def not_found(e):
    return render_template("404.html"), 404


@app.errorhandler(413)
def too_large(e):
    flash("File is too large (max 10 MB).", "danger")
    return redirect(url_for("dashboard"))


init_db()

if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1", port=5005)
