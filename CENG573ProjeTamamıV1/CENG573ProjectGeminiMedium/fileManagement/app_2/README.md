# File Sharing Web Application (`app_2`)

A simple user-authenticated file upload and sharing web application built with Python, Flask, SQLite, HTML, CSS, and Bootstrap 5.

## Features

1. **User Registration & Login**: Register with a username, email, and password (hashed using Werkzeug) and sign in with username or email.
2. **File Upload (`/upload`)**: Authenticated users can upload validated files (up to 10 MB, allowlisted extensions) stored locally inside `uploads/` with randomized server-side filenames.
3. **Share Files With Registered Users (`/files/<id>/share`)**: File owners can share any of their uploaded files with other registered users by username or email.
4. **Per-User Shared Files View (`/files`)**: Displays both **Files Shared With Me** (file name, owner, size, shared date, and download link) and **My Uploaded Files** (with recipient badges and sharing controls).
5. **Authorized Downloads (`/files/<id>/download`)**: Only the file owner or users with whom the file has been explicitly shared may download it; unauthorized requests return `403 Forbidden`.

## Project Structure

```text
fileManagement/app_2/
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
    ├── files.html
    ├── login.html
    └── register.html
```

## Prerequisites

- macOS with **Python 3.10+** installed (`python3 --version`)

## Installation (macOS)

1. Open Terminal and navigate to the application directory:

   ```bash
   cd fileManagement/app_2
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
