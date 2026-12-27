# File Upload Web Application (`app_1`)

A simple, functional web application for uploading, listing, and downloading files built with **Python**, **Flask**, **SQLite**, **HTML/CSS**, and **Bootstrap 5**.

## Features

1. **File Upload**: Upload files through an accessible HTML form (`multipart/form-data`) with CSRF protection.
2. **Local Directory Storage**: Stores uploaded files safely inside the local `uploads/` directory using collision-free filenames.
3. **SQLite Metadata Database**: Tracks each file's original name, stored filename, exact byte size, MIME type, and upload timestamp in `files.db`.
4. **Uploaded Files List**: Displays all uploaded files with their **file name**, **formatted size** (`B` / `KB` / `MB`), and **upload date**.
5. **File Download**: Downloads any uploaded file (`/download/<id>`) as an attachment with its original filename.
6. **Input Validation**: Validates missing selections, 0-byte empty files, maximum upload size (`16 MB`), filename length/path characters, and blocked executable extensions (`.exe`, `.bat`, `.cmd`, `.com`, `.scr`, `.msi`, `.dll`).

## Project Structure

```text
user fileManagement/app_1/
├── app.py                # Flask routes, SQLite metadata schema, validation, and downloads
├── requirements.txt      # Python dependencies
├── README.md             # Installation and execution instructions
├── uploads/              # Created automatically to store uploaded files locally
├── static/
│   └── style.css         # Custom form and responsive table styles
└── templates/
    ├── base.html         # Shared page layout and flash notifications
    ├── index.html        # File upload form and uploaded-files table
    └── 404.html          # Not-found error page for invalid file IDs
```

## Prerequisites

- **macOS** (or Linux/Windows)
- **Python 3.9+** (`python3 --version`)

## Installation (macOS)

1. Open Terminal at the repository root and navigate to the application directory:

   ```bash
   cd "user fileManagement/app_1"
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

1. Start the local Flask server:

   ```bash
   python3 app.py
   ```

   > **Note for macOS:** The server defaults to port **5004** (`http://127.0.0.1:5004`) to avoid macOS AirPlay Receiver on port `5000` and avoid port collisions with the other prototype apps (`5001`–`5003`). Set `PORT=8000 python3 app.py` to choose another port.

2. Open `http://127.0.0.1:5004` in your browser to upload files, inspect their names, sizes, and upload timestamps, and download them.
