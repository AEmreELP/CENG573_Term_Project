# Online Product Catalog Prototype (`app_1`)

A simple, functional online product catalog web application built with **Python**, **Flask**, **SQLite**, **HTML/CSS**, and **Bootstrap 5**.

## Features

1. **Product Listing (`GET /`)**: Displays products in a responsive Bootstrap grid with product names, category badges, descriptions, formatted prices, and local SVG product images.
2. **Keyword Search (`?q=...`)**: Searches across product names and descriptions using parameterized SQLite queries with safe wildcard escaping.
3. **Category Filtering (`?category=...`)**: Filters products across categories (`Accessories`, `Electronics`, `Home & Office`, `Stationery`) via the filter dropdown or one-click category buttons, combinable with keyword search.
4. **Product Detail Page (`GET /product/<id>`)**: Shows full product details, image, price, category breadcrumb, and related items in the same category.
5. **SQLite Storage (`catalog.db`)**: Automatically creates the `products` table and seeds 8 sample products on first startup when the database is empty.
6. **Input Validation**: Validates search query length/characters (`<= 100` chars) and category parameter validity, returning clear error feedback (`400`) or `404` for nonexistent product IDs.

## Project Structure

```text
eCommerce/app_1/
├── app.py                     # Flask catalog routes, validation, and SQLite seeding
├── requirements.txt           # Python dependencies
├── README.md                  # Installation and execution instructions
├── static/
│   ├── style.css              # Custom product card and responsive image styles
│   └── images/                # Self-contained SVG product illustrations
└── templates/
    ├── base.html              # Shared page layout and navigation bar
    ├── index.html             # Search, category filter, and product catalog grid
    ├── product_detail.html    # Individual product detail page
    └── 404.html               # Product not-found page
```

## Prerequisites

- **macOS** (or Linux/Windows)
- **Python 3.9+** (`python3 --version`)

## Installation (macOS)

1. Open Terminal at the repository root and navigate into `eCommerce/app_1`:

   ```bash
   cd eCommerce/app_1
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

   > **Note for macOS:** The server defaults to port **5010** (`http://127.0.0.1:5010`) to avoid macOS AirPlay Receiver on port `5000` and avoid port conflicts with the other prototype apps (`5001`–`5009`). Override with `PORT=8000 python3 app.py` if needed.

2. Open `http://127.0.0.1:5010` in your browser to browse the product catalog, search by keyword, filter by category, and open product detail pages.
