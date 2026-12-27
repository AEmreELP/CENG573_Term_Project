# User Registration and Login (Flask + SQLite)

A simple local academic prototype: register, log in, see a welcome page, log out.
Users are stored in a SQLite file (`users.db`, created automatically); passwords are hashed.

## Install (macOS)

```bash
cd "user authantication/app_1"
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## Run

```bash
python app.py
```

Open http://127.0.0.1:5000 in your browser.

## Usage

1. Go to **Register**, enter username, email, and password (min 6 characters).
2. Log in with your username and password.
3. The welcome page is shown; use **Log out** in the top bar to end the session.

Notes: Bootstrap is loaded from a CDN, so an internet connection is needed for styling.
Set the `SECRET_KEY` environment variable for anything beyond local use.
