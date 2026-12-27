# User Management REST API (`app_1`)

A simple, functional REST API and web interface for user management built with **Python**, **Flask**, **SQLite**, **HTML/CSS**, and **Bootstrap 5**.

## Features

1. **Create a User (`POST /api/users`)**: Validates `username`, `email`, and optional `full_name`, stores the user in SQLite (`users_api.db`), and returns `201 Created` in JSON format.
2. **Retrieve All Users (`GET /api/users`)**: Returns `200 OK` JSON with `count` and the full `users` array.
3. **Retrieve a User by ID (`GET /api/users/<id>`)**: Returns `200 OK` JSON for an existing user or `404 Not Found` JSON.
4. **Update User Information (`PUT /api/users/<id>` or `PATCH /api/users/<id>`)**: Updates user fields in SQLite and returns `200 OK` JSON.
5. **Delete a User (`DELETE /api/users/<id>`)**: Removes the user from SQLite and returns `200 OK` JSON.
6. **Bootstrap Web Interface (`GET /`)**: Provides an accessible dashboard to create, list, fetch by ID, edit, and delete users while inspecting live JSON responses.
7. **Input Validation & JSON Errors**: Validates `application/json` payloads, data types, string lengths, email format, and duplicate `username`/`email` conflicts (`400`, `404`, `409`, `415`).

*(Note: `/users` and `/users/<id>` are also supported as aliases for `/api/users` and `/api/users/<id>`.)*

## Project Structure

```text
user RestAPI/app_1/
├── app.py                # Flask JSON REST endpoints, validation, and SQLite persistence
├── requirements.txt      # Python dependencies
├── README.md             # Installation, execution, and API usage instructions
├── static/
│   └── style.css         # Custom form, JSON viewer, and responsive table styles
└── templates/
    └── index.html        # Bootstrap 5 CRUD console and live JSON response inspector
```

## Prerequisites

- **macOS** (or Linux/Windows)
- **Python 3.9+** (`python3 --version`)

## Installation (macOS)

1. Open Terminal at the repository root and navigate into `user RestAPI/app_1`:

   ```bash
   cd "user RestAPI/app_1"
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

   > **Note for macOS:** The server defaults to port **5007** (`http://127.0.0.1:5007`) to avoid macOS AirPlay Receiver on port `5000` and avoid port conflicts with the other prototype apps (`5001`–`5006`). Override with `PORT=8000 python3 app.py` if needed.

2. **Web Interface**: Open `http://127.0.0.1:5007` in your browser to test all CRUD operations visually and inspect the returned JSON payloads.

## Example `curl` Commands

- **Create a user (`POST`)**:
  ```bash
  curl -i -X POST http://127.0.0.1:5007/api/users \
    -H "Content-Type: application/json" \
    -d '{"username": "alice", "email": "alice@example.com", "full_name": "Alice Smith"}'
  ```

- **Retrieve all users (`GET`)**:
  ```bash
  curl -i http://127.0.0.1:5007/api/users
  ```

- **Retrieve a user by ID (`GET`)**:
  ```bash
  curl -i http://127.0.0.1:5007/api/users/1
  ```

- **Update a user (`PUT`)**:
  ```bash
  curl -i -X PUT http://127.0.0.1:5007/api/users/1 \
    -H "Content-Type: application/json" \
    -d '{"username": "alice_updated", "email": "alice.new@example.com", "full_name": "Alice Kaya"}'
  ```

- **Delete a user (`DELETE`)**:
  ```bash
  curl -i -X DELETE http://127.0.0.1:5007/api/users/1
  ```
