# Personal File Manager (Flask + SQLite)

A simple local academic prototype: log in, upload files, create folders, move files between
folders, rename and delete files, all from one dashboard. Each user sees only their own files.
Files are saved in the local `uploads/` folder; users, folders and file info are in SQLite
(`filemanager.db`). Both are created automatically on first run.

## Install (macOS)

```bash
cd fileManagement/app_3
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## Run

```bash
python app.py
```

Open http://127.0.0.1:5005 in your browser. Click **Register** first to create an account, then log in.

## Using the dashboard

- **Folders** (left): click one to open it, or use the box to create a new one. The badge shows how many files it holds.
- **Upload**: uploads into the folder currently open (or the top level).
- **Rename**: type a new name (must keep an allowed extension) and press Rename.
- **Move**: pick a folder (or Top level) and press Move.
- **Delete**: removes the file from disk and the database after a confirmation.
- Click a file name to download it.

## Details

- Folders are one level deep (no nested folders); folder names are unique per user.
- Maximum upload size 10 MB; allowed types: txt, pdf, png, jpg, jpeg, gif, csv, doc, docx, xls, xlsx, zip (edit `ALLOWED_EXTENSIONS` in `app.py`).
- Files are stored under random names; the display name lives only in the database, so renaming and moving never touch the file on disk.

Notes: Bootstrap loads from a CDN, so an internet connection is needed for styling.
Set the `SECRET_KEY` environment variable for anything beyond local use.
