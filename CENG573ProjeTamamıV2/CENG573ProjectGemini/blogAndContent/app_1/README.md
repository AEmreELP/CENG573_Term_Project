# Personal Blog Application Prototype (`app_1`)

A simple, functional personal blog web application built with **Python**, **Flask**, **SQLite**, **HTML/CSS**, and **Bootstrap 5**.

## Features

1. **User Registration & Login (`/register`, `/login`, `POST /logout`)**: Register with a username, email, and hashed password, then sign in using either username or email.
2. **Homepage Feed (`GET /`) & Post Detail (`GET /posts/<id>`)**: Displays published blog posts ordered newest-first with **post titles**, **content**, **author usernames**, and **publication dates** (`published_at`).
3. **Create Blog Posts (`/posts/new`)**: Allows authenticated users to write and publish new blog posts.
4. **Edit & Delete Own Posts (`/posts/<id>/edit`, `POST /posts/<id>/delete`)**: Authors can edit or delete their own posts; requests from other users receive `403 Forbidden`.
5. **SQLite Storage (`blog.db`)**: Stores `users` and `posts` in SQLite (automatically seeding a sample author `demo_author` / `demo123` and two welcome posts on first run when empty).
6. **Input Validation**: Validates registration/login fields, CSRF tokens, non-empty post titles (`<= 150` chars), and non-empty post content (`<= 20,000` chars).

## Project Structure

```text
blogAndContent/app_1/
├── app.py                   # Flask routes, auth, post CRUD, ownership checks, and SQLite setup
├── requirements.txt         # Python dependencies
├── README.md                # Installation and execution instructions
├── static/
│   └── style.css            # Custom blog layout and accessible form styles
└── templates/
    ├── base.html            # Shared layout, navigation bar, and flash messages
    ├── index.html           # Published posts homepage feed
    ├── post_detail.html     # Individual post view
    ├── post_form.html       # Create and edit post form
    ├── login.html           # Login page
    ├── register.html        # Registration page
    └── error.html           # 403 Forbidden and 404 Not Found error page
```

## Prerequisites

- **macOS** (or Linux/Windows)
- **Python 3.9+** (`python3 --version`)

## Installation (macOS)

1. Open Terminal at the repository root and navigate into `blogAndContent/app_1`:

   ```bash
   cd blogAndContent/app_1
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

   > **Note for macOS:** The server defaults to port **5013** (`http://127.0.0.1:5013`) to avoid macOS AirPlay Receiver on port `5000` and avoid port conflicts with the other prototype apps (`5001`–`5012`). Override with `PORT=8000 python3 app.py` if needed.

2. Open `http://127.0.0.1:5013` in your browser to read published posts, register or log in (e.g., `demo_author` / `demo123`), publish new blog posts, and edit or delete your own posts.
