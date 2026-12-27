from datetime import datetime, timezone
from functools import wraps
import os
from pathlib import Path
import re
import sqlite3
from flask import (
    Flask,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DB_PATH = BASE_DIR / "users.db"
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("FLASK_SECRET_KEY", "dev-local-academic-prototype-key"),
        DATABASE=str(DEFAULT_DB_PATH),
    )

    if test_config is not None:
        app.config.update(test_config)

    def get_db():
        if "db" not in g:
            g.db = sqlite3.connect(app.config["DATABASE"])
            g.db.row_factory = sqlite3.Row
        return g.db

    @app.teardown_appcontext
    def close_db(exception=None):
        db = g.pop("db", None)
        if db is not None:
            db.close()

    def init_db():
        db = sqlite3.connect(app.config["DATABASE"])
        try:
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
            db.commit()
        finally:
            db.close()

    init_db()

    @app.before_request
    def load_logged_in_user():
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
        @wraps(view)
        def wrapped_view(**kwargs):
            if g.user is None:
                flash("Please log in to view that page.", "warning")
                return redirect(url_for("login"))
            return view(**kwargs)

        return wrapped_view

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
            errors["email"] = "Enter a valid email address (for example, name@example.com)."

        if not password:
            errors["password"] = "Password is required."
        elif len(password) < 6:
            errors["password"] = "Password must be at least 6 characters long."
        elif len(password) > 128:
            errors["password"] = "Password must be 128 characters or fewer."

        return {"username": username, "email": email, "password": password}, errors

    @app.get("/")
    def index():
        if g.user is not None:
            return redirect(url_for("welcome"))
        return redirect(url_for("login"))

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if g.user is not None:
            return redirect(url_for("welcome"))

        form_data = {"username": "", "email": ""}
        errors = {}

        if request.method == "POST":
            cleaned, errors = validate_registration(request.form)
            form_data = {"username": cleaned["username"], "email": cleaned["email"]}

            if not errors:
                db = get_db()
                existing_user = db.execute(
                    "SELECT username, email FROM users WHERE LOWER(username) = LOWER(?) OR LOWER(email) = LOWER(?)",
                    (cleaned["username"], cleaned["email"]),
                ).fetchone()

                if existing_user is not None:
                    if existing_user["username"].lower() == cleaned["username"].lower():
                        errors["username"] = "That username is already taken."
                    if existing_user["email"].lower() == cleaned["email"].lower():
                        errors["email"] = "An account with that email already exists."
                else:
                    created_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
                    password_hash = generate_password_hash(cleaned["password"])
                    try:
                        db.execute(
                            """
                            INSERT INTO users (username, email, password_hash, created_at)
                            VALUES (?, ?, ?, ?)
                            """,
                            (cleaned["username"], cleaned["email"], password_hash, created_at),
                        )
                        db.commit()
                    except sqlite3.IntegrityError:
                        errors["username"] = "Username or email is already registered."
                    else:
                        flash("Registration successful. You can now log in.", "success")
                        return redirect(url_for("login"))

            return (
                render_template("register.html", form_data=form_data, errors=errors),
                400,
            )

        return render_template("register.html", form_data=form_data, errors=errors)

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if g.user is not None:
            return redirect(url_for("welcome"))

        form_data = {"username": ""}
        errors = {}

        if request.method == "POST":
            identifier = (request.form.get("username") or request.form.get("email") or "").strip()
            password = request.form.get("password") or ""
            form_data = {"username": identifier}

            if not identifier:
                errors["username"] = "Please enter your username or email."
            if not password:
                errors["password"] = "Please enter your password."

            if not errors:
                db = get_db()
                user = db.execute(
                    """
                    SELECT id, username, email, password_hash
                    FROM users
                    WHERE LOWER(username) = LOWER(?) OR LOWER(email) = LOWER(?)
                    """,
                    (identifier, identifier),
                ).fetchone()

                if user is None or not check_password_hash(user["password_hash"], password):
                    errors["general"] = "Invalid username/email or password."
                else:
                    session.clear()
                    session["user_id"] = user["id"]
                    flash(f"Welcome back, {user['username']}!", "success")
                    return redirect(url_for("welcome"))

            return (
                render_template("login.html", form_data=form_data, errors=errors),
                400,
            )

        return render_template("login.html", form_data=form_data, errors=errors)

    @app.get("/welcome")
    @login_required
    def welcome():
        return render_template("welcome.html", user=g.user)

    @app.route("/logout", methods=["GET", "POST"])
    def logout():
        session.clear()
        flash("You have been logged out.", "info")
        return redirect(url_for("login"))

    return app


app = create_app()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5001))
    app.run(host="127.0.0.1", port=port, debug=False)
