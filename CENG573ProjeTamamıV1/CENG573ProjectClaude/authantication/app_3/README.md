# Password Reset Demo (Flask + SQLite)

A simple local academic prototype: register, log in, and reset a forgotten password.
Users and reset tokens are stored in SQLite (`users.db`, created automatically); passwords are hashed.

## Demo reset workflow (no email service)

1. On the login page click **Forgot your password?** and enter a registered email.
2. A random single-use token (valid 15 minutes) is generated and stored in the database.
3. Instead of emailing it, the app shows the reset link **on the page** and prints it in the terminal.
4. Open the link, enter a new password, then log in with it.

Requesting a new link invalidates earlier ones, and a used or expired link is rejected.
The page shows the same message whether or not the email is registered (the link is only shown for real accounts, which is acceptable for a demo only).

## Install (macOS)

```bash
cd "user authantication/app_3"
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## Run

```bash
python app.py
```

Open http://127.0.0.1:5002 in your browser.

Notes: Bootstrap loads from a CDN, so an internet connection is needed for styling.
Set the `SECRET_KEY` environment variable for anything beyond local use.
