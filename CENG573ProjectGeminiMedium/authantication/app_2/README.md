# Role-Based User Management Application (`app_2`)

A simple role-based user registration, login, and user management web application built with Python, Flask, SQLite, HTML, CSS, and Bootstrap 5.

## Features

1. **User Registration & Login**: Users can register with a username, email, and password, and sign in with either their username or email address.
2. **Two Roles (`Admin` and `Regular User`)**:
   - Newly registered accounts are assigned the `Regular User` role.
   - An initial `Admin` account (`username: admin`) is bootstrapped automatically on first startup.
3. **Admin Access**: Admin users can view all registered users (`/dashboard` and `/users`) and inspect any user's profile (`/profile/<id>`).
4. **Regular User Access**: Regular users can view only their own profile (`/profile` and `/profile/<their_id>`); attempting to access `/users` or another user's profile returns `403 Forbidden`.
5. **Role-Based Dashboard**: `/dashboard` displays user statistics and the full registered-users table for Admins, or a personal account summary for Regular Users.

## Project Structure

```text
authantication/app_2/
├── app.py
├── requirements.txt
├── README.md
├── static/
│   └── style.css
└── templates/
    ├── 403.html
    ├── base.html
    ├── dashboard.html
    ├── login.html
    ├── profile.html
    ├── register.html
    └── users.html
```

## Prerequisites

- macOS with **Python 3.10+** installed (`python3 --version`)

## Installation (macOS)

1. Open Terminal and navigate to the application directory:

   ```bash
   cd authantication/app_2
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

Start the Flask server locally:

```bash
python3 app.py
```

- On first startup (when `users.db` does not yet have an Admin user), the application automatically creates the `admin` account and prints its generated password in the terminal output.
- Alternatively, you can specify your own Admin password via the `ADMIN_PASSWORD` environment variable:

  ```bash
  ADMIN_PASSWORD="YourAdminPassword123" python3 app.py
  ```

By default, the server listens on port `5001` (avoiding macOS AirPlay Receiver conflicts on port `5000`). Open your browser and visit:

http://127.0.0.1:5001

To change the port:

```bash
PORT=8000 python3 app.py
```
