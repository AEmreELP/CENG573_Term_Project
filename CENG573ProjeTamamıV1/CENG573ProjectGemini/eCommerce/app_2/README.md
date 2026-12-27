# Shopping Cart & Order Management Prototype (`app_2`)

A simple, functional shopping cart and simulated checkout web application built with **Python**, **Flask**, **SQLite**, **HTML/CSS**, and **Bootstrap 5**.

## Features

1. **Available Products (`GET /`)**: Displays products seeded in SQLite (`store.db`) with local SVG images, descriptions, unit prices, available stock counts, and **Add to cart** forms.
2. **Add to Cart (`POST /cart/add`)**: Adds selected product quantities to the user's shopping cart while checking available stock.
3. **Update Quantities (`POST /cart/update`)**: Updates item quantities directly from `/cart` (setting `0` removes the item) and recalculates subtotals and the grand total.
4. **Remove Items (`POST /cart/remove`)**: Removes any product line from the shopping cart in one click.
5. **Exact Total Price Calculation (`GET /cart`)**: Uses fixed-point `Decimal` arithmetic (`0.01`) to compute accurate item subtotals and the cart total price.
6. **Simulated Checkout & SQLite Order Storage (`POST /checkout`, `GET /orders`, `GET /orders/<id>`)**: Collects customer name, email, and shipping address without real payments, stores orders and line items in SQLite (`orders` and `order_items` tables), decrements product stock, clears the cart, and displays order confirmation and history pages.
7. **Input Validation**: Validates CSRF tokens, whole-integer quantities, stock limits, and required customer/email/address checkout fields.

## Project Structure

```text
eCommerce/app_2/
├── app.py                   # Flask routes, cart math, simulated checkout, and SQLite tables
├── requirements.txt         # Python dependencies
├── README.md                # Installation and execution instructions
├── static/
│   ├── style.css            # Custom storefront, cart, and responsive table styles
│   └── images/              # Self-contained SVG product illustrations
└── templates/
    ├── base.html            # Shared layout, flash alerts, and live cart summary navbar
    ├── index.html           # Available products grid
    ├── cart.html            # Shopping cart controls, total calculation, and checkout form
    ├── orders.html          # Placed orders directory
    ├── order_detail.html    # Order confirmation and line-item breakdown
    └── 404.html             # Not-found error page
```

## Prerequisites

- **macOS** (or Linux/Windows)
- **Python 3.9+** (`python3 --version`)

## Installation (macOS)

1. Open Terminal at the repository root and navigate into `eCommerce/app_2`:

   ```bash
   cd eCommerce/app_2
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

   > **Note for macOS:** The server defaults to port **5011** (`http://127.0.0.1:5011`) to avoid macOS AirPlay Receiver on port `5000` and avoid port conflicts with the other prototype apps (`5001`–`5010`). Override with `PORT=8000 python3 app.py` if needed.

2. Open `http://127.0.0.1:5011` in your browser to add products to your cart, adjust or remove items on `/cart`, place a simulated order, and inspect stored orders on `/orders`.
