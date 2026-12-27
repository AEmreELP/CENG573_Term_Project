# Personal Blog (Flask + SQLite)

A simple local academic prototype of a blog.

- Register and log in (passwords are hashed)
- Logged-in users can create posts (title + content)
- Users can edit and delete **only their own** posts
- The homepage lists all published posts (newest first) with title, content, author and publication date
- Users and posts are stored in SQLite (`blog.db`, created automatically on first run)

Posts are published as soon as they are saved; there are no drafts. Visitors who are not logged in can read the homepage.

## Install (macOS)

```bash
cd blogAndContent/app_1
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## Run

```bash
python app.py
```

Open http://127.0.0.1:5012 in your browser.

## Using it

1. Click **Register**, create an account, then **Log in**.
2. Click **New post**, write a title and content, and press **Publish**.
3. Your posts show **Edit** and **Delete** buttons on the homepage. Edited posts show an "Edited" date.

## Details

- Validation: username 3-30 letters/digits/underscore; password at least 6 characters; post title up to 150 characters; post content up to 5000 characters.
- Every form carries a hidden token (CSRF protection); a form submitted without it is rejected.
- Trying to edit or delete someone else's post (even by typing the URL) gives a 403 page.
- Post text is escaped when displayed, so HTML typed into a post is shown as plain text.
- To reset everything, stop the app and delete `blog.db`.

Notes: Bootstrap loads from a CDN, so an internet connection is needed for styling.
Set the `SECRET_KEY` environment variable for anything beyond local use.
