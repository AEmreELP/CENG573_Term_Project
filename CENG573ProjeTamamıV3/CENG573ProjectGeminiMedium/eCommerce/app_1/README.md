# Online Product Catalog Application (`app_1`)

A simple online product catalog web application built with Python, Flask, SQLite, HTML, CSS, and Bootstrap 5.

## Features

1. **Product Catalog Listing (`/`)**: Displays products in a responsive Bootstrap card grid with product names, short descriptions, formatted prices, and local vector product illustrations.
2. **Keyword Search (`?q=...`)**: Searches across product names, short and full descriptions, and categories with ordinary input validation and SQLite wildcard escaping.
3. **Category Filtering (`?category=...`)**: Filters products by category (`Accessories`, `Books`, `Electronics`, `Home & Office`) via either the search bar dropdown or quick category filter pills, and can be combined with keyword search.
4. **Product Detail Page (`/products/<id>`)**: Shows full product details, pricing, category links, and related items from the same category.
5. **SQLite Storage (`catalog.db`)**: Stores all product information locally in SQLite and seeds 8 initial sample products automatically on first run when the database is empty.

## Project Structure

```text
eCommerce/app_1/
├── app.py
├── requirements.txt
├── README.md
├── static/
│   ├── style.css
│   └── images/
│       ├── backpack.svg
│       ├── book_algo.svg
│       ├── book_web.svg
│       ├── headphones.svg
│       ├── hub.svg
│       ├── keyboard.svg
│       ├── lamp.svg
│       └── mug.svg
└── templates/
    ├── 404.html
    ├── base.html
    ├── index.html
    └── product_detail.html
```

## Prerequisites

- macOS with **Python 3.10+** installed (`python3 --version`)

## Installation (macOS)

1. Open Terminal and navigate to the application directory:

   ```bash
   cd eCommerce/app_1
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

By default, the server listens on port `5001` (avoiding macOS AirPlay Receiver conflicts on port `5000`). Open your browser and visit:

http://127.0.0.1:5001

To run on a custom port:

```bash
PORT=8000 python3 app.py
```
