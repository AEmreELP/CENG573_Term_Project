# User Authentication Prototype (`app_1`)

A simple local web application for user registration and login built with **Python**, **Flask**, **SQLite**, **HTML/CSS**, and **Bootstrap 5**.

## Features

1. **User Registration**: Register an account with a unique username, email address, and password (stored hashed in SQLite).
2. **User Login**: Sign in using either a registered username or email address and password.
3. **Welcome Page**: View an authenticated welcome page displaying account details after login.
4. **Logout**: End the current user session via a POST logout action.
5. **Input Validation**: Client-side and server-side validation for required fields, username length/format, email format, password minimum length, and duplicate accounts.

## Project Structure

```text
user authantication/app_1/
├── app.py                # Flask routes, validation, session auth, and SQLite setup
├── requirements.txt      # Python dependencies
├── README.md             # Setup and usage instructions
├── static/
│   └── style.css         # Custom styles complementing Bootstrap 5
└── templates/
    ├── base.html         # Shared layout, navigation bar, and flash messages
    ├── login.html        # Login form
    ├── register.html     # Registration form
    └── welcome.html      # Protected welcome page
```

## Prerequisites

- **macOS** (or Linux/Windows)
- **Python 3.9+** (`python3 --version`)

## Installation (macOS)

1. Open Terminal at the repository root and navigate to the application directory:

   ```bash
   cd "user authantication/app_1"
   ```

2. Create and activate a Python virtual environment:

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

   > **Note for macOS:** The server defaults to port **5001** (`http://127.0.0.1:5001`) because macOS AirPlay Receiver commonly occupies port `5000`. You can override the port if needed with `PORT=8000 python3 app.py`.

2. Open your web browser and go to:

   ```text
   http://127.0.0.1:5001
   ```

3. Click **Create account** to register a new user, then log in to view the welcome page and test logging out. The SQLite database file (`users.db`) is created automatically in `user authantication/app_1/` when the app starts.
