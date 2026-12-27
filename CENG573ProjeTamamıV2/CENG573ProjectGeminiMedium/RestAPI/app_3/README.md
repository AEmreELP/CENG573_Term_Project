# Task Management REST API (`app_3`)

A task management JSON REST API built with Python, Flask, and SQLite, paired with an HTML, CSS, and Bootstrap 5 web console for testing CRUD requests and inspecting JSON responses.

## Features

1. **Create a Task**: `POST /api/tasks` (also available at `POST /tasks`)
2. **Retrieve All Tasks**: `GET /api/tasks` (optional `?status=pending|in_progress|completed`; also available at `GET /tasks`)
3. **Retrieve a Task by ID**: `GET /api/tasks/<id>` (also available at `GET /tasks/<id>`)
4. **Update Task Details**: `PUT /api/tasks/<id>` or `PATCH /api/tasks/<id>` (also available at `/tasks/<id>`)
5. **Delete a Task**: `DELETE /api/tasks/<id>` (also available at `DELETE /tasks/<id>`)
6. **Task Attributes**: Stores `title`, `description`, `status` (`pending`, `in_progress`, `completed`), and `creation_date` (plus `id` and `updated_at`) locally in SQLite (`tasks_api.db`).
7. **JSON Responses**: All REST API responses (including validation and not-found errors) are returned as `application/json`.

## Project Structure

```text
RestAPI/app_3/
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
   cd RestAPI/app_3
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
- **JSON REST API Base URL**: `http://127.0.0.1:5001/api/tasks`

To run on a custom port:

```bash
PORT=8000 python3 app.py
```

## Example `curl` Requests

```bash
# 1. Create a task
curl -X POST http://127.0.0.1:5001/api/tasks \
  -H "Content-Type: application/json" \
  -d '{"title": "Finish report", "description": "Draft sections 1-3", "status": "pending"}'

# 2. Retrieve all tasks
curl http://127.0.0.1:5001/api/tasks

# 3. Retrieve a task by ID
curl http://127.0.0.1:5001/api/tasks/1

# 4. Update task details
curl -X PUT http://127.0.0.1:5001/api/tasks/1 \
  -H "Content-Type: application/json" \
  -d '{"status": "in_progress", "description": "Draft sections 1-4"}'

# 5. Delete a task
curl -X DELETE http://127.0.0.1:5001/api/tasks/1
```
