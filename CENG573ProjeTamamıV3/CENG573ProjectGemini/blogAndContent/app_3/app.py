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
DEFAULT_DB_PATH = os.path.join(BASE_DIR, "cms.db")
SLUG_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
VALID_STATUSES = ("draft", "published")

app = Flask(
    __name__,
    template_folder=os.path.join(BASE_DIR, "templates"),
    static_folder=os.path.join(BASE_DIR, "static"),
)
app.config["SECRET_KEY"] = os.environ.get(
    "SECRET_KEY", "local-academic-prototype-blog-app3-secret-key"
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
    """Create the admins and pages tables and seed initial CMS content if empty."""
    conn = sqlite3.connect(app.config["DATABASE"])
    try:
        conn.executescript(
            """
            PRAGMA foreign_keys = ON;

            CREATE TABLE IF NOT EXISTS admins (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE COLLATE NOCASE,
                email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                password_hash TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS pages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                author_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                slug TEXT NOT NULL UNIQUE COLLATE NOCASE,
                summary TEXT NOT NULL DEFAULT '',
                content TEXT NOT NULL,
                status TEXT NOT NULL CHECK (status IN ('draft', 'published')) DEFAULT 'draft',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                published_at TIMESTAMP,
                FOREIGN KEY (author_id) REFERENCES admins (id)
            );
            """
        )

        if conn.execute("SELECT COUNT(*) FROM admins").fetchone()[0] == 0:
            cur = conn.execute(
                "INSERT INTO admins (username, email, password_hash) VALUES (?, ?, ?)",
                ("admin", "admin@cms.local", generate_password_hash("admin123")),
            )
            admin_id = cur.lastrowid

            conn.executemany(
                """
                INSERT INTO pages (
                    author_id, title, slug, summary, content, status, published_at
                )
                VALUES (?, ?, ?, ?, ?, 'published', CURRENT_TIMESTAMP)
                """,
                [
                    (
                        admin_id,
                        "About This Website",
                        "about",
                        "Overview of this SQLite-backed Flask Content Management System.",
                        "Welcome to this simple Content Management System (CMS) built with Python, Flask, SQLite, and Bootstrap 5.\n\nPublished pages automatically appear on the public website and navigation bar, while draft pages remain private in the administrator dashboard until published.",
                    ),
                    (
                        admin_id,
                        "Documentation & Publishing Guide",
                        "documentation",
                        "How administrators create, edit, publish, and unpublish pages.",
                        "Administrators can sign in at /admin/login to open the CMS dashboard.\n\nFrom the dashboard, you can create new pages, save work-in-progress content as a draft, switch pages between draft and published statuses, edit existing content, or delete obsolete pages.",
                    ),
                ],
            )
            conn.execute(
                """
                INSERT INTO pages (
                    author_id, title, slug, summary, content, status, published_at
                )
                VALUES (?, ?, ?, ?, ?, 'draft', NULL)
                """,
                (
                    admin_id,
                    "Upcoming Editorial Roadmap",
                    "editorial-roadmap",
                    "Internal draft notes hidden from public visitors until published.",
                    "This page is currently stored with draft status in SQLite, so public visitors cannot see it on the homepage or open its URL until an administrator publishes it.",
                ),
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


def slugify(value):
    """Convert text into a lowercase URL-friendly slug."""
    lowered = value.strip().lower()
    slug = re.sub(r"[^a-z0-9]+", "-", lowered).strip("-")
    return slug


@app.before_request
def load_logged_in_admin():
    """Load the signed-in administrator from SQLite if a session exists."""
    admin_id = session.get("cms_admin_id")
    if admin_id is None:
        g.admin = None
    else:
        g.admin = (
            get_db()
            .execute(
                "SELECT id, username, email FROM admins WHERE id = ?",
                (admin_id,),
            )
            .fetchone()
        )
        if g.admin is None:
            session.clear()


@app.context_processor
def inject_helpers():
    nav_pages = (
        get_db()
        .execute(
            """
            SELECT id, title, slug
            FROM pages
            WHERE status = 'published'
            ORDER BY id ASC
            """
        )
        .fetchall()
    )
    return {
        "csrf_token": get_csrf_token,
        "nav_pages": nav_pages,
    }


def admin_required(view):
    """Require an authenticated administrator session."""

    @wraps(view)
    def wrapped_view(**kwargs):
        if g.admin is None:
            flash("Please sign in as an administrator to manage content.", "warning")
            return redirect(url_for("admin_login"))
        return view(**kwargs)

    return wrapped_view


def validate_page_form(form, editing_page_id=None):
    """Validate CMS page fields and return (cleaned_dict, errors_dict)."""
    errors = {}
    title = form.get("title", "").strip()
    raw_slug = form.get("slug", "").strip()
    summary = form.get("summary", "").strip()
    content = form.get("content", "").strip()
    status = form.get("status", "draft").strip().lower()

    if not title:
        errors["title"] = "Page title is required."
    elif len(title) > 150:
        errors["title"] = "Page title cannot exceed 150 characters."
    elif any(ord(ch) < 32 for ch in title):
        errors["title"] = "Page title contains invalid control characters."

    if raw_slug:
        slug = raw_slug.lower()
        if len(slug) > 100 or not SLUG_PATTERN.match(slug):
            errors["slug"] = (
                "URL slug may only contain lowercase letters, numbers, and single hyphens."
            )
    else:
        slug = slugify(title)
        if not slug:
            slug = f"page-{secrets.token_hex(3)}"
        slug = slug[:100].strip("-")

    if not errors.get("slug"):
        db = get_db()
        if editing_page_id is None:
            conflict = db.execute(
                "SELECT id FROM pages WHERE slug = ?", (slug,)
            ).fetchone()
        else:
            conflict = db.execute(
                "SELECT id FROM pages WHERE slug = ? AND id != ?",
                (slug, editing_page_id),
            ).fetchone()
        if conflict is not None:
            errors["slug"] = f'The URL slug "{slug}" is already in use by another page.'

    if len(summary) > 300:
        errors["summary"] = "Summary cannot exceed 300 characters."
    elif any(ord(ch) < 32 for ch in summary):
        errors["summary"] = "Summary contains invalid control characters."

    if not content:
        errors["content"] = "Page content is required."
    elif len(content) > 30000:
        errors["content"] = "Page content cannot exceed 30,000 characters."
    elif "\x00" in content:
        errors["content"] = "Page content contains invalid characters."

    if status not in VALID_STATUSES:
        errors["status"] = "Page status must be either draft or published."

    cleaned = {
        "title": title,
        "slug": slug if raw_slug or not errors.get("title") else raw_slug,
        "summary": summary,
        "content": content,
        "status": status if status in VALID_STATUSES else "draft",
    }
    return cleaned, errors


@app.errorhandler(404)
def handle_not_found(error):
    message = getattr(error, "description", "The requested page could not be found.")
    return render_template("404.html", message=message), 404


# ---------------------------------------------------------------------------
# Public Website Routes
# ---------------------------------------------------------------------------


@app.route("/", methods=["GET"])
def public_home():
    published_pages = (
        get_db()
        .execute(
            """
            SELECT
                p.id,
                p.title,
                p.slug,
                p.summary,
                p.content,
                p.published_at,
                p.updated_at,
                a.username AS author_username
            FROM pages AS p
            JOIN admins AS a ON a.id = p.author_id
            WHERE p.status = 'published'
            ORDER BY p.id DESC
            """
        )
        .fetchall()
    )
    return render_template("public_home.html", pages=published_pages)


@app.route("/page/<slug>", methods=["GET"])
def view_public_page(slug):
    page = (
        get_db()
        .execute(
            """
            SELECT
                p.id,
                p.title,
                p.slug,
                p.summary,
                p.content,
                p.status,
                p.created_at,
                p.updated_at,
                p.published_at,
                a.username AS author_username
            FROM pages AS p
            JOIN admins AS a ON a.id = p.author_id
            WHERE p.slug = ?
            """,
            (slug,),
        )
        .fetchone()
    )
    if page is None:
        abort(404, description="This page does not exist.")

    if page["status"] != "published" and g.admin is None:
        abort(404, description="This page is not published.")

    return render_template(
        "public_page.html",
        page=page,
        is_draft_preview=(page["status"] != "published"),
    )


# ---------------------------------------------------------------------------
# CMS Administration Routes
# ---------------------------------------------------------------------------


@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if g.admin is not None:
        return redirect(url_for("admin_dashboard"))

    errors = {}
    identifier = ""

    if request.method == "POST":
        verify_csrf()
        identifier = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        if not identifier:
            errors["username"] = "Please enter your admin username or email."
        if not password:
            errors.setdefault("password", "Please enter your password.")

        if not errors:
            admin_row = (
                get_db()
                .execute(
                    "SELECT id, username, email, password_hash FROM admins "
                    "WHERE username = ? OR email = ?",
                    (identifier, identifier.lower()),
                )
                .fetchone()
            )
            if admin_row is None or not check_password_hash(
                admin_row["password_hash"], password
            ):
                flash("Invalid administrator username/email or password.", "danger")
            else:
                session.clear()
                session["cms_admin_id"] = admin_row["id"]
                flash(f'Signed in as {admin_row["username"]}.', "success")
                return redirect(url_for("admin_dashboard"))

    return render_template("admin_login.html", errors=errors, identifier=identifier)


@app.route("/admin/logout", methods=["POST"])
def admin_logout():
    verify_csrf()
    session.clear()
    flash("Signed out of CMS administration.", "info")
    return redirect(url_for("public_home"))


@app.route("/admin", methods=["GET"])
@admin_required
def admin_dashboard():
    db = get_db()
    status_filter = request.args.get("status", "all").strip().lower()
    if status_filter not in {"all", "published", "draft"}:
        status_filter = "all"

    counts = {
        "total": db.execute("SELECT COUNT(*) FROM pages").fetchone()[0],
        "published": db.execute(
            "SELECT COUNT(*) FROM pages WHERE status = 'published'"
        ).fetchone()[0],
        "draft": db.execute(
            "SELECT COUNT(*) FROM pages WHERE status = 'draft'"
        ).fetchone()[0],
    }

    if status_filter in {"published", "draft"}:
        pages = db.execute(
            """
            SELECT p.id, p.title, p.slug, p.status, p.updated_at, p.published_at, a.username AS author_username
            FROM pages AS p
            JOIN admins AS a ON a.id = p.author_id
            WHERE p.status = ?
            ORDER BY p.id DESC
            """,
            (status_filter,),
        ).fetchall()
    else:
        pages = db.execute(
            """
            SELECT p.id, p.title, p.slug, p.status, p.updated_at, p.published_at, a.username AS author_username
            FROM pages AS p
            JOIN admins AS a ON a.id = p.author_id
            ORDER BY p.id DESC
            """
        ).fetchall()

    return render_template(
        "admin_dashboard.html",
        pages=pages,
        counts=counts,
        status_filter=status_filter,
    )


@app.route("/admin/pages/new", methods=["GET", "POST"])
@admin_required
def create_page():
    errors = {}
    form_data = {
        "title": "",
        "slug": "",
        "summary": "",
        "content": "",
        "status": "draft",
    }

    if request.method == "POST":
        verify_csrf()
        cleaned, errors = validate_page_form(request.form)
        form_data = cleaned

        if not errors:
            db = get_db()
            if cleaned["status"] == "published":
                db.execute(
                    """
                    INSERT INTO pages (
                        author_id, title, slug, summary, content, status, published_at
                    )
                    VALUES (?, ?, ?, ?, ?, 'published', CURRENT_TIMESTAMP)
                    """,
                    (
                        g.admin["id"],
                        cleaned["title"],
                        cleaned["slug"],
                        cleaned["summary"],
                        cleaned["content"],
                    ),
                )
            else:
                db.execute(
                    """
                    INSERT INTO pages (
                        author_id, title, slug, summary, content, status, published_at
                    )
                    VALUES (?, ?, ?, ?, ?, 'draft', NULL)
                    """,
                    (
                        g.admin["id"],
                        cleaned["title"],
                        cleaned["slug"],
                        cleaned["summary"],
                        cleaned["content"],
                    ),
                )
            db.commit()
            flash(
                f'Created page "{cleaned["title"]}" ({cleaned["status"]}).',
                "success",
            )
            return redirect(url_for("admin_dashboard"))

    status_code = 400 if errors else 200
    return (
        render_template(
            "page_form.html",
            is_edit=False,
            page=None,
            errors=errors,
            form_data=form_data,
        ),
        status_code,
    )


@app.route("/admin/pages/<int:page_id>/edit", methods=["GET", "POST"])
@admin_required
def edit_page(page_id):
    db = get_db()
    page = db.execute(
        """
        SELECT id, title, slug, summary, content, status, published_at
        FROM pages
        WHERE id = ?
        """,
        (page_id,),
    ).fetchone()
    if page is None:
        abort(404, description=f"Page #{page_id} was not found.")

    errors = {}
    form_data = {
        "title": page["title"],
        "slug": page["slug"],
        "summary": page["summary"],
        "content": page["content"],
        "status": page["status"],
    }

    if request.method == "POST":
        verify_csrf()
        cleaned, errors = validate_page_form(
            request.form, editing_page_id=page_id
        )
        form_data = cleaned

        if not errors:
            if cleaned["status"] == "published" and page["published_at"] is None:
                db.execute(
                    """
                    UPDATE pages
                    SET title = ?, slug = ?, summary = ?, content = ?, status = 'published',
                        published_at = CURRENT_TIMESTAMP, updated_at = CURRENT_TIMESTAMP
                    WHERE id = ?
                    """,
                    (
                        cleaned["title"],
                        cleaned["slug"],
                        cleaned["summary"],
                        cleaned["content"],
                        page_id,
                    ),
                )
            else:
                db.execute(
                    """
                    UPDATE pages
                    SET title = ?, slug = ?, summary = ?, content = ?, status = ?,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE id = ?
                    """,
                    (
                        cleaned["title"],
                        cleaned["slug"],
                        cleaned["summary"],
                        cleaned["content"],
                        cleaned["status"],
                        page_id,
                    ),
                )
            db.commit()
            flash(
                f'Updated page "{cleaned["title"]}" ({cleaned["status"]}).',
                "success",
            )
            return redirect(url_for("admin_dashboard"))

    status_code = 400 if errors else 200
    return (
        render_template(
            "page_form.html",
            is_edit=True,
            page=page,
            errors=errors,
            form_data=form_data,
        ),
        status_code,
    )


@app.route("/admin/pages/<int:page_id>/status", methods=["POST"])
@admin_required
def toggle_page_status(page_id):
    verify_csrf()
    db = get_db()
    page = db.execute(
        "SELECT id, title, status, published_at FROM pages WHERE id = ?",
        (page_id,),
    ).fetchone()
    if page is None:
        abort(404, description=f"Page #{page_id} was not found.")

    new_status = request.form.get("status", "").strip().lower()
    if new_status not in VALID_STATUSES:
        flash("Invalid page status.", "danger")
        return redirect(url_for("admin_dashboard"))

    if new_status == "published" and page["published_at"] is None:
        db.execute(
            """
            UPDATE pages
            SET status = 'published', published_at = CURRENT_TIMESTAMP, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (page_id,),
        )
    else:
        db.execute(
            """
            UPDATE pages
            SET status = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (new_status, page_id),
        )
    db.commit()
    flash(f'Set "{page["title"]}" to {new_status}.', "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/pages/<int:page_id>/delete", methods=["POST"])
@admin_required
def delete_page(page_id):
    verify_csrf()
    db = get_db()
    page = db.execute(
        "SELECT id, title FROM pages WHERE id = ?", (page_id,)
    ).fetchone()
    if page is None:
        abort(404, description=f"Page #{page_id} was not found.")

    db.execute("DELETE FROM pages WHERE id = ?", (page_id,))
    db.commit()
    flash(f'Deleted page "{page["title"]}".', "info")
    return redirect(url_for("admin_dashboard"))


init_db()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5015))
    app.run(host="127.0.0.1", port=port, debug=False, request_handler=QuietWSGIRequestHandler)
