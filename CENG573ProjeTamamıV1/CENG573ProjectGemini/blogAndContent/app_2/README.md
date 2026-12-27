# Blog Application with Comment System (`app_2`)

A simple, functional blog and comment moderation web application built with **Python**, **Flask**, **SQLite**, **HTML/CSS**, and **Bootstrap 5**.

## Features

1. **Display Blog Posts (`GET /`, `GET /posts/<id>`)**: Displays blog posts with titles, authors, publication dates, and content, plus allows signed-in users to publish new posts (`/posts/new`).
2. **Add Comments (`POST /posts/<id>/comments`)**: Registered users can submit comments directly under any post.
3. **Inline Comment Threads**: Comments are displayed directly beneath each post on both the homepage and individual post pages, showing commenter username, role badge (when Admin), creation/edit timestamps, and comment text.
4. **Edit & Delete Own Comments (`/comments/<id>/edit`, `POST /comments/<id>/delete`)**: Regular users can edit and delete only their own comments (`403 Forbidden` on other users' comments).
5. **Administrator Moderation**: Administrator accounts (`role = 'admin'`) can delete **any** comment across all posts.
6. **SQLite Storage (`blog_comments.db`)**: Stores `users`, `posts`, and `comments` in SQLite (pre-seeding demo accounts `admin` / `admin123` and `alice` / `alice123` plus sample posts and comments when empty).

## Project Structure

```text
blogAndContent/app_2/
├── app.py                     # Flask routes, auth, comment CRUD, and role permissions
├── requirements.txt           # Python dependencies
├── README.md                  # Installation and execution instructions
├── static/
│   └── style.css              # Custom blog, comment card, and form styles
└── templates/
    ├── base.html              # Shared layout, navigation bar, and flash messages
    ├── index.html             # Blog posts feed with inline comment threads
    ├── post_detail.html       # Single post view with comments
    ├── _comments_block.html   # Reusable comment list and add-comment form partial
    ├── edit_comment.html      # Comment edit form
    ├── new_post.html          # New blog post form
    ├── login.html             # Login page (lists demo credentials)
    ├── register.html          # User registration page
    └── error.html             # 403 Forbidden and 404 Not Found error page
```

## Prerequisites

- **macOS** (or Linux/Windows)
- **Python 3.9+** (`python3 --version`)

## Installation (macOS)

1. Open Terminal at the repository root and navigate into `blogAndContent/app_2`:

   ```bash
   cd blogAndContent/app_2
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

   > **Note for macOS:** The server defaults to port **5014** (`http://127.0.0.1:5014`) to avoid macOS AirPlay Receiver on port `5000` and avoid port conflicts with the other prototype apps (`5001`–`5013`). Override with `PORT=8000 python3 app.py` if needed.

2. Open `http://127.0.0.1:5014` in your browser:
   - Register a new user account (or log in as `alice` / `alice123`) to add, edit, and delete your own comments.
   - Log in as `admin` / `admin123` to test deleting any user's comment as an administrator.
