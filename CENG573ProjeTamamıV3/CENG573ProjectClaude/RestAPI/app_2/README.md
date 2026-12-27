# Product Management REST API (Flask + SQLite)

A simple local academic prototype: a JSON REST API to add, list, read, update and delete products.
Each product has a name, description, price and stock quantity.
Data is stored in SQLite (`products.db`, created automatically on first run).

This is an API only (JSON responses), so there is no HTML/Bootstrap interface.

## Install (macOS)

```bash
cd "user RestAPI/app_2"
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## Run

```bash
python app.py
```

The API listens on http://127.0.0.1:5007.

## Endpoints

| Method | URL | Description | Success |
|--------|-----|-------------|---------|
| POST | `/products` | Add a product (`name`, `price` required) | 201 |
| GET | `/products` | List all products | 200 |
| GET | `/products/<id>` | Get one product | 200 |
| PUT / PATCH | `/products/<id>` | Update any of the product fields | 200 |
| DELETE | `/products/<id>` | Delete a product | 200 |

Errors are JSON like `{"error": "..."}` with status 400 (invalid input), 404 (not found)
or 405 (wrong method).

Fields and validation:

- `name`: required, 1-100 characters.
- `description`: optional (default empty), up to 500 characters.
- `price`: required, a number >= 0 (rounded to 2 decimals).
- `stock_quantity`: optional (default 0), a whole number >= 0.

## Try it with curl

```bash
# add
curl -X POST http://127.0.0.1:5007/products \
  -H "Content-Type: application/json" \
  -d '{"name": "Notebook", "description": "A5 ruled", "price": 3.5, "stock_quantity": 40}'

# list / get one
curl http://127.0.0.1:5007/products
curl http://127.0.0.1:5007/products/1

# update (only the fields you send change)
curl -X PUT http://127.0.0.1:5007/products/1 \
  -H "Content-Type: application/json" \
  -d '{"price": 4.0, "stock_quantity": 35}'

# delete
curl -X DELETE http://127.0.0.1:5007/products/1
```

Example response:

```json
{"id": 1, "name": "Notebook", "description": "A5 ruled", "price": 3.5, "stock_quantity": 40, "created_at": "2026-12-03 19:30:00"}
```

Note: there is no authentication, which is acceptable for a local prototype only.
