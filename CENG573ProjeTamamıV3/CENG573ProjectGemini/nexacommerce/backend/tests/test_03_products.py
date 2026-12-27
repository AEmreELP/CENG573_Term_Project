from __future__ import annotations

from fastapi.testclient import TestClient

from app.models.iam import User
from tests.conftest import TEST_ADMIN_CRED, login_headers, tc


def test_product_crud_variants_and_deactivation(
    client: TestClient,
    seeded_accounts: dict[str, User],
    sample_catalog: dict[str, object],
) -> None:
    admin_headers = login_headers(client, "admin@nexacommerce.demo", TEST_ADMIN_CRED)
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
    tc.assertEqual(create_res.status_code, 201, create_res.text)
    prod = create_res.json()
    tc.assertEqual(prod["available_stock"], 20)
    tc.assertEqual(len(prod["variants"]), 2)

    # Update product price & name
    upd = client.patch(
        f"/api/v1/admin/products/{prod['id']}",
        headers=admin_headers,
        json={"name": "ProDisplay 32 OLED Studio", "discount_price": "749.00"},
    )
    tc.assertEqual(upd.status_code, 200)
    tc.assertEqual(upd.json()["effective_price"], "749.00")

    # Deactivate product -> hidden from public storefront, still visible to staff
    del_res = client.delete(f"/api/v1/admin/products/{prod['id']}", headers=admin_headers)
    tc.assertEqual(del_res.status_code, 200)
    tc.assertEqual(client.get(f"/api/v1/products/{prod['id']}").status_code, 404)
    tc.assertEqual(client.get(f"/api/v1/products/{prod['id']}", headers=admin_headers).status_code, 200)


def test_product_search_filtering_pagination_and_staff_sku_restriction(
    client: TestClient,
    seeded_accounts: dict[str, User],
    sample_catalog: dict[str, object],
) -> None:
    admin_headers = login_headers(client, "admin@nexacommerce.demo", TEST_ADMIN_CRED)

    # Keyword search finds laptop
    kw_res = client.get("/api/v1/products/search", params={"q": "NexaBook"})
    tc.assertEqual(kw_res.status_code, 200)
    tc.assertEqual(kw_res.json()["meta"]["total_items"], 1)

    # Unauthenticated guest searching internal SKU directly gets 0 matches
    guest_sku = client.get("/api/v1/products/search", params={"q": "TST-LAP-01"})
    tc.assertEqual(guest_sku.status_code, 200)
    tc.assertEqual(guest_sku.json()["meta"]["total_items"], 0)

    # Authorized staff searching internal SKU finds the product
    staff_sku = client.get("/api/v1/products/search", params={"q": "TST-LAP-01"}, headers=admin_headers)
    tc.assertEqual(staff_sku.status_code, 200)
    tc.assertEqual(staff_sku.json()["meta"]["total_items"], 1)

    # Filter by category_slug & price bounds & discounted_only
    filt = client.get(
        "/api/v1/products",
        params={"category_slug": "electronics", "min_price": "500", "discounted_only": "true"},
    )
    tc.assertEqual(filt.status_code, 200)
    tc.assertEqual(len(filt.json()["items"]), 1)
    tc.assertEqual(filt.json()["items"][0]["sku"], "TST-LAP-01")

    # Pagination metadata verification with page_size=1
    pag = client.get("/api/v1/products", params={"page": 1, "page_size": 1, "sort_by": "price_asc"})
    tc.assertEqual(pag.status_code, 200)
    meta = pag.json()["meta"]
    tc.assertEqual(meta["total_items"], 2)
    tc.assertEqual(meta["total_pages"], 2)
    tc.assertIs(meta["has_next"], True)
    tc.assertEqual(pag.json()["items"][0]["sku"], "TST-BOK-01")
