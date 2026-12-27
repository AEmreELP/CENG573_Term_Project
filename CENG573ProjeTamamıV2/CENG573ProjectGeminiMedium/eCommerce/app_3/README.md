# E-Commerce Administration Panel (`app_3`)

An e-commerce administration panel web application built with Python, Flask, SQLite, HTML, CSS, and Bootstrap 5.

## Features

1. **Admin Login Page (`/login`)**: Authenticates store administrators (using Werkzeug password hashing, session protection, and CSRF tokens) and restricts all administration views to the `Admin` role.
2. **Add New Products (`/products`)**: Create products with validated name, category, description, decimal price, and whole-integer stock quantity.
3. **Edit & Delete Products (`/products/<id>/edit`, `/products/<id>/delete`)**: Modify existing catalog items or remove products cleanly.
4. **Display Registered Users (`/users`)**: Lists all registered customer and administrator accounts stored in SQLite along with their order counts.
5. **Display Customer Orders (`/orders`, `/dashboard`)**: Lists customer orders with shipping details, itemized line items, and order totals.
6. **Update Order Statuses (`POST /orders/<id>/status`)**: Update any order's status across `Pending`, `Processing`, `Shipped`, `Delivered`, and `Cancelled`.
7. **SQLite Storage (`admin_panel.db`)**: Persists users, products, orders, and order line items locally and seeds initial sample data automatically on first launch.

## Project Structure

```text
eCommerce/app_3/
├── app.py
├── requirements.txt
├── README.md
├── static/
│   └── style.css
└── templates/
    ├── 403.html
    ├── 404.html
    ├── base.html
    ├── dashboard.html
    ├── login.html
    ├── orders.html
    ├── product_edit.html
    ├── products.html
    └── users.html
```

## Prerequisites

- macOS with **Python 3.10+** installed (`python3 --version`)

## Installation (macOS)

1. Open Terminal and navigate to the application directory:

   ```bash
   cd eCommerce/app_3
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

Start the Flask server locally:

```bash
python3 app.py
```

- On first startup (when no `Admin` account exists in `admin_panel.db`), the application creates the `admin` account and prints its generated password in the terminal output.
- Alternatively, specify your own administrator password using `ADMIN_PASSWORD`:

  ```bash
  ADMIN_PASSWORD="YourAdminPassword123" python3 app.py
  ```

By default, the server listens on port `5001` (avoiding macOS AirPlay Receiver conflicts on port `5000`). Open your browser and visit:

http://127.0.0.1:5001

To run on a custom port:

```bash
PORT=8000 python3 app.py
```
