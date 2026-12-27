# Personal File Management Prototype (`app_3`)

A simple, functional personal file management web application built with **Python**, **Flask**, **SQLite**, **HTML/CSS**, and **Bootstrap 5**.

## Features

1. **User Login (& Registration)**: Log in immediately with the pre-seeded local account (`demo` / `demo123`) or create separate user accounts (`/register`), with strict per-user isolation of folders and files.
2. **Upload Files**: Upload personal files into `Root (Unfiled)` or directly into any user-created folder; files are stored locally in `uploads/` and tracked in SQLite (`filemanager.db`).
3. **Create Folders**: Create named personal folders with automatic duplicate and character validation.
4. **Move Files Between Folders**: Reassign any file between `Root (Unfiled)` and any personal folder directly from the dashboard.
5. **Rename & Delete Files**: Rename files (updating download filenames) or delete files (removing both the SQLite record and the physical file on disk).
6. **Simple Dashboard**: Displays personal folders (with file counts and click-to-filter navigation), file metadata (name, folder, size, upload date), download links, and management controls on a single dashboard.

## Project Structure

```text
user fileManagement/app_3/
├── app.py                # Flask routes, SQLite schema (users, folders, files), and file actions
├── requirements.txt      # Python dependencies
├── README.md             # Installation and execution instructions
├── uploads/              # Created automatically to store uploaded files locally
├── static/
│   └── style.css         # Custom dashboard and accessible form styles
└── templates/
    ├── base.html         # Shared layout and navigation bar
    ├── login.html        # Login page (notes demo credentials)
    ├── register.html     # Account registration page
    ├── dashboard.html    # Folders sidebar, upload panel, and file management dashboard
    └── error.html        # Error page for 403 Forbidden and 404 Not Found
```

## Prerequisites

- **macOS** (or Linux/Windows)
- **Python 3.9+** (`python3 --version`)

## Installation (macOS)

1. Open Terminal at the repository root and navigate into `user fileManagement/app_3`:

   ```bash
   cd "user fileManagement/app_3"
   ```

2. Create and activate a virtual environment:

   ```bash
   python3 -m venv venv
   source venv/bin/activate
   ```

3. Install the dependencies:

   ```bash
   pip install -r requirements.txt
   ```

## Running the Application

1. Start the Flask server:

   ```bash
   python3 app.py
   ```

   > **Note for macOS:** The server defaults to port **5006** (`http://127.0.0.1:5006`) to avoid macOS AirPlay Receiver on port `5000` and avoid port conflicts with the other prototype apps (`5001`–`5005`). Override with `PORT=8000 python3 app.py` if needed.

2. Open `http://127.0.0.1:5006` in your browser.
3. Log in with the pre-created demo account (`demo` / `demo123`) — or click **Create an account** — to create folders, upload files, move files between folders, rename files, and delete files on the dashboard.
