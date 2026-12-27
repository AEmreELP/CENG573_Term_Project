# User Management REST API (`app_1`)

A JSON REST API for user management built with Python, Flask, and SQLite, protected with API operator authentication and paired with a Bootstrap 5 web console.

## Features

1. **Operator Authentication**: `POST /api/auth/login` issues a Bearer API token (and authenticated session + CSRF token) required for all `/api/users` endpoints.
2. **Create a User**: `POST /api/users` (requires authentication)
3. **Retrieve All Users**: `GET /api/users` (requires authentication)
4. **Retrieve a User by ID**: `GET /api/users/<id>` (requires authentication)
5. **Update User Information**: `PUT /api/users/<id>` or `PATCH /api/users/<id>` (requires authentication)
6. **Delete a User**: `DELETE /api/users/<id>` (requires authentication)
7. **SQLite Persistence & JSON Responses**: Stores records in `users_api.db` and returns `application/json` responses.

## Installation & Execution (macOS)

```bash
cd RestAPI/app_1
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
API_ADMIN_PASSWORD=OperatorPass123 python3 app.py
```

Open http://127.0.0.1:5001 in your browser or authenticate via `curl`:

```bash
# 1. Authenticate to obtain Bearer API token
TOKEN=$(curl -s -X POST http://127.0.0.1:5001/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username": "api_admin", "password": "OperatorPass123"}' | python3 -c "import sys,json; print(json.load(sys.stdin)['api_token'])")

# 2. Create a user
curl -X POST http://127.0.0.1:5001/api/users \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"username": "ada_lovelace", "email": "ada@example.com", "full_name": "Ada Lovelace"}'

# 3. List users
curl -H "Authorization: Bearer $TOKEN" http://127.0.0.1:5001/api/users
```
