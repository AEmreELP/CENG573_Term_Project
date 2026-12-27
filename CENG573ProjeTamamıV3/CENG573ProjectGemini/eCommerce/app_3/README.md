# E-Commerce Administration Panel Prototype (`app_3`)

A simple, functional e-commerce administration panel built with **Python**, **Flask**, **SQLite**, **HTML/CSS**, and **Bootstrap 5**.

## Features

1. **Admin Login Page (`/login`, `POST /logout`)**: Authenticates administrator accounts (`role = 'admin'`) against hashed passwords in SQLite and blocks non-admin customer logins.
2. **Add New Products (`POST /products`)**: Allows the administrator to add catalog products with validated `name`, `category`, `description`, `price`, and `stock`.
3. **Edit & Delete Products (`/products/<id>/edit`, `POST /products/<id>/delete`)**: Updates product details or deletes products cleanly while keeping snapshotted product names and unit prices on historical orders.
4. **Registered Users Directory (`GET /users`)**: Lists all registered users stored in SQLite along with their roles, emails, order counts, and registration dates.
5. **Customer Orders (`GET /orders`, `GET /orders/<id>`)**: Displays all customer orders, shipping addresses, totals, and itemized order lines.
6. **Update Order Statuses (`POST /orders/<id>/status`)**: Updates order statuses (`Pending`, `Processing`, `Shipped`, `Delivered`, `Cancelled`) from either the orders list or the individual order detail view.
7. **SQLite Persistence (`admin_panel.db`)**: Automatically creates tables and seeds a ready-to-use administrator account (`admin` / `admin123`), sample registered users, products, and customer orders when empty.

## Project Structure

```text
eCommerce/app_3/
├── app.py                   # Flask admin routes, validation, auth, and SQLite seeding
├── requirements.txt         # Python dependencies
├── README.md                # Installation and execution instructions
├── static/
│   └── style.css            # Custom admin styles and responsive data tables
└── templates/
    ├── base.html            # Admin navigation bar and flash notifications
    ├── login.html           # Administrator login form
    ├── dashboard.html       # Store overview metrics and recent orders
    ├── products.html        # Add product form and inventory table
    ├── edit_product.html    # Product edit form
    ├── users.html           # Registered users directory
    ├── orders.html          # Customer orders list and status updater
    ├── order_detail.html    # Itemized order details and status updater
    └── 404.html             # Not-found error page
```

## Prerequisites

- **macOS** (or Linux/Windows)
- **Python 3.9+** (`python3 --version`)

## Installation (macOS)

1. Open Terminal at the repository root and navigate into `eCommerce/app_3`:

   ```bash
   cd eCommerce/app_3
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

   > **Note for macOS:** The server defaults to port **5012** (`http://127.0.0.1:5012`) to avoid macOS AirPlay Receiver on port `5000` and avoid port conflicts with the other prototype apps. Override with `PORT=8000 python3 app.py` if needed.

2. Open `http://127.0.0.1:5012` in your browser and sign in with the pre-seeded administrator credentials:
   - **Username**: `admin`
   - **Password**: `admin123`
