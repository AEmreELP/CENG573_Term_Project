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
DATABASE = os.path.join(BASE_DIR, "cms.db")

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

STATUSES = ["draft", "published"]
SLUG_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
TITLE_MAX = 150
SLUG_MAX = 80
CONTENT_MAX = 20000

# Default administrator, created only when the database is first set up.
# Override the password with the ADMIN_PASSWORD environment variable before the first run.
ADMIN_USERNAME = "admin"
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "admin123")

# Demo content so the site is not empty on first run: (title, slug, content, status)
SAMPLE_PAGES = [
    ("About Us", "about-us",
     "We are a small team building simple things.\n\nThis page is published, so everyone can read it.",
     "published"),
    ("Contact", "contact",
     "Email us at hello@example.com.\n\nWe usually reply within two working days.",
     "published"),
    ("Upcoming Launch", "upcoming-launch",
     "This page is still a draft. Only administrators can see it in the dashboard.",
     "draft"),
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
        CREATE TABLE IF NOT EXISTS admins (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS pages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            slug TEXT NOT NULL UNIQUE,
            content TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'published')),
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        """
    )
    if db.execute("SELECT COUNT(*) FROM admins").fetchone()[0] == 0:
        db.execute(
            "INSERT INTO admins (username, password_hash) VALUES (?, ?)",
            (ADMIN_USERNAME, generate_password_hash(ADMIN_PASSWORD)),
        )
    if db.execute("SELECT COUNT(*) FROM pages").fetchone()[0] == 0:
        stamp = now()
        db.executemany(
            "INSERT INTO pages (title, slug, content, status, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
            [(t, s, c, st, stamp, stamp) for t, s, c, st in SAMPLE_PAGES],
        )
    db.commit()
    db.close()


# ---------- Security helpers ----------

def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "admin_id" not in session:
            flash("Please log in as an administrator.", "warning")
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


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


@app.context_processor
def inject_menu():
    """Published pages appear in the public site's navigation bar."""
    menu = get_db().execute(
        "SELECT title, slug FROM pages WHERE status = 'published' ORDER BY title"
    ).fetchall()
    return {"menu": menu}


# ---------- Public website ----------

@app.route("/")
def home():
    pages = get_db().execute(
        "SELECT title, slug, content, updated_at FROM pages WHERE status = 'published' ORDER BY title"
    ).fetchall()
    return render_template("home.html", pages=pages)


@app.route("/page/<slug>")
def public_page(slug):
    # Drafts are never shown publicly: they look like pages that do not exist.
    page = get_db().execute(
        "SELECT * FROM pages WHERE slug = ? AND status = 'published'", (slug,)
    ).fetchone()
    if page is None:
        abort(404)
    return render_template("page.html", page=page)


# ---------- Admin: login / logout ----------

@app.route("/admin/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        admin = get_db().execute("SELECT * FROM admins WHERE username = ?", (username,)).fetchone()

        if not username or not password:
            flash("Username and password are required.", "danger")
        elif admin is None or not check_password_hash(admin["password_hash"], password):
            flash("Invalid admin username or password.", "danger")
        else:
            session.clear()
            session["admin_id"] = admin["id"]
            session["admin_username"] = admin["username"]
            return redirect(url_for("dashboard"))
    return render_template("login.html")


@app.route("/admin/logout", methods=["POST"])
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("home"))


# ---------- Admin: dashboard and page management ----------

@app.route("/admin")
@admin_required
def dashboard():
    db = get_db()
    pages = db.execute("SELECT * FROM pages ORDER BY updated_at DESC, id DESC").fetchall()
    counts = {
        "total": len(pages),
        "published": sum(1 for p in pages if p["status"] == "published"),
        "draft": sum(1 for p in pages if p["status"] == "draft"),
    }
    return render_template("dashboard.html", pages=pages, counts=counts)


def slugify(text):
    """'Hello, World!' -> 'hello-world'"""
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:SLUG_MAX].strip("-")


def read_page_form():
    """Validate the page form. Returns (values, error_message)."""
    title = request.form.get("title", "").strip()
    slug = request.form.get("slug", "").strip().lower()
    content = request.form.get("content", "").strip()
    status = request.form.get("status", "")

    if not 1 <= len(title) <= TITLE_MAX:
        return None, f"Title is required (up to {TITLE_MAX} characters)."
    if not slug:
        slug = slugify(title)  # a blank URL name is generated from the title
    if not slug or len(slug) > SLUG_MAX or not SLUG_RE.match(slug):
        return None, "URL name may only contain lowercase letters, digits and single hyphens."
    if not 1 <= len(content) <= CONTENT_MAX:
        return None, f"Content is required (up to {CONTENT_MAX} characters)."
    if status not in STATUSES:
        return None, "Status must be draft or published."
    return {"title": title, "slug": slug, "content": content, "status": status}, None


def get_page_or_404(page_id):
    page = get_db().execute("SELECT * FROM pages WHERE id = ?", (page_id,)).fetchone()
    if page is None:
        abort(404)
    return page


@app.route("/admin/pages/new", methods=["GET", "POST"])
@admin_required
def create_page():
    if request.method == "POST":
        values, problem = read_page_form()
        if problem:
            flash(problem, "danger")
        else:
            db = get_db()
            try:
                db.execute(
                    """INSERT INTO pages (title, slug, content, status, created_at, updated_at)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (values["title"], values["slug"], values["content"], values["status"], now(), now()),
                )
                db.commit()
            except sqlite3.IntegrityError:
                flash(f"The URL name '{values['slug']}' is already used by another page.", "danger")
            else:
                flash(f"Page '{values['title']}' created as {values['status']}.", "success")
                return redirect(url_for("dashboard"))
    return render_template("page_form.html", page=None, statuses=STATUSES)


@app.route("/admin/pages/<int:page_id>/edit", methods=["GET", "POST"])
@admin_required
def edit_page(page_id):
    page = get_page_or_404(page_id)
    if request.method == "POST":
        values, problem = read_page_form()
        if problem:
            flash(problem, "danger")
        else:
            db = get_db()
            try:
                db.execute(
                    "UPDATE pages SET title = ?, slug = ?, content = ?, status = ?, updated_at = ? WHERE id = ?",
                    (values["title"], values["slug"], values["content"], values["status"], now(), page_id),
                )
                db.commit()
            except sqlite3.IntegrityError:
                flash(f"The URL name '{values['slug']}' is already used by another page.", "danger")
            else:
                flash(f"Page '{values['title']}' saved ({values['status']}).", "success")
                return redirect(url_for("dashboard"))
    return render_template("page_form.html", page=page, statuses=STATUSES)


@app.route("/admin/pages/<int:page_id>/delete", methods=["POST"])
@admin_required
def delete_page(page_id):
    page = get_page_or_404(page_id)
    db = get_db()
    db.execute("DELETE FROM pages WHERE id = ?", (page_id,))
    db.commit()
    flash(f"Page '{page['title']}' deleted.", "info")
    return redirect(url_for("dashboard"))


@app.errorhandler(404)
def not_found(e):
    return render_template("error.html", code=404, message="Page not found."), 404


@app.errorhandler(400)
def bad_request(e):
    return render_template("error.html", code=400, message=e.description), 400


init_db()

if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1", port=5014)
