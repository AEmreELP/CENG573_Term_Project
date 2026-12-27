# Password Reset Prototype (`app_3`)

A simple, functional web application for user registration, login, and password reset built with **Python**, **Flask**, **SQLite**, **HTML/CSS**, and **Bootstrap 5**, using a local demonstration workflow instead of an external email service.

## Features

1. **User Registration & Login**: Register with a username, email address, and password (hashed in SQLite), and log in with either username or email.
2. **Forgot-Password Page (`/forgot-password`)**: Request a password reset using a registered email address.
3. **Password Reset Token Generation**: Generates a cryptographically random URL-safe reset token (`secrets.token_urlsafe`), stores only its SHA-256 hash in SQLite with a 30-minute expiration and single-use tracking, and invalidates any previous unused tokens for that user.
4. **Local Demonstration Workflow**: Instead of sending an external email, `/forgot-password` displays a **Local Demo Outbox (Simulated Email)** panel with the generated reset token and a direct reset link (and logs the reset link to the local terminal).
5. **New Password Page (`/reset-password/<token>` and `/reset-password`)**: Allows users to set a new password either by following the simulated reset link or by pasting the generated token directly.
6. **Input Validation**: Client-side and server-side checks for required fields, username format/length, email format, password minimum length, duplicate accounts, and expired/used/invalid reset tokens.

## Project Structure

```text
user authantication/app_3/
├── app.py                        # Flask routes, SQLite schema, auth, and token reset logic
├── requirements.txt              # Python dependencies
├── README.md                     # Installation and execution instructions
├── static/
│   └── style.css                 # Custom form and simulated outbox styles
└── templates/
    ├── base.html                 # Shared layout and navigation bar
    ├── register.html             # Registration form
    ├── login.html                # Login form with "Forgot password?" link
    ├── forgot_password.html      # Email reset request + Local Demo Outbox
    ├── reset_password.html       # New password entry page
    └── welcome.html              # Authenticated welcome page
```

## Prerequisites

- **macOS** (or Linux/Windows)
- **Python 3.9+** (`python3 --version`)

## Installation (macOS)

1. Open Terminal at the repository root and navigate into `app_3`:

   ```bash
   cd "user authantication/app_3"
   ```

2. Create and activate a virtual environment:

   ```bash
   python3 -m venv venv
   source venv/bin/activate
   ```

3. Install the required dependencies:

   ```bash
   pip install -r requirements.txt
   ```

## Running the Application

1. Start the Flask server:

   ```bash
   python3 app.py
   ```

   > **Note for macOS:** The server defaults to port **5003** (`http://127.0.0.1:5003`) to avoid macOS AirPlay Receiver on port `5000` and avoid port conflicts with `app_1` (`5001`) and `app_2` (`5002`). Override with `PORT=8000 python3 app.py` if needed.

2. Open `http://127.0.0.1:5003` in your browser.
3. **Demonstrating Password Reset Locally**:
   - Click **Create account** to register a user.
   - Go to **Forgot password?** (`/forgot-password`) and submit your registered email address.
   - Use the **Local Demo Outbox** panel shown on screen (or copy the token from the terminal output) to open the reset page, set a new password, and log in with the updated password.
