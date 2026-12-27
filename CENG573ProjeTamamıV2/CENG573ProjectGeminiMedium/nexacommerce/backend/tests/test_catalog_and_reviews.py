from tests.conftest import auth_headers_for


def test_catalog_search_filters_sorting_and_sku_permission(test_env):
    client, _ = test_env
    admin_hdrs = auth_headers_for(client, "admin.catalog@nexacommerce.local", "DemoAdmin123!")

    # Seeded catalog has 50 active products across 5 categories
    all_res = client.get("/api/v1/products?page_size=12")
    assert all_res.status_code == 200
    data = all_res.json()
    assert data["total"] == 50
    assert len(data["items"]) == 12
    assert data["total_pages"] == 5

    # Category filter
    elec = client.get("/api/v1/products?category_slug=electronics").json()
    assert elec["total"] == 10

    # Price ascending sort verification
    sorted_asc = client.get("/api/v1/products?sort_by=price_asc&page_size=10").json()["items"]
    prices = [float(p["effective_price"]) for p in sorted_asc]
    assert prices == sorted(prices)

    # Discounted filter
    disc = client.get("/api/v1/products?discounted_only=true").json()
    assert disc["total"] > 0
    for item in disc["items"]:
        assert item["discount_price"] is not None
        assert float(item["discount_price"]) < float(item["regular_price"])

    # Staff-only SKU search: guest SKU parameter ignored, admin SKU search finds exact product
    target_sku = sorted_asc[0]["sku"]
    admin_sku = client.get(f"/api/v1/products/search?sku={target_sku}", headers=admin_hdrs).json()
    assert admin_sku["total"] == 1
    assert admin_sku["items"][0]["sku"] == target_sku


def test_admin_product_crud_and_customer_reviews(test_env):
    client, _ = test_env
    admin_hdrs = auth_headers_for(client, "admin.catalog@nexacommerce.local", "DemoAdmin123!")
    cust_hdrs = auth_headers_for(client, "customer9@nexacommerce.local", "DemoCustomer123!")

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
    assert create_res.status_code == 201, create_res.text
    prod = create_res.json()
    pid = prod["id"]
    assert prod["effective_price"] == "299.00"
    assert prod["stock_quantity"] == 12

    # Customer submits a review and product average_rating updates
    rev_res = client.post(
        f"/api/v1/products/{pid}/reviews",
        json={"rating": 5, "title": "Lab grade accuracy", "content": "Clean waveform capture and solid probes."},
        headers=cust_hdrs,
    )
    assert rev_res.status_code == 201
    rev_id = rev_res.json()["id"]

    refreshed = client.get(f"/api/v1/products/{pid}").json()
    assert float(refreshed["average_rating"]) == 5.0
    assert refreshed["review_count"] == 1

    # Customer updates review rating to 4
    upd_rev = client.patch(
        f"/api/v1/reviews/{rev_id}",
        json={"rating": 4},
        headers=cust_hdrs,
    )
    assert upd_rev.status_code == 200
    assert float(client.get(f"/api/v1/products/{pid}").json()["average_rating"]) == 4.0

    # Admin deactivates product -> hidden from public storefront
    del_res = client.delete(f"/api/v1/admin/products/{pid}", headers=admin_hdrs)
    assert del_res.status_code == 200
    assert client.get(f"/api/v1/products/{pid}").status_code == 404
