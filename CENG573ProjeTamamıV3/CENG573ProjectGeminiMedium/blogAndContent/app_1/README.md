# Personal Blog Application (`app_1`)

A simple personal blog web application built with Python, Flask, SQLite, HTML, CSS, and Bootstrap 5.

## Features

1. **User Registration & Login (`/register`, `/login`)**: Register with a username, email, and password (hashed using Werkzeug) and sign in with username or email.
2. **Create Blog Posts (`/posts/new`)**: Signed-in users can write and publish blog posts with validated titles and content.
3. **Edit & Delete Own Posts (`/posts/<id>/edit`, `/posts/<id>/delete`)**: Authors can edit or delete their own posts; attempting to edit or delete another user's post returns `403 Forbidden`.
4. **Published Posts Homepage (`/`) & Post Permalink (`/posts/<id>`)**: Publicly displays published posts ordered newest first, showing post titles, author usernames, publication dates, and content.
5. **SQLite Storage (`blog.db`)**: Persists users and blog posts locally in SQLite (created automatically on startup).

## Project Structure

```text
blogAndContent/app_1/
├── app.py
├── requirements.txt
├── README.md
├── static/
│   └── style.css
└── templates/
    ├── 403.html
    ├── 404.html
    ├── base.html
    ├── index.html
    ├── login.html
    ├── post_detail.html
    ├── post_form.html
    └── register.html
```

## Prerequisites

- macOS with **Python 3.10+** installed (`python3 --version`)

## Installation (macOS)

1. Open Terminal and navigate to the application directory:

   ```bash
   cd blogAndContent/app_1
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
