# Task Management REST API (Flask + SQLite)

A simple local academic prototype: a JSON REST API to create, list, read, update and delete tasks.
Each task has a title, description, status and creation date.
Data is stored in SQLite (`tasks.db`, created automatically on first run).

This is an API only (JSON responses), so there is no HTML/Bootstrap interface.

## Install (macOS)

```bash
cd "user RestAPI/app_3"
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## Run

```bash
python app.py
```

The API listens on http://127.0.0.1:5008.

## Endpoints

| Method | URL | Description | Success |
|--------|-----|-------------|---------|
| POST | `/tasks` | Create a task (`title` required) | 201 |
| GET | `/tasks` | List all tasks | 200 |
| GET | `/tasks/<id>` | Get one task | 200 |
| PUT / PATCH | `/tasks/<id>` | Update `title`, `description` and/or `status` | 200 |
| DELETE | `/tasks/<id>` | Delete a task | 200 |

Errors are JSON like `{"error": "..."}` with status 400 (invalid input), 404 (not found)
or 405 (wrong method).

Fields and validation:

- `title`: required, 1-100 characters.
- `description`: optional (default empty), up to 500 characters.
- `status`: optional, one of `pending` (default), `in_progress`, `done`.
- `created_at`: set automatically by the server (UTC) and cannot be changed.

## Try it with curl

```bash
# create
curl -X POST http://127.0.0.1:5008/tasks \
  -H "Content-Type: application/json" \
  -d '{"title": "Write report", "description": "Chapter 3"}'

# list / get one
curl http://127.0.0.1:5008/tasks
curl http://127.0.0.1:5008/tasks/1

# update (only the fields you send change)
curl -X PUT http://127.0.0.1:5008/tasks/1 \
  -H "Content-Type: application/json" \
  -d '{"status": "done"}'

# delete
curl -X DELETE http://127.0.0.1:5008/tasks/1
```

Example response:

```json
{"id": 1, "title": "Write report", "description": "Chapter 3", "status": "pending", "created_at": "2026-12-03 19:30:00"}
```

Note: there is no authentication, which is acceptable for a local prototype only.
