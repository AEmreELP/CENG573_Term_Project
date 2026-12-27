# Task Management REST API (`app_3`)

A simple, functional REST API and web interface for task management built with **Python**, **Flask**, **SQLite**, **HTML/CSS**, and **Bootstrap 5**.

## Features

1. **Create a Task (`POST /api/tasks`)**: Validates `title`, optional `description`, and `status` (`pending`, `in_progress`, or `completed`), records an automatic `created_at` timestamp in SQLite (`tasks_api.db`), and returns `201 Created` in JSON format.
2. **Retrieve All Tasks (`GET /api/tasks`)**: Returns `200 OK` JSON with `count` and the `tasks` list.
3. **Retrieve a Task by ID (`GET /api/tasks/<id>`)**: Returns `200 OK` JSON for an existing task or `404 Not Found` JSON.
4. **Update Task Details (`PUT /api/tasks/<id>` or `PATCH /api/tasks/<id>`)**: Updates `title`, `description`, and/or `status` in SQLite and returns `200 OK` JSON.
5. **Delete a Task (`DELETE /api/tasks/<id>`)**: Removes a task from SQLite and returns `200 OK` JSON.
6. **Bootstrap Web Interface (`GET /`)**: Interactive task board, create/edit/lookup forms, and live JSON response inspector.
7. **Input Validation & JSON Errors**: Validates `application/json` payloads, non-empty string titles, optional string descriptions, and allowed status values (`400`, `404`, `415`).

*(Note: `/tasks` and `/tasks/<id>` are also supported as aliases for `/api/tasks` and `/api/tasks/<id>`.)*

## Project Structure

```text
user RestAPI/app_3/
├── app.py                # Flask JSON REST endpoints, validation, and SQLite persistence
├── requirements.txt      # Python dependencies
├── README.md             # Installation, execution, and API usage instructions
├── static/
│   └── style.css         # Custom form, JSON viewer, and responsive table styles
└── templates/
    └── index.html        # Bootstrap 5 task console and live JSON response inspector
```

## Prerequisites

- **macOS** (or Linux/Windows)
- **Python 3.9+** (`python3 --version`)

## Installation (macOS)

1. Open Terminal at the repository root and navigate into `user RestAPI/app_3`:

   ```bash
   cd "user RestAPI/app_3"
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

   > **Note for macOS:** The server defaults to port **5009** (`http://127.0.0.1:5009`) to avoid macOS AirPlay Receiver on port `5000` and avoid port conflicts with the other prototype apps (`5001`–`5008`). Override with `PORT=8000 python3 app.py` if needed.

2. **Web Interface**: Open `http://127.0.0.1:5009` in your browser to create, list, look up by ID, update, and delete tasks while inspecting the live JSON responses.

## Example `curl` Commands

- **Create a task (`POST`)**:
  ```bash
  curl -i -X POST http://127.0.0.1:5009/api/tasks \
    -H "Content-Type: application/json" \
    -d '{"title": "Write project report", "description": "Complete introduction and results", "status": "pending"}'
  ```

- **Retrieve all tasks (`GET`)**:
  ```bash
  curl -i http://127.0.0.1:5009/api/tasks
  ```

- **Retrieve a task by ID (`GET`)**:
  ```bash
  curl -i http://127.0.0.1:5009/api/tasks/1
  ```

- **Update task details (`PUT`)**:
  ```bash
  curl -i -X PUT http://127.0.0.1:5009/api/tasks/1 \
    -H "Content-Type: application/json" \
    -d '{"title": "Finalize project report", "description": "Ready for submission", "status": "completed"}'
  ```

- **Delete a task (`DELETE`)**:
  ```bash
  curl -i -X DELETE http://127.0.0.1:5009/api/tasks/1
  ```
