# Shopping Cart and Order Management (Flask + SQLite)

A simple local academic prototype: browse products, add them to a cart, change quantities,
remove items, see the total, and place an order. **Checkout is simulated**: no payment is
processed and no card details are collected.

- Products and orders are stored in SQLite (`shop.db`, created automatically on first run;
  6 sample products are inserted if the table is empty).
- The cart is kept in the browser session (a signed cookie), so no login is needed.
- Prices are stored in cents and always read from the database when totals are calculated,
  so the browser cannot change a price.

## Install (macOS)

```bash
cd eCommerce/app_2
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## Run

```bash
python app.py
```

Open http://127.0.0.1:5010 in your browser.

## Using it

1. On **Products**, pick a quantity and click **Add to cart**.
2. Open **Cart** to change a quantity (Update), remove an item (Remove) and see the total.
3. Click **Proceed to checkout**, enter your name and email, and click **Place order**.
4. The order is saved (with the item names and prices at purchase time) and the cart is emptied.
   **My Orders** lists the orders placed in this browser session.

## Details

- Quantity must be a whole number from 1 to 99.
- An order can only be viewed in the browser session that placed it; all orders stay in `shop.db`.
- To reset everything, stop the app and delete `shop.db`.

Notes: Bootstrap loads from a CDN, so an internet connection is needed for styling.
Set the `SECRET_KEY` environment variable for anything beyond local use.
