# Simple CMS (Flask + SQLite)

A simple local academic prototype of a content management system.

- **Public website** (`/`): shows published pages, with a menu and a page for each one (`/page/<url-name>`)
- **Admin login** (`/admin/login`)
- **Dashboard** (`/admin`): counts, and a table of all pages with their status
- Administrators can **create, edit and delete** pages
- Each page is either **Draft** (hidden) or **Published** (visible on the website)
- All content is stored in SQLite (`cms.db`, created automatically on first run)

On first run the app inserts a default administrator and **3 demo pages** (2 published, 1 draft).

## Install (macOS)

```bash
cd blogAndContent/app_3
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## Run

```bash
python app.py
```

- Public site: http://127.0.0.1:5014
- Admin: http://127.0.0.1:5014/admin (or click **Admin** in the site's top bar)

## Admin login

| Username | Password |
|----------|----------|
| `admin` | `admin123` |

This default account is created the first time the database is set up. To use a different
password, set it before the first run (delete `cms.db` first if it already exists):

```bash
ADMIN_PASSWORD='my-secret' python app.py
```

## Try it

1. Log in at `/admin/login`.
2. Click **New page**, enter a title and content, keep **Draft**, and create it. It appears in the dashboard but not on the public site (its URL gives a 404).
3. Edit the page, set the status to **Published**, and save. It now appears in the public menu and on the home page.
4. Set it back to Draft to hide it again, or **Delete** it.

## Details

- Validation: title up to 150 characters; content up to 20,000 characters; URL name lowercase letters, digits and single hyphens, unique (a blank URL name is generated from the title).
- Content is plain text (line breaks are kept) and is escaped when displayed, so HTML typed into a page is shown as text, not run.
- Every form carries a hidden token (CSRF protection); a form submitted without it is rejected.
- All `/admin` pages except the login page require the administrator to be logged in. Passwords are stored hashed.
- To reset everything, stop the app and delete `cms.db`.

Notes: Bootstrap loads from a CDN, so an internet connection is needed for styling.
Set the `SECRET_KEY` environment variable for anything beyond local use.
