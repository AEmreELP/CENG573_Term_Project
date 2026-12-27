# Role-Based User Management Prototype (`app_2`)

A simple, functional web application for role-based user registration, authentication, and access control built with **Python**, **Flask**, **SQLite**, **HTML/CSS**, and **Bootstrap 5**.

## Features

1. **Registration & Login**: Users can register with a username, email, password, and role, then log in using either their username or email address.
2. **Two Roles**: Supports **Regular User** and **Admin** roles stored in SQLite (`users.db`) alongside hashed passwords.
3. **Role-Based Dashboard (`/dashboard`)**:
   - **Admin Dashboard**: Displays user statistics (total users, admins, regular users) and a directory of all registered users with links to view any user's profile.
   - **Regular User Dashboard**: Displays only the signed-in user's own profile summary and personal actions.
4. **Access Control Enforcement**:
   - **Admin** users can access `/users` (all registered users) and `/users/<id>` for any account.
   - **Regular Users** can access `/profile` (and their own `/users/<id>`), while requests to `/users` or another user's `/users/<id>` return `403 Forbidden`.
5. **Input Validation**: Client-side and server-side checks for required fields, username length/format, email format, minimum password length, valid role selection, and duplicate accounts.

## Project Structure

```text
user authantication/app_2/
├── app.py                     # Flask app, SQLite schema, auth, and role decorators
├── requirements.txt           # Python dependencies
├── README.md                  # Installation and execution instructions
├── static/
│   └── style.css              # Custom form & responsive table styles
└── templates/
    ├── base.html              # Shared layout and role-aware navigation bar
    ├── register.html          # Registration form with role selection
    ├── login.html             # Login form
    ├── dashboard.html         # Admin vs. Regular User dashboard
    ├── users.html             # Admin-only directory of all registered users
    ├── _users_table.html      # Reusable responsive table partial
    ├── profile.html           # User profile view
    └── 403.html               # Access-denied page for unauthorized role requests
```

## Prerequisites

- **macOS** (or Linux/Windows)
- **Python 3.9+** (`python3 --version`)

## Installation (macOS)

1. Open Terminal at the repository root and enter the application folder:

   ```bash
   cd "user authantication/app_2"
   ```

2. Create and activate a virtual environment:

   ```bash
   python3 -m venv venv
   source venv/bin/activate
   ```

3. Install the dependencies:

   ```bash
   pip install -r requirements.txt
   ```

## Running the Application

1. Start the local Flask server:

   ```bash
   python3 app.py
   ```

   > **Note for macOS:** The server defaults to port **5002** (`http://127.0.0.1:5002`) so it avoids macOS AirPlay Receiver on port `5000` and can run alongside `app_1` (`5001`). Set `PORT=8000 python3 app.py` to use a custom port.

2. Open `http://127.0.0.1:5002` in your browser.
3. Click **Create account** to register:
   - Register one account with the **Admin** role to inspect the Admin Dashboard and view all registered users.
   - Register a second account with the **Regular User** role to verify the User Dashboard and confirm that only your own profile is accessible.
