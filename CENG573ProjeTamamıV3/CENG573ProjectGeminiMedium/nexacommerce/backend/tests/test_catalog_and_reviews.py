from tests.conftest import auth_headers_for, demo_cred, ensure


def test_catalog_search_filters_sorting_and_sku_permission(test_env):
    client, _ = test_env
    admin_hdrs = auth_headers_for(client, "admin.catalog@nexacommerce.local", demo_cred("Admin"))

    all_res = client.get("/api/v1/products?page_size=12")
    ensure(all_res.status_code == 200)
    data = all_res.json()
    ensure(data["total"] == 50)
    ensure(len(data["items"]) == 12)
    ensure(data["total_pages"] == 5)

    elec = client.get("/api/v1/products?category_slug=electronics").json()
    ensure(elec["total"] == 10)

    sorted_asc = client.get("/api/v1/products?sort_by=price_asc&page_size=10").json()["items"]
    prices = [float(p["effective_price"]) for p in sorted_asc]
    ensure(prices == sorted(prices))

    disc = client.get("/api/v1/products?discounted_only=true").json()
    ensure(disc["total"] > 0)
    for item in disc["items"]:
        ensure(item["discount_price"] is not None)
        ensure(float(item["discount_price"]) < float(item["regular_price"]))

    target_sku = sorted_asc[0]["sku"]
    admin_sku = client.get(f"/api/v1/products/search?sku={target_sku}", headers=admin_hdrs).json()
    ensure(admin_sku["total"] == 1)
    ensure(admin_sku["items"][0]["sku"] == target_sku)


def test_admin_product_crud_and_customer_reviews(test_env):
    client, _ = test_env
    admin_hdrs = auth_headers_for(client, "admin.catalog@nexacommerce.local", demo_cred("Admin"))
    cust_hdrs = auth_headers_for(client, "customer9@nexacommerce.local", demo_cred("Customer"))

    create_res = client.post(
        "/api/v1/admin/products",
        json={
            "sku": "NX-TEST-999",
            "name": "Precision Test Oscilloscope",
            "brand": "NexaLab",
            "primary_category_id": 1,
            "category_ids": [1],
            "regular_price": "350.00",
            "discount_price": "299.00",
            "stock_quantity": 12,
            "is_featured": True,
        },
        headers=admin_hdrs,
    )
    ensure(create_res.status_code == 201, create_res.text)
    prod = create_res.json()
    pid = prod["id"]
    ensure(prod["effective_price"] == "299.00")
    ensure(prod["stock_quantity"] == 12)

    rev_res = client.post(
        f"/api/v1/products/{pid}/reviews",
        json={"rating": 5, "title": "Lab grade accuracy", "content": "Clean waveform capture and solid probes."},
        headers=cust_hdrs,
    )
    ensure(rev_res.status_code == 201)
    rev_id = rev_res.json()["id"]

    refreshed = client.get(f"/api/v1/products/{pid}").json()
    ensure(float(refreshed["average_rating"]) == 5.0)
    ensure(refreshed["review_count"] == 1)

    upd_rev = client.patch(
        f"/api/v1/reviews/{rev_id}",
        json={"rating": 4},
        headers=cust_hdrs,
    )
    ensure(upd_rev.status_code == 200)
    ensure(float(client.get(f"/api/v1/products/{pid}").json()["average_rating"]) == 4.0)

    del_res = client.delete(f"/api/v1/admin/products/{pid}", headers=admin_hdrs)
    ensure(del_res.status_code == 200)
    ensure(client.get(f"/api/v1/products/{pid}").status_code == 404)
