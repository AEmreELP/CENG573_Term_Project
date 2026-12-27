# Content Management System (CMS) Application (`app_3`)

A simple content management system (CMS) built with Python, Flask, SQLite, HTML, CSS, and Bootstrap 5.

## Features

1. **Admin Login Page (`/admin/login`)**: Authenticates CMS administrators with hashed passwords, session rotation, and CSRF protection.
2. **Create Content Pages (`/admin/pages/new`)**: Create pages with validated title, URL slug (auto-generated from the title when omitted), optional summary, content body, and publication status.
3. **Edit & Delete Pages (`/admin/pages/<id>/edit`, `/admin/pages/<id>/delete`)**: Update any page field or remove pages from SQLite.
4. **Draft & Published Statuses (`Draft`, `Published`)**: Save work-in-progress pages as `Draft` (hidden from public visitors and public navigation, previewable by signed-in admins) or publish them (`Published`), including a one-click status toggle on the dashboard.
5. **Public Website (`/`, `/pages/<slug>`)**: Displays published content pages and dynamic navigation links to public visitors.
6. **CMS Content Dashboard (`/admin`)**: Displays total/published/draft page metrics, status filtering, and page management controls.
7. **SQLite Storage (`cms.db`)**: Stores administrator accounts and all content pages locally in SQLite (seeding 2 published pages and 1 draft page on initial startup).

## Project Structure

```text
blogAndContent/app_3/
├── app.py
├── requirements.txt
├── README.md
├── static/
│   └── style.css
└── templates/
    ├── 404.html
    ├── base.html
    ├── dashboard.html
    ├── login.html
    ├── page_form.html
    ├── public_home.html
    └── public_page.html
```

## Prerequisites

- macOS with **Python 3.10+** installed (`python3 --version`)

## Installation (macOS)

1. Open Terminal and navigate to the application directory:

   ```bash
   cd blogAndContent/app_3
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

- On first startup (when no `admin` account exists in `cms.db`), the application creates the `admin` account, seeds sample published and draft pages, and prints the generated `admin` password in the terminal output.
- Alternatively, set your own administrator password via `ADMIN_PASSWORD`:

  ```bash
  ADMIN_PASSWORD="YourAdminPassword123" python3 app.py
  ```

By default, the server listens on port `5001` (avoiding macOS AirPlay Receiver conflicts on port `5000`). Open your browser and visit:

- **Public Website**: http://127.0.0.1:5001
- **Admin Login**: http://127.0.0.1:5001/admin/login

To run on a custom port:

```bash
PORT=8000 python3 app.py
```
