from __future__ import annotations

from fastapi.testclient import TestClient

from app.models.iam import User
from tests.conftest import login_headers


def test_product_crud_variants_and_deactivation(
    client: TestClient,
    seeded_accounts: dict[str, User],
    sample_catalog: dict[str, object],
) -> None:
    admin_headers = login_headers(client, "admin@nexacommerce.demo", "AdminPass123!")
    cat_elec = sample_catalog["cat_elec"]

    create_res = client.post(
        "/api/v1/admin/products",
        headers=admin_headers,
        json={
            "sku": "NX-MON-400",
            "name": "ProDisplay 32 OLED",
            "short_description": "32-inch 4K reference OLED monitor",
            "detailed_description": "Factory-calibrated 10-bit OLED panel with Thunderbolt 4 power delivery.",
            "primary_category_id": cat_elec.id,  # type: ignore[attr-defined]
            "brand": "NexaTech",
            "regular_price": "899.00",
            "discount_price": "799.00",
            "initial_stock": 20,
            "is_featured": True,
            "variants": [
                {
                    "sku": "NX-MON-400-STD",
                    "name": "Stand: Standard Tilt",
                    "option_name": "Stand",
                    "option_value": "Standard Tilt",
                    "price_adjustment": "0.00",
                    "initial_stock": 12,
                },
                {
                    "sku": "NX-MON-400-VESA",
                    "name": "Stand: VESA Mount Adapter",
                    "option_name": "Stand",
                    "option_value": "VESA",
                    "price_adjustment": "40.00",
                    "initial_stock": 8,
                },
            ],
            "attributes": [{"attribute_name": "Panel", "attribute_value": "OLED 4K"}],
        },
    )
    assert create_res.status_code == 201, create_res.text
    prod = create_res.json()
    assert prod["available_stock"] == 20
    assert len(prod["variants"]) == 2

    # Update product price & name
    upd = client.patch(
        f"/api/v1/admin/products/{prod['id']}",
        headers=admin_headers,
        json={"name": "ProDisplay 32 OLED Studio", "discount_price": "749.00"},
    )
    assert upd.status_code == 200
    assert upd.json()["effective_price"] == "749.00"

    # Deactivate product -> hidden from public storefront, still visible to staff
    del_res = client.delete(f"/api/v1/admin/products/{prod['id']}", headers=admin_headers)
    assert del_res.status_code == 200
    assert client.get(f"/api/v1/products/{prod['id']}").status_code == 404
    assert client.get(f"/api/v1/products/{prod['id']}", headers=admin_headers).status_code == 200


def test_product_search_filtering_pagination_and_staff_sku_restriction(
    client: TestClient,
    seeded_accounts: dict[str, User],
    sample_catalog: dict[str, object],
) -> None:
    admin_headers = login_headers(client, "admin@nexacommerce.demo", "AdminPass123!")

    # Keyword search finds laptop
    kw_res = client.get("/api/v1/products/search", params={"q": "NexaBook"})
    assert kw_res.status_code == 200
    assert kw_res.json()["meta"]["total_items"] == 1

    # Unauthenticated guest searching internal SKU directly gets 0 matches
    guest_sku = client.get("/api/v1/products/search", params={"q": "TST-LAP-01"})
    assert guest_sku.status_code == 200
    assert guest_sku.json()["meta"]["total_items"] == 0

    # Authorized staff searching internal SKU finds the product
    staff_sku = client.get("/api/v1/products/search", params={"q": "TST-LAP-01"}, headers=admin_headers)
    assert staff_sku.status_code == 200
    assert staff_sku.json()["meta"]["total_items"] == 1

    # Filter by category_slug & price bounds & discounted_only
    filt = client.get(
        "/api/v1/products",
        params={"category_slug": "electronics", "min_price": "500", "discounted_only": "true"},
    )
    assert filt.status_code == 200
    assert len(filt.json()["items"]) == 1
    assert filt.json()["items"][0]["sku"] == "TST-LAP-01"

    # Pagination metadata verification with page_size=1
    pag = client.get("/api/v1/products", params={"page": 1, "page_size": 1, "sort_by": "price_asc"})
    assert pag.status_code == 200
    meta = pag.json()["meta"]
    assert meta["total_items"] == 2
    assert meta["total_pages"] == 2
    assert meta["has_next"] is True
    assert pag.json()["items"][0]["sku"] == "TST-BOK-01"
