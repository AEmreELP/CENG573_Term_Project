# User Management REST API (`app_1`)

A user management JSON REST API built with Python, Flask, and SQLite, paired with an HTML, CSS, and Bootstrap 5 web console for testing CRUD requests and inspecting JSON responses.

## Features

1. **Create a User**: `POST /api/users` (also available at `POST /users`)
2. **Retrieve All Users**: `GET /api/users` (also available at `GET /users`)
3. **Retrieve a User by ID**: `GET /api/users/<id>` (also available at `GET /users/<id>`)
4. **Update User Information**: `PUT /api/users/<id>` or `PATCH /api/users/<id>` (also available at `/users/<id>`)
5. **Delete a User**: `DELETE /api/users/<id>` (also available at `DELETE /users/<id>`)
6. **SQLite Storage**: Stores user records (`id`, `username`, `email`, `full_name`, `created_at`, `updated_at`) locally in `users_api.db`.
7. **JSON Responses**: All REST API responses (including validation errors, conflicts, and not-found errors) are returned as `application/json`.

## Project Structure

```text
RestAPI/app_1/
├── app.py
├── requirements.txt
├── README.md
├── static/
│   └── style.css
└── templates/
    └── index.html
```

## Prerequisites

- macOS with **Python 3.10+** installed (`python3 --version`)

## Installation (macOS)

1. Open Terminal and navigate to the application directory:

   ```bash
   cd RestAPI/app_1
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

By default, the server listens on port `5001` (avoiding macOS AirPlay Receiver conflicts on port `5000`).

- **Bootstrap Web Interface**: http://127.0.0.1:5001
- **JSON REST API Base URL**: `http://127.0.0.1:5001/api/users`

To run on a custom port:

```bash
PORT=8000 python3 app.py
```

## Example `curl` Requests

```bash
# 1. Create a new user
curl -X POST http://127.0.0.1:5001/api/users \
  -H "Content-Type: application/json" \
  -d '{"username": "alice", "email": "alice@example.com", "full_name": "Alice Smith"}'

# 2. Retrieve all users
curl http://127.0.0.1:5001/api/users

# 3. Retrieve a user by ID
curl http://127.0.0.1:5001/api/users/1

# 4. Update user information
curl -X PUT http://127.0.0.1:5001/api/users/1 \
  -H "Content-Type: application/json" \
  -d '{"username": "alice", "email": "alice.new@example.com", "full_name": "Alice Johnson"}'

# 5. Delete a user
curl -X DELETE http://127.0.0.1:5001/api/users/1
```
