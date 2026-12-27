# File Sharing Web Application (`app_2`)

A simple, functional web application for user authentication, file uploads, user-to-user file sharing, and authorized downloads built with **Python**, **Flask**, **SQLite**, **HTML/CSS**, and **Bootstrap 5**.

## Features

1. **User Registration & Login**: Register with a username, email, and hashed password, then log in using either username or email.
2. **File Upload**: Upload files into the local `uploads/` directory with collision-safe filenames while recording metadata in SQLite (`fileshare.db`).
3. **Share Files with Registered Users**: Select any file you uploaded and share it with another registered user by their username or email address.
4. **View Shared Files**: Each user's dashboard displays a dedicated **Files Shared With Me** table (file name, sender username, formatted size, and shared date) alongside **My Uploaded Files** (including recipient badges).
5. **Authorized File Downloads**: Only the file owner and users with whom the file has been explicitly shared can download `/download/<id>`; unauthorized requests receive `403 Forbidden`.
6. **Input Validation**: Validates registration/login fields, missing or 0-byte uploads, file size (`16 MB` max), blocked executable extensions, self-sharing, unknown recipients, and duplicate shares.

## Project Structure

```text
user fileManagement/app_2/
├── app.py                # Flask routes, SQLite schema (users, files, file_shares), and permissions
├── requirements.txt      # Python dependencies
├── README.md             # Installation and execution instructions
├── uploads/              # Created automatically to store uploaded files locally
├── static/
│   └── style.css         # Custom form and responsive table styles
└── templates/
    ├── base.html         # Shared layout and navigation bar
    ├── register.html     # Registration form
    ├── login.html        # Login form
    ├── dashboard.html    # Upload form, share form, Shared With Me, and My Uploaded Files
    └── error.html        # Error view for 403 Forbidden and 404 Not Found
```

## Prerequisites

- **macOS** (or Linux/Windows)
- **Python 3.9+** (`python3 --version`)

## Installation (macOS)

1. Open Terminal at the repository root and navigate into `user fileManagement/app_2`:

   ```bash
   cd "user fileManagement/app_2"
   ```

2. Create and activate a virtual environment:

   ```bash
   python3 -m venv venv
   source venv/bin/activate
   ```

3. Install the required dependencies:

   ```bash
   pip install -r requirements.txt
   ```

## Running the Application

1. Start the Flask server:

   ```bash
   python3 app.py
   ```

   > **Note for macOS:** The server defaults to port **5005** (`http://127.0.0.1:5005`) to avoid macOS AirPlay Receiver on port `5000` and avoid port conflicts with the other prototype apps (`5001`–`5004`). Override with `PORT=8000 python3 app.py` if needed.

2. Open `http://127.0.0.1:5005` in your browser:
   - Register two accounts (e.g., `alice` and `bob`).
   - Log in as `alice`, upload a file, and share it with `bob`.
   - Log out and log in as `bob` to view the file under **Files Shared With Me** and download it.
