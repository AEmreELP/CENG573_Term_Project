# File Upload Web Application (`app_1`)

A simple file upload, directory listing, and download web application built with Python, Flask, SQLite, HTML, CSS, and Bootstrap 5.

## Features

1. **File Upload (`/upload`)**: Upload files with filename sanitization (`secure_filename`), extension allowlist validation, empty-file rejection, and a 10 MB size limit.
2. **Local Directory Storage (`uploads/`)**: Saves uploaded files inside the local `uploads/` directory using randomized server-side filenames to avoid collisions and path traversal.
3. **SQLite Metadata (`files.db`)**: Records the original filename, stored filename, file size in bytes, and UTC upload timestamp.
4. **Uploaded Files Table (`/`)**: Lists all uploaded files with their file names, formatted sizes, upload dates, and download buttons.
5. **File Download (`/files/<id>/download`)**: Serves uploaded files safely as attachments with their original filename.

## Project Structure

```text
fileManagement/app_1/
├── app.py
├── requirements.txt
├── README.md
├── uploads/
│   └── .gitkeep
├── static/
│   └── style.css
└── templates/
    ├── base.html
    └── index.html
```

## Prerequisites

- macOS with **Python 3.10+** installed (`python3 --version`)

## Installation (macOS)

1. Open Terminal and navigate to the application directory:

   ```bash
   cd fileManagement/app_1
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
