# File Upload App (Flask + SQLite)

A simple local academic prototype: upload files, list them (name, size, upload date), and download them.
Files are saved in the local `uploads/` folder; their metadata is stored in SQLite (`files.db`).
Both are created automatically on first run.

## Install (macOS)

```bash
cd fileManagement/app_1
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## Run

```bash
python app.py
```

Open http://127.0.0.1:5003 in your browser.

## Details

- Maximum upload size: 10 MB.
- Allowed types: txt, pdf, png, jpg, jpeg, gif, csv, doc, docx, xls, xlsx, zip (edit `ALLOWED_EXTENSIONS` in `app.py`).
- Files are stored under random names, so same-named uploads never overwrite each other; the original name is restored on download.
- No login: anyone who can reach the app can upload and download (fine for a local prototype).

Notes: Bootstrap loads from a CDN, so an internet connection is needed for styling.
