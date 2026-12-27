# Role-Based User Management (Flask + SQLite)

A simple local academic prototype with two roles: **Admin** and **Regular User**.

- Register and log in (passwords are hashed, data stored in `users.db`, created automatically).
- Admins: see an admin dashboard and the list of all registered users.
- Regular users: see their own dashboard and only their own profile.

**Role assignment:** the first account registered becomes the Admin; all later accounts are Regular Users.
To reset, stop the app and delete `users.db`.

## Install (macOS)

```bash
cd "user authantication/app_2"
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## Run

```bash
python app.py
```

Open http://127.0.0.1:5001 in your browser.

## Try it

1. Register the first user (becomes Admin), then log in.
2. Log out, register a second user (Regular User), and log in.
3. The regular user cannot open `/users` (403 Access denied).

Notes: Bootstrap loads from a CDN, so an internet connection is needed for styling.
Set the `SECRET_KEY` environment variable for anything beyond local use.
