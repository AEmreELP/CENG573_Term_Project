# NexaCommerce — Relational Database Schema & Entity Relationship Diagram

NexaCommerce persists all operational, financial, catalog, and governance state across **49 normalized relational tables** managed through SQLAlchemy 2.x and Alembic (`backend/alembic/versions/4eaf47153124_initial_nexacommerce_schema.py`).

## 1. Entity Relationship Diagram (Core Domain Relationships)

```mermaid
erDiagram
    USERS ||--o{ USER_ROLES : has
    ROLES ||--o{ USER_ROLES : assigned_to
    ROLES ||--o{ ROLE_PERMISSIONS : grants
    PERMISSIONS ||--o{ ROLE_PERMISSIONS : included_in
    USERS ||--o{ USER_SESSIONS : maintains
    USER_SESSIONS ||--o{ REFRESH_TOKENS : rotates
    USERS ||--o{ PASSWORD_RESET_TOKENS : requests
    USERS ||--o{ EMAIL_VERIFICATION_TOKENS : verifies
    USERS ||--o{ LOGIN_ATTEMPTS : tracks

    USERS ||--|| CUSTOMER_PROFILES : owns
    USERS ||--o{ ADDRESSES : manages
    USERS ||--|| NOTIFICATION_PREFERENCES : configures
    USERS ||--|| WISHLISTS : curates
    WISHLISTS ||--o{ WISHLIST_ITEMS : contains
    PRODUCTS ||--o{ WISHLIST_ITEMS : referenced_by

    CATEGORIES ||--o{ PRODUCT_CATEGORIES : groups
    PRODUCTS ||--o{ PRODUCT_CATEGORIES : belongs_to
    PRODUCTS ||--o{ PRODUCT_IMAGES : displays
    PRODUCTS ||--o{ PRODUCT_VARIANTS : offers
    PRODUCTS ||--o{ PRODUCT_ATTRIBUTES : describes
    PRODUCTS ||--o{ PRODUCT_REVIEWS : receives
    USERS ||--o{ PRODUCT_REVIEWS : authors
    PRODUCTS ||--o{ INVENTORY : tracks
    PRODUCT_VARIANTS ||--o| INVENTORY : variant_stock
    INVENTORY ||--o{ INVENTORY_MOVEMENTS : logs

    USERS ||--o{ CARTS : holds
    COUPONS ||--o{ CARTS : discounts
    CARTS ||--o{ CART_ITEMS : contains
    COUPONS ||--o{ COUPON_USAGES : records

    USERS ||--o{ ORDERS : places
    ORDERS ||--o{ ORDER_ITEMS : snapshots
    ORDERS ||--o{ ORDER_STATUS_HISTORY : audits
    ORDERS ||--o{ SHIPMENTS : dispatches
    ORDERS ||--|| INVOICES : bills
    ORDERS ||--o{ RETURN_REQUESTS : initiates
    RETURN_REQUESTS ||--o{ RETURN_ITEMS : itemizes

    ORDERS ||--o{ PAYMENTS : settles
    PAYMENTS ||--o{ PAYMENT_TRANSACTIONS : records
    PAYMENTS ||--o{ PAYMENT_EVENTS : webhooks
    PAYMENTS ||--o{ REFUNDS : reverses
    REFUNDS ||--o{ REFUND_TRANSACTIONS : logs

    USERS ||--o{ SUPPORT_TICKETS : opens
    SUPPORT_TICKETS ||--o{ SUPPORT_MESSAGES : threads
    USERS ||--o{ UPLOADED_FILES : owns
    USERS ||--o{ NOTIFICATIONS : receives
    USERS ||--o{ AUDIT_LOGS : generates
    USERS ||--o{ REPORT_EXPORTS : exports
```

---

## 2. Complete 49-Table Domain Inventory

1. **Identity & Access Management (10 tables)**:
   - `users`, `roles`, `permissions`, `user_roles`, `role_permissions`, `user_sessions`, `refresh_tokens`, `password_reset_tokens`, `email_verification_tokens`, `login_attempts`.
2. **Customer Management (5 tables)**:
   - `customer_profiles`, `addresses`, `notification_preferences`, `wishlists`, `wishlist_items`.
3. **Product & Inventory Management (9 tables)**:
   - `products`, `categories`, `product_categories`, `product_images`, `product_variants`, `product_attributes`, `product_reviews`, `inventory`, `inventory_movements`.
4. **Shopping & Discounts (5 tables)**:
   - `carts`, `cart_items`, `coupons`, `coupon_usages`, `promotions`.
5. **Order & Return Management (7 tables)**:
   - `orders`, `order_items`, `order_status_history`, `shipments`, `invoices`, `return_requests`, `return_items`.
6. **Financial Management (5 tables)**:
   - `payments`, `payment_transactions`, `payment_events`, `refunds`, `refund_transactions`.
7. **Administrative & Governance Management (8 tables)**:
   - `audit_logs`, `application_settings`, `integration_settings`, `notifications`, `support_tickets`, `support_messages`, `uploaded_files`, `report_exports`.

---

## 3. Data Integrity & Design Rules

- **Monetary Precision**: All prices, subtotals, discounts, taxes, shipping fees, payments, and refunds use fixed-point `Numeric(12, 2)` (and `Numeric(5, 4)` for tax rates) quantized with `Decimal("0.01")` — never IEEE-754 floats.
- **Historical Snapshots**: `orders` stores immutable JSON snapshots of `shipping_address_snapshot` and `billing_address_snapshot`, while `order_items` snapshots `sku_snapshot`, `product_name_snapshot`, `variant_name_snapshot`, and `unit_price` so subsequent catalog edits never corrupt historical invoices or financial reports.
- **Soft Deletion**: `users` and `products` include `deleted_at` timestamps so historical foreign-key references (`orders.user_id`, `order_items.product_id`) remain intact with `ON DELETE RESTRICT` referential integrity.
