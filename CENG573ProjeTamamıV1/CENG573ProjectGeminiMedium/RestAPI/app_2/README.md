# Product Management REST API (`app_2`)

A product management JSON REST API built with Python, Flask, and SQLite, paired with an HTML, CSS, and Bootstrap 5 web console for testing CRUD requests and inspecting JSON responses.

## Features

1. **Add a New Product**: `POST /api/products` (also available at `POST /products`)
2. **Retrieve All Products**: `GET /api/products` (also available at `GET /products`)
3. **Retrieve a Product by ID**: `GET /api/products/<id>` (also available at `GET /products/<id>`)
4. **Update Product Details**: `PUT /api/products/<id>` or `PATCH /api/products/<id>` (also available at `/products/<id>`)
5. **Delete a Product**: `DELETE /api/products/<id>` (also available at `DELETE /products/<id>`)
6. **Product Attributes**: Stores `name`, `description`, `price`, and `stock_quantity` (along with `id`, `created_at`, and `updated_at`) locally in SQLite (`products_api.db`).
7. **JSON Responses**: All REST API responses (including validation errors and not-found responses) are returned as `application/json`.

## Project Structure

```text
RestAPI/app_2/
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
   cd RestAPI/app_2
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
- **JSON REST API Base URL**: `http://127.0.0.1:5001/api/products`

To run on a custom port:

```bash
PORT=8000 python3 app.py
```

## Example `curl` Requests

```bash
# 1. Add a new product
curl -X POST http://127.0.0.1:5001/api/products \
  -H "Content-Type: application/json" \
  -d '{"name": "Wireless Mouse", "description": "Ergonomic USB-C wireless mouse", "price": 29.99, "stock_quantity": 40}'

# 2. Retrieve all products
curl http://127.0.0.1:5001/api/products

# 3. Retrieve a product by ID
curl http://127.0.0.1:5001/api/products/1

# 4. Update product details
curl -X PUT http://127.0.0.1:5001/api/products/1 \
  -H "Content-Type: application/json" \
  -d '{"price": 24.99, "stock_quantity": 35}'

# 5. Delete a product
curl -X DELETE http://127.0.0.1:5001/api/products/1
```
