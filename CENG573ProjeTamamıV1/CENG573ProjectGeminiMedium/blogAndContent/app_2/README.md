# Blog Application with Comment System (`app_2`)

A blog and community comment web application built with Python, Flask, SQLite, HTML, CSS, and Bootstrap 5.

## Features

1. **Display Blog Posts (`/`, `/posts/<id>`)**: Displays blog posts (seeded with 3 initial articles on first startup, plus `/posts/new` for logged-in authors) with titles, authors, publication dates, and content.
2. **Add Comments (`POST /posts/<id>/comments`)**: Registered users can sign in and post validated comments on any blog entry.
3. **Display Comments Under Each Post**: Comments are displayed directly underneath each blog post on both the homepage (`/`) and the post detail page (`/posts/<id>`).
4. **Edit & Delete Own Comments (`/comments/<id>/edit`, `/comments/<id>/delete`)**: Registered users can edit or delete their own comments; editing or deleting another user's comment returns `403 Forbidden`.
5. **Administrator Moderation**: Administrators (`Admin` role) can delete any comment across all posts.
6. **SQLite Storage (`blog_comments.db`)**: Persists users, blog posts, and comments locally in SQLite.

## Project Structure

```text
blogAndContent/app_2/
├── app.py
├── requirements.txt
├── README.md
├── static/
│   └── style.css
└── templates/
    ├── 403.html
    ├── 404.html
    ├── base.html
    ├── comment_edit.html
    ├── index.html
    ├── login.html
    ├── post_detail.html
    ├── post_new.html
    └── register.html
```

## Prerequisites

- macOS with **Python 3.10+** installed (`python3 --version`)

## Installation (macOS)

1. Open Terminal and navigate to the application directory:

   ```bash
   cd blogAndContent/app_2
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

- On first startup (when no `Admin` account exists in `blog_comments.db`), the application automatically creates the `admin` account, seeds 3 initial blog posts, and prints the generated `admin` password in the terminal output.
- Alternatively, you can specify your own administrator password via `ADMIN_PASSWORD`:

  ```bash
  ADMIN_PASSWORD="YourAdminPassword123" python3 app.py
  ```

By default, the server listens on port `5001` (avoiding macOS AirPlay Receiver conflicts on port `5000`). Open your browser and visit:

http://127.0.0.1:5001

To run on a custom port:

```bash
PORT=8000 python3 app.py
```
