# E-commerce Admin Panel (Flask + SQLite)

A simple local academic prototype of an admin panel for an online shop.

- Admin login / logout
- Add, edit and delete products (name, description, price, stock)
- View all registered users
- View customer orders and their items
- Update order statuses (Pending, Processing, Shipped, Delivered, Cancelled)
- All data is stored in SQLite (`admin_panel.db`, created automatically on first run)

There is no storefront in this app, so on first run it inserts **demo data**: 4 products,
3 customers and 3 orders, so every page has something to show.

## Install (macOS)

```bash
cd eCommerce/app_3
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## Run

```bash
python app.py
```

Open http://127.0.0.1:5011 in your browser.

## Admin login

| Username | Password |
|----------|----------|
| `admin` | `admin123` |

This default account is created the first time the database is set up. To use a different
password, set it before the first run:

```bash
ADMIN_PASSWORD='my-secret' python app.py
```

(If `admin_panel.db` already exists, delete it first; this also resets all demo data.)
Passwords are stored hashed.

## Details

- All pages except the login page require the admin to be logged in.
- Every form carries a hidden token (CSRF protection); a form submitted without it is rejected.
- Product validation: name 1-100 characters, price 0-1,000,000 with at most 2 decimals, stock a whole number 0-1,000,000.
- Orders keep a copy of product names and prices, so deleting or editing a product never changes past orders.
- Prices are stored as integer cents.
- The users page never shows password hashes.

Notes: Bootstrap loads from a CDN, so an internet connection is needed for styling.
Set the `SECRET_KEY` environment variable for anything beyond local use.
