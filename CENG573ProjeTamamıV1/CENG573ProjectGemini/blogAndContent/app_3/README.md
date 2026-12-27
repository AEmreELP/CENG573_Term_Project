# Simple Content Management System Prototype (`app_3`)

A simple, functional Content Management System (CMS) built with **Python**, **Flask**, **SQLite**, **HTML/CSS**, and **Bootstrap 5**.

## Features

1. **Admin Login Page (`/admin/login`)**: Authenticates administrator accounts against hashed passwords in SQLite (`admin` / `admin123` pre-seeded on first run).
2. **Content Dashboard (`/admin`)**: Displays total, published, and draft page counts, status filter tabs (`All`, `Published`, `Draft`), and a responsive management table.
3. **Create Content Pages (`/admin/pages/new`)**: Allows administrators to create pages with a title, optional custom URL slug (auto-generated from the title if omitted), optional summary, content body, and publication status.
4. **Edit & Delete Pages (`/admin/pages/<id>/edit`, `POST /admin/pages/<id>/delete`)**: Allows modifying existing pages or deleting pages from SQLite.
5. **Draft & Published Statuses (`POST /admin/pages/<id>/status`)**: Supports saving pages as `draft` or `published`, with one-click status toggling from the CMS dashboard.
6. **Public Website (`GET /`, `GET /page/<slug>`)**: Displays only `published` pages on the public homepage and top navigation bar; `draft` pages return `404` to public visitors while allowing signed-in administrators to preview them.
7. **SQLite Storage (`cms.db`)**: Stores administrator accounts and content pages in SQLite.

## Project Structure

```text
blogAndContent/app_3/
├── app.py                     # Flask public & admin routes, validation, and SQLite setup
├── requirements.txt           # Python dependencies
├── README.md                  # Installation and execution instructions
├── static/
│   └── style.css              # Custom CMS layout, form, and responsive table styles
└── templates/
    ├── base.html              # Shared layout with dynamic published-pages navigation
    ├── public_home.html       # Public website listing published pages
    ├── public_page.html       # Public page view (and admin draft preview)
    ├── admin_login.html       # CMS administrator login page
    ├── admin_dashboard.html   # Content management dashboard
    ├── page_form.html         # Create and edit content page form
    └── 404.html               # Not-found error page
```

## Prerequisites

- **macOS** (or Linux/Windows)
- **Python 3.9+** (`python3 --version`)

## Installation (macOS)

1. Open Terminal at the repository root and navigate into `blogAndContent/app_3`:

   ```bash
   cd blogAndContent/app_3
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

   > **Note for macOS:** The server defaults to port **5015** (`http://127.0.0.1:5015`) to avoid macOS AirPlay Receiver on port `5000` and avoid port conflicts with the other prototype apps (`5001`–`5014`). Override with `PORT=8000 python3 app.py` if needed.

2. Open `http://127.0.0.1:5015` in your browser to browse published pages on the public site, or click **Admin Login** (`/admin/login`, `admin` / `admin123`) to open the CMS dashboard and create, edit, publish, unpublish, and delete pages.
