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
DEFAULT_DB_PATH = BASE_DIR / "cms.db"

STATUS_DRAFT = "Draft"
STATUS_PUBLISHED = "Published"
VALID_STATUSES = (STATUS_DRAFT, STATUS_PUBLISHED)
SLUG_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")

INITIAL_PAGES = [
    (
        "Welcome to Campus CMS",
        "welcome",
        "Overview of the public website and content publishing workflow.",
        "Welcome to Campus CMS.\n\nThis public website displays pages whose publication status is set to Published. Administrators can sign in to the CMS dashboard to create new pages, save work-in-progress pages as Drafts, edit existing content, and publish updates instantly.",
        STATUS_PUBLISHED,
    ),
    (
        "About This Project",
        "about",
        "Architecture notes on Flask, SQLite, and Bootstrap.",
        "This content management prototype is built with Python, Flask, SQLite, HTML, CSS, and Bootstrap 5.\n\nAll content pages, slugs, publication states, and timestamps are stored locally in SQLite without external services.",
        STATUS_PUBLISHED,
    ),
    (
        "Upcoming Content Roadmap",
        "upcoming-roadmap",
        "Internal draft outlining planned articles.",
        "This page is currently saved as a Draft.\n\nDraft pages remain hidden from public navigation and public visitors until an administrator switches their status to Published.",
        STATUS_DRAFT,
    ),
]


def utc_timestamp():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def slugify_title(text):
    lowered = (text or "").strip().lower()
    slug = re.sub(r"[^a-z0-9]+", "-", lowered).strip("-")
    return slug[:120].strip("-")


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
                CREATE TABLE IF NOT EXISTS admins (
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
                CREATE TABLE IF NOT EXISTS pages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    slug TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    summary TEXT NOT NULL DEFAULT '',
                    content TEXT NOT NULL,
                    status TEXT NOT NULL CHECK (status IN ('Draft', 'Published')),
                    author_id INTEGER NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    published_at TEXT,
                    FOREIGN KEY (author_id) REFERENCES admins (id)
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
                    existing = db.execute(
                        "SELECT id FROM admins WHERE LOWER(username) = LOWER(?)",
                        (admin_username,),
                    ).fetchone()
                    pw_hash = generate_password_hash(env_admin_password)
                    if existing is not None:
                        admin_id = existing["id"]
                        db.execute(
                            "UPDATE admins SET password_hash = ? WHERE id = ?",
                            (pw_hash, admin_id),
                        )
                    else:
                        cur = db.execute(
                            """
                            INSERT INTO admins (username, email, password_hash, created_at)
                            VALUES (?, ?, ?, ?)
                            """,
                            (admin_username, admin_email, pw_hash, now),
                        )
                        admin_id = cur.lastrowid
                else:
                    existing = db.execute(
                        "SELECT id FROM admins ORDER BY id ASC LIMIT 1"
                    ).fetchone()
                    if existing is not None:
                        admin_id = existing["id"]
                    else:
                        generated_pw = secrets.token_urlsafe(10)
                        cur = db.execute(
                            """
                            INSERT INTO admins (username, email, password_hash, created_at)
                            VALUES (?, ?, ?, ?)
                            """,
                            (
                                admin_username,
                                admin_email,
                                generate_password_hash(generated_pw),
                                now,
                            ),
                        )
                        admin_id = cur.lastrowid
                        print(
                            "\n[Bootstrap] Created initial CMS Admin account:\n"
                            f"  Username: {admin_username}\n"
                            f"  Email:    {admin_email}\n"
                            f"  Password: {generated_pw}\n"
                            "  (Tip: set ADMIN_PASSWORD before running app.py to specify your own password.)\n"
                        )

                page_count = db.execute("SELECT COUNT(*) FROM pages").fetchone()[0]
                if page_count == 0 and admin_id is not None:
                    for title, slug, summary, content, st in INITIAL_PAGES:
                        pub_ts = now if st == STATUS_PUBLISHED else None
                        db.execute(
                            """
                            INSERT INTO pages (
                                title, slug, summary, content, status, author_id, created_at, updated_at, published_at
                            )
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                title,
                                slug,
                                summary,
                                content,
                                st,
                                admin_id,
                                now,
                                now,
                                pub_ts,
                            ),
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

    @app.context_processor
    def inject_public_nav_pages():
        nav_pages = (
            get_db()
            .execute(
                """
                SELECT id, title, slug
                FROM pages
                WHERE status = ?
                ORDER BY id ASC
                LIMIT 6
                """,
                (STATUS_PUBLISHED,),
            )
            .fetchall()
        )
        return {"public_nav_pages": nav_pages}

    @app.before_request
    def load_admin_and_verify_csrf():
        admin_id = session.get("admin_id")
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

    def admin_required(view):
        @wraps(view)
        def wrapped_view(**kwargs):
            if g.admin is None:
                flash("Please sign in as an administrator to manage content.", "warning")
                return redirect(url_for("admin_login"))
            return view(**kwargs)

        return wrapped_view

    @app.errorhandler(404)
    def not_found_error(error):
        return render_template("404.html"), 404

    def validate_page_form(form, exclude_page_id=None):
        errors = {}
        title = (form.get("title") or "").strip()
        raw_slug = (form.get("slug") or "").strip().lower()
        summary = (form.get("summary") or "").strip()
        content = (form.get("content") or "").strip()
        status = (form.get("status") or STATUS_DRAFT).strip()

        if not title:
            errors["title"] = "Page title is required."
        elif len(title) > 150:
            errors["title"] = "Page title must be 150 characters or fewer."

        slug = raw_slug if raw_slug else slugify_title(title)
        if not slug:
            errors["slug"] = (
                "Enter a URL slug using lowercase letters, numbers, and hyphens."
            )
        elif len(slug) > 120 or not SLUG_PATTERN.match(slug):
            errors["slug"] = (
                "Slug must be 1–120 characters using only lowercase letters, numbers, and single hyphens (e.g. about-us)."
            )
        else:
            db = get_db()
            if exclude_page_id is None:
                conflict = db.execute(
                    "SELECT id FROM pages WHERE LOWER(slug) = LOWER(?)",
                    (slug,),
                ).fetchone()
            else:
                conflict = db.execute(
                    "SELECT id FROM pages WHERE LOWER(slug) = LOWER(?) AND id != ?",
                    (slug, exclude_page_id),
                ).fetchone()
            if conflict is not None:
                errors["slug"] = f"The slug '{slug}' is already used by another page."

        if len(summary) > 300:
            errors["summary"] = "Summary must be 300 characters or fewer."

        if not content:
            errors["content"] = "Page content is required."
        elif len(content) > 20000:
            errors["content"] = "Page content must be 20,000 characters or fewer."

        if status not in VALID_STATUSES:
            errors["status"] = "Status must be Draft or Published."
            status = STATUS_DRAFT

        cleaned = {
            "title": title,
            "slug": slug,
            "summary": summary,
            "content": content,
            "status": status,
        }
        return cleaned, errors

    @app.get("/")
    def public_home():
        pages = (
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
                WHERE p.status = ?
                ORDER BY p.id DESC
                """,
                (STATUS_PUBLISHED,),
            )
            .fetchall()
        )
        return render_template("public_home.html", pages=pages)

    @app.get("/pages/<slug>")
    def view_page(slug):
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
                WHERE LOWER(p.slug) = LOWER(?)
                """,
                (slug,),
            )
            .fetchone()
        )
        if page is None:
            abort(404)
        if page["status"] != STATUS_PUBLISHED and g.admin is None:
            abort(404)

        return render_template("public_page.html", page=page)

    @app.route("/admin/login", methods=["GET", "POST"])
    @app.route("/login", methods=["GET", "POST"])
    def admin_login():
        if g.admin is not None:
            return redirect(url_for("admin_dashboard"))

        form_data = {"username": ""}
        errors = {}

        if request.method == "POST":
            identifier = (
                request.form.get("username") or request.form.get("email") or ""
            ).strip()
            password = request.form.get("password") or ""
            form_data = {"username": identifier}

            if not identifier:
                errors["username"] = "Please enter your admin username or email."
            if not password:
                errors.update({"password": "Please enter your password."})

            if not errors:
                admin_row = (
                    get_db()
                    .execute(
                        """
                        SELECT id, username, email, password_hash
                        FROM admins
                        WHERE LOWER(username) = LOWER(?) OR LOWER(email) = LOWER(?)
                        """,
                        (identifier, identifier),
                    )
                    .fetchone()
                )

                if admin_row is None or not check_password_hash(
                    admin_row["password_hash"], password
                ):
                    errors["general"] = "Invalid administrator credentials."
                else:
                    session.clear()
                    session["admin_id"] = admin_row["id"]
                    flash(
                        f"Signed in to CMS as '{admin_row['username']}'.",
                        "success",
                    )
                    return redirect(url_for("admin_dashboard"))

            return render_template("login.html", form_data=form_data, errors=errors), 400

        return render_template("login.html", form_data=form_data, errors=errors)

    @app.post("/admin/logout")
    def admin_logout():
        session.clear()
        flash("Signed out of the CMS dashboard.", "info")
        return redirect(url_for("public_home"))

    @app.get("/admin")
    @app.get("/admin/dashboard")
    @admin_required
    def admin_dashboard():
        status_filter = (request.args.get("status") or "all").strip()
        if status_filter not in ("all", STATUS_PUBLISHED, STATUS_DRAFT):
            status_filter = "all"

        db = get_db()
        counts = db.execute(
            """
            SELECT
                COUNT(*) AS total,
                COALESCE(SUM(CASE WHEN status = 'Published' THEN 1 ELSE 0 END), 0) AS published,
                COALESCE(SUM(CASE WHEN status = 'Draft' THEN 1 ELSE 0 END), 0) AS drafts
            FROM pages
            """
        ).fetchone()

        sql = """
            SELECT
                p.id,
                p.title,
                p.slug,
                p.summary,
                p.status,
                p.updated_at,
                p.published_at,
                a.username AS author_username
            FROM pages AS p
            JOIN admins AS a ON a.id = p.author_id
        """
        params = ()
        if status_filter in (STATUS_PUBLISHED, STATUS_DRAFT):
            sql += " WHERE p.status = ?"
            params = (status_filter,)

        sql += " ORDER BY p.id DESC"
        pages = db.execute(sql, params).fetchall()

        return render_template(
            "dashboard.html",
            pages=pages,
            counts=counts,
            status_filter=status_filter,
        )

    @app.route("/admin/pages/new", methods=["GET", "POST"])
    @admin_required
    def create_page():
        form_data = {
            "title": "",
            "slug": "",
            "summary": "",
            "content": "",
            "status": STATUS_DRAFT,
        }
        errors = {}

        if request.method == "POST":
            cleaned, errors = validate_page_form(request.form)
            form_data = cleaned

            if not errors:
                now = utc_timestamp()
                pub_ts = now if cleaned["status"] == STATUS_PUBLISHED else None
                db = get_db()
                db.execute(
                    """
                    INSERT INTO pages (
                        title, slug, summary, content, status, author_id, created_at, updated_at, published_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        cleaned["title"],
                        cleaned["slug"],
                        cleaned["summary"],
                        cleaned["content"],
                        cleaned["status"],
                        g.admin["id"],
                        now,
                        now,
                        pub_ts,
                    ),
                )
                db.commit()
                flash(
                    f"Page '{cleaned['title']}' created as {cleaned['status']}.",
                    "success",
                )
                return redirect(url_for("admin_dashboard"))

            return (
                render_template(
                    "page_form.html",
                    is_edit=False,
                    page=None,
                    form_data=form_data,
                    errors=errors,
                    statuses=VALID_STATUSES,
                ),
                400,
            )

        return render_template(
            "page_form.html",
            is_edit=False,
            page=None,
            form_data=form_data,
            errors=errors,
            statuses=VALID_STATUSES,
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
            abort(404)

        if request.method == "POST":
            cleaned, errors = validate_page_form(
                request.form, exclude_page_id=page_id
            )
            if errors:
                return (
                    render_template(
                        "page_form.html",
                        is_edit=True,
                        page=page,
                        form_data=cleaned,
                        errors=errors,
                        statuses=VALID_STATUSES,
                    ),
                    400,
                )

            now = utc_timestamp()
            if cleaned["status"] == STATUS_PUBLISHED:
                pub_ts = page["published_at"] or now
            else:
                pub_ts = None

            db.execute(
                """
                UPDATE pages
                SET title = ?, slug = ?, summary = ?, content = ?, status = ?, updated_at = ?, published_at = ?
                WHERE id = ?
                """,
                (
                    cleaned["title"],
                    cleaned["slug"],
                    cleaned["summary"],
                    cleaned["content"],
                    cleaned["status"],
                    now,
                    pub_ts,
                    page_id,
                ),
            )
            db.commit()
            flash(
                f"Page '{cleaned['title']}' updated ({cleaned['status']}).",
                "success",
            )
            return redirect(url_for("admin_dashboard"))

        form_data = {
            "title": page["title"],
            "slug": page["slug"],
            "summary": page["summary"],
            "content": page["content"],
            "status": page["status"],
        }
        return render_template(
            "page_form.html",
            is_edit=True,
            page=page,
            form_data=form_data,
            errors={},
            statuses=VALID_STATUSES,
        )

    @app.post("/admin/pages/<int:page_id>/toggle-status")
    @admin_required
    def toggle_page_status(page_id):
        db = get_db()
        page = db.execute(
            "SELECT id, title, status, published_at FROM pages WHERE id = ?",
            (page_id,),
        ).fetchone()
        if page is None:
            abort(404)

        now = utc_timestamp()
        if page["status"] == STATUS_PUBLISHED:
            new_status = STATUS_DRAFT
            pub_ts = None
        else:
            new_status = STATUS_PUBLISHED
            pub_ts = page["published_at"] or now

        db.execute(
            "UPDATE pages SET status = ?, updated_at = ?, published_at = ? WHERE id = ?",
            (new_status, now, pub_ts, page_id),
        )
        db.commit()
        flash(f"'{page['title']}' moved to {new_status}.", "info")
        return redirect(url_for("admin_dashboard"))

    @app.post("/admin/pages/<int:page_id>/delete")
    @admin_required
    def delete_page(page_id):
        db = get_db()
        page = db.execute(
            "SELECT id, title FROM pages WHERE id = ?",
            (page_id,),
        ).fetchone()
        if page is None:
            abort(404)

        db.execute("DELETE FROM pages WHERE id = ?", (page_id,))
        db.commit()
        flash(f"Page '{page['title']}' deleted.", "secondary")
        return redirect(url_for("admin_dashboard"))

    return app


app = create_app()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5001))
    app.run(host="127.0.0.1", port=port, debug=False, request_handler=HardenedRequestHandler)
