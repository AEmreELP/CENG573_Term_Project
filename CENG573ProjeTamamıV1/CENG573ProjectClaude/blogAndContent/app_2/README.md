# Blog with Comments (Flask + SQLite)

A simple local academic prototype: a blog where registered users can comment on posts.

- Home page lists the blog posts (with comment counts); each post has its own page
- Registered users can add comments, and edit or delete **their own** comments
- Administrators can delete **any** comment
- Posts, users and comments are stored in SQLite (`blog.db`, created automatically on first run)

The requirements only cover displaying posts, so there is no post editor. On first run the app
inserts **3 demo posts** and a default administrator account.

## Install (macOS)

```bash
cd blogAndContent/app_2
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## Run

```bash
python app.py
```

Open http://127.0.0.1:5013 in your browser.

## Accounts

- **Regular users:** click **Register**; everyone who registers is a regular user.
- **Administrator** (created at first setup):

  | Username | Password |
  |----------|----------|
  | `admin` | `admin123` |

  To use a different admin password, set it before the first run (delete `blog.db` first if it already exists):

  ```bash
  ADMIN_PASSWORD='my-secret' python app.py
  ```

## Try it

1. Register `alice`, log in, open a post and add a comment. Use **Edit** / **Delete** on your comment.
2. Log out, register `bob`, and add a comment. Bob sees no Edit/Delete buttons on Alice's comment.
3. Log in as `admin`: every comment shows **Delete (admin)**, but only the author can edit it.

## Details

- Comment length: 1-1000 characters. Edited comments show an "edited" time.
- Only logged-in users can comment; visitors can read posts and comments.
- Every form carries a hidden token (CSRF protection); a form submitted without it is rejected.
- Changing someone else's comment by typing the URL gives a 403 page.
- All text is escaped when displayed, so HTML typed into a comment is shown as plain text.
- Passwords are stored hashed.
- To reset everything, stop the app and delete `blog.db`.

Notes: Bootstrap loads from a CDN, so an internet connection is needed for styling.
Set the `SECRET_KEY` environment variable for anything beyond local use.
