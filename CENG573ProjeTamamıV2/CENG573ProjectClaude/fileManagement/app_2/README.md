# File Sharing App (Flask + SQLite)

A simple local academic prototype: register, log in, upload files, share them with other
registered users, and download files shared with you.
Files are saved in the local `uploads/` folder; users, file metadata and shares are in SQLite (`sharing.db`).
Both are created automatically on first run.

## Install (macOS)

```bash
cd fileManagement/app_2
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## Run

```bash
python app.py
```

Open http://127.0.0.1:5004 in your browser.

## Try it

1. Register two users (e.g. `alice` and `bob`) and log in as `alice`.
2. Upload a file, then type `bob` in the "Share with user" box and click **Share**.
3. Log out, log in as `bob`: the file appears under **Shared with me** and can be downloaded.

## Details

- Only the owner or a user the file was shared with can download a file; others get a 404 page.
- Only the owner can share a file. Sharing is by username.
- Maximum upload size 10 MB; allowed types: txt, pdf, png, jpg, jpeg, gif, csv, doc, docx, xls, xlsx, zip (edit `ALLOWED_EXTENSIONS` in `app.py`).
- Files are stored under random names; the original name is restored on download.

Notes: Bootstrap loads from a CDN, so an internet connection is needed for styling.
Set the `SECRET_KEY` environment variable for anything beyond local use.
