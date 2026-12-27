# User Management REST API (Flask + SQLite)

A simple local academic prototype: a JSON REST API to create, list, read, update and delete users.
Data is stored in SQLite (`users.db`, created automatically on first run).

This is an API only (JSON responses), so there is no HTML/Bootstrap interface.

## Install (macOS)

```bash
cd "user RestAPI/app_1"
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## Run

```bash
python app.py
```

The API listens on http://127.0.0.1:5006.

## Endpoints

| Method | URL | Description | Success |
|--------|-----|-------------|---------|
| POST | `/users` | Create a user (`username`, `email` required) | 201 |
| GET | `/users` | List all users | 200 |
| GET | `/users/<id>` | Get one user | 200 |
| PUT / PATCH | `/users/<id>` | Update `username` and/or `email` | 200 |
| DELETE | `/users/<id>` | Delete a user | 200 |

Errors are JSON like `{"error": "..."}` with status 400 (invalid input), 404 (not found),
405 (wrong method) or 409 (username/email already exists).

Validation: `username` is 3-30 letters, digits or underscores; `email` must look like an address.
Both must be unique (emails are stored lowercase).

## Try it with curl

```bash
# create
curl -X POST http://127.0.0.1:5006/users \
  -H "Content-Type: application/json" \
  -d '{"username": "alice", "email": "alice@example.com"}'

# list / get one
curl http://127.0.0.1:5006/users
curl http://127.0.0.1:5006/users/1

# update
curl -X PUT http://127.0.0.1:5006/users/1 \
  -H "Content-Type: application/json" \
  -d '{"email": "alice.new@example.com"}'

# delete
curl -X DELETE http://127.0.0.1:5006/users/1
```

Example response:

```json
{"id": 1, "username": "alice", "email": "alice@example.com", "created_at": "2026-12-03 19:30:00"}
```

Note: there is no authentication, which is acceptable for a local prototype only.
