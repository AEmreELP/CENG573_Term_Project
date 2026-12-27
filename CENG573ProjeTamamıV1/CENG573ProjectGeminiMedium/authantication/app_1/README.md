# User Registration and Login Application (`app_1`)

A simple, local user registration and login web application built with Python, Flask, SQLite, HTML, CSS, and Bootstrap 5.

## Features

1. **User Registration**: Register with a unique username, email address, and password (hashed using Werkzeug before saving).
2. **User Login**: Sign in using either a registered username or email address and password.
3. **Welcome Page**: View an authenticated welcome page displaying account details after logging in.
4. **Logout**: End the active session and return to the sign-in screen.
5. **SQLite Storage**: Persist user accounts locally in `users.db` (created automatically on first run).

## Project Structure

```text
authantication/app_1/
├── app.py
├── requirements.txt
├── README.md
├── static/
│   └── style.css
└── templates/
    ├── base.html
    ├── login.html
    ├── register.html
    └── welcome.html
```

## Prerequisites

- macOS with **Python 3.10+** installed (`python3 --version`)

## Installation (macOS)

1. Open Terminal and navigate to the application directory:

   ```bash
   cd authantication/app_1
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
