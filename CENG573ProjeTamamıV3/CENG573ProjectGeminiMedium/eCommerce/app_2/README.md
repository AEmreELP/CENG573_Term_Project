# Shopping Cart & Order Management Application (`app_2`)

A simple shopping cart, simulated checkout, and order management web application built with Python, Flask, SQLite, HTML, CSS, and Bootstrap 5.

## Features

1. **Display Available Products (`/`)**: Lists seeded products with descriptions, unit prices, and live stock counts.
2. **Add Products to Cart (`POST /cart/add`)**: Adds validated quantities to the user's cart while enforcing available inventory limits.
3. **Update Cart Quantities (`POST /cart/update/<product_id>`)**: Adjusts item quantities (setting `0` removes the item) and validates against available stock.
4. **Remove Products (`POST /cart/remove/<product_id>`)**: Removes items directly from the cart.
5. **Exact Total Price Calculation (`/cart`, `/checkout`)**: Computes line subtotals and cart/order grand totals server-side in integer cents to prevent floating-point rounding drift.
6. **Simulated Checkout (`GET, POST /checkout`)**: Collects shipping contact details and a simulated demonstration payment option (no real financial data or charges) and records the order atomically in SQLite while deducting stock.
7. **Order Management (`/orders`, `/orders/<id>`)**: Stores and displays placed orders and itemized receipts in SQLite (`store.db`).

## Project Structure

```text
eCommerce/app_2/
├── app.py
├── requirements.txt
├── README.md
├── static/
│   └── style.css
└── templates/
    ├── 404.html
    ├── base.html
    ├── cart.html
    ├── checkout.html
    ├── order_detail.html
    ├── orders.html
    └── shop.html
```

## Prerequisites

- macOS with **Python 3.10+** installed (`python3 --version`)

## Installation (macOS)

1. Open Terminal and navigate to the application directory:

   ```bash
   cd eCommerce/app_2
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
