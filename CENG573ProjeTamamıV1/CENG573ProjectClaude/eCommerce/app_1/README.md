# Product Catalog (Flask + SQLite)

A simple local academic prototype of an online product catalog.

- Product list with name, description, price, category and image
- Search by name or description
- Filter by category
- Product detail page
- Products stored in SQLite (`catalog.db`); 8 sample products are inserted automatically on first run

Product images are small local SVG pictures in `static/images/` (no external services needed).

## Install (macOS)

```bash
cd eCommerce/app_1
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## Run

```bash
python app.py
```

Open http://127.0.0.1:5009 in your browser.

## Details

- Search and category filter can be combined (e.g. search "led" within Home).
- To reset the sample data, stop the app and delete `catalog.db`.
- To add products, insert rows into the `products` table (columns: name, description, category, price, image)
  and put the image file in `static/images/`.

Notes: Bootstrap loads from a CDN, so an internet connection is needed for styling.
