# Personal File Management Application (`app_3`)

A simple personal file and folder management web application built with Python, Flask, SQLite, HTML, CSS, and Bootstrap 5.

## Features

1. **User Sign In & Registration (`/login`, `/register`)**: Create an account and sign in to access an isolated personal file workspace.
2. **File Upload (`/upload`)**: Upload validated files (up to 10 MB, allowlisted extensions) to `Root (Unfiled)` or directly into a personal folder, stored safely in `uploads/` with randomized server-side filenames.
3. **Create Folders (`/folders`)**: Create named folders to organize files, with folder counts displayed in the sidebar.
4. **Move Files Between Folders (`/files/<id>/move`)**: Reassign any file between personal folders or back to `Root (Unfiled)`.
5. **Rename & Delete Files (`/files/<id>/rename`, `/files/<id>/delete`)**: Rename files (preserving their validated file extension) or permanently delete files from both SQLite and local disk storage.
6. **Dashboard (`/dashboard`)**: View all files, root files, or files inside a selected folder, and download uploaded files (`/files/<id>/download`).

## Project Structure

```text
fileManagement/app_3/
├── app.py
├── requirements.txt
├── README.md
├── uploads/
│   └── .gitkeep
├── static/
│   └── style.css
└── templates/
    ├── 403.html
    ├── base.html
    ├── dashboard.html
    ├── login.html
    └── register.html
```

## Prerequisites

- macOS with **Python 3.10+** installed (`python3 --version`)

## Installation (macOS)

1. Open Terminal and navigate to the application directory:

   ```bash
   cd fileManagement/app_3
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

By default, the server listens on port `5001` (avoiding macOS AirPlay Receiver conflicts on port `5000`). Open your browser and visit:

http://127.0.0.1:5001

To run on a custom port:

```bash
PORT=8000 python3 app.py
```
