# Password Reset Application (`app_3`)

A simple user registration, login, and password reset web application built with Python, Flask, SQLite, HTML, CSS, and Bootstrap 5.

## Features

1. **User Registration & Login**: Register with a username, email address, and password, and sign in with either username or email.
2. **Forgot-Password Page (`/forgot-password`)**: Request a password reset using a registered email address.
3. **Password Reset Token Generation**: Generates a cryptographically random URL-safe reset token (`secrets.token_urlsafe`), stores only its SHA-256 hash in SQLite with a 30-minute expiration, and invalidates prior unused tokens for that user.
4. **Local Demonstration Workflow**: Instead of sending external emails, the generated reset token and direct reset link are displayed in a **Local Demo Email Outbox** panel on the confirmation page and printed to the terminal console.
5. **New Password Page (`/reset-password/<token>` and `/reset-password`)**: Validates the reset token, updates the user's hashed password, marks the token as used (single-use), and redirects to sign in.
6. **SQLite Storage**: Stores accounts and reset token records in `users.db` (created automatically on startup).

## Project Structure

```text
authantication/app_3/
├── app.py
├── requirements.txt
├── README.md
├── static/
│   └── style.css
└── templates/
    ├── base.html
    ├── forgot_password.html
    ├── login.html
    ├── register.html
    ├── reset_password.html
    └── welcome.html
```

## Prerequisites

- macOS with **Python 3.10+** installed (`python3 --version`)

## Installation (macOS)

1. Open Terminal and navigate to the application folder:

   ```bash
   cd authantication/app_3
   ```

2. Create and activate a virtual environment:

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```

3. Install the dependencies:

   ```bash
   pip install -r requirements.txt
   ```

## Running the Application

Start the local Flask server:

```bash
python3 app.py
```

By default, the server listens on port `5001` (avoiding macOS AirPlay Receiver conflicts on port `5000`). Open your browser and visit:

http://127.0.0.1:5001

To run on a custom port:

```bash
PORT=8000 python3 app.py
```
