# Product Management REST API (`app_2`)

A simple, functional REST API and web interface for product management built with **Python**, **Flask**, **SQLite**, **HTML/CSS**, and **Bootstrap 5**.

## Features

1. **Add a Product (`POST /api/products`)**: Validates `name`, `description`, `price`, and `stock_quantity`, inserts the product into SQLite (`products_api.db`), and returns `201 Created` in JSON format.
2. **Retrieve All Products (`GET /api/products`)**: Returns `200 OK` JSON with `count` and the `products` list.
3. **Retrieve a Product by ID (`GET /api/products/<id>`)**: Returns `200 OK` JSON for an existing product or `404 Not Found` JSON.
4. **Update Product Details (`PUT /api/products/<id>` or `PATCH /api/products/<id>`)**: Updates product fields (`name`, `description`, `price`, `stock_quantity`) in SQLite and returns `200 OK` JSON.
5. **Delete a Product (`DELETE /api/products/<id>`)**: Deletes a product from SQLite and returns `200 OK` JSON.
6. **Bootstrap Web Interface (`GET /`)**: Interactive product catalog, add/edit/lookup forms, and live JSON response inspector.
7. **Input Validation & JSON Errors**: Validates `application/json` payloads, non-empty product names, optional descriptions, non-negative prices (at most 2 decimal places), and non-negative integer stock quantities (`400`, `404`, `415`).

*(Note: `/products` and `/products/<id>` are also supported as aliases for `/api/products` and `/api/products/<id>`.)*

## Project Structure

```text
user RestAPI/app_2/
├── app.py                # Flask JSON REST endpoints, validation, and SQLite persistence
├── requirements.txt      # Python dependencies
├── README.md             # Installation, execution, and API usage instructions
├── static/
│   └── style.css         # Custom form, JSON viewer, and responsive table styles
└── templates/
    └── index.html        # Bootstrap 5 product console and live JSON response inspector
```

## Prerequisites

- **macOS** (or Linux/Windows)
- **Python 3.9+** (`python3 --version`)

## Installation (macOS)

1. Open Terminal at the repository root and navigate into `user RestAPI/app_2`:

   ```bash
   cd "user RestAPI/app_2"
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

   > **Note for macOS:** The server defaults to port **5008** (`http://127.0.0.1:5008`) to avoid macOS AirPlay Receiver on port `5000` and avoid port conflicts with the other prototype apps (`5001`–`5007`). Override with `PORT=8000 python3 app.py` if needed.

2. **Web Interface**: Open `http://127.0.0.1:5008` in your browser to add, view, edit, look up, and delete products while inspecting the live JSON responses.

## Example `curl` Commands

- **Add a product (`POST`)**:
  ```bash
  curl -i -X POST http://127.0.0.1:5008/api/products \
    -H "Content-Type: application/json" \
    -d '{"name": "Wireless Mouse", "description": "Ergonomic 2.4 GHz optical mouse", "price": 24.99, "stock_quantity": 50}'
  ```

- **Retrieve all products (`GET`)**:
  ```bash
  curl -i http://127.0.0.1:5008/api/products
  ```

- **Retrieve a product by ID (`GET`)**:
  ```bash
  curl -i http://127.0.0.1:5008/api/products/1
  ```

- **Update product details (`PUT`)**:
  ```bash
  curl -i -X PUT http://127.0.0.1:5008/api/products/1 \
    -H "Content-Type: application/json" \
    -d '{"name": "Wireless Mouse Pro", "description": "Updated rechargeable optical mouse", "price": 29.99, "stock_quantity": 40}'
  ```

- **Delete a product (`DELETE`)**:
  ```bash
  curl -i -X DELETE http://127.0.0.1:5008/api/products/1
  ```
