# Database schema

Generated from the SQLAlchemy models. The authoritative DDL is in `backend/alembic/versions/`.

## Entity relationship diagram

```mermaid
erDiagram
    users ||--o{ addresses : "user_id"
    users |o--o{ audit_logs : "actor_id"
    coupons |o--o{ carts : "coupon_id"
    users |o--o{ carts : "user_id"
    users ||--o{ email_verification_tokens : "user_id"
    users |o--o{ login_attempts : "user_id"
    users ||--o{ notification_preferences : "user_id"
    users |o--o{ notifications : "user_id"
    users ||--o{ orders : "user_id"
    users ||--o{ password_reset_tokens : "user_id"
    products ||--o{ product_attributes : "product_id"
    categories ||--o{ product_categories : "category_id"
    products ||--o{ product_categories : "product_id"
    products ||--o{ product_reviews : "product_id"
    users ||--o{ product_reviews : "user_id"
    products ||--o{ product_variants : "product_id"
    categories |o--o{ promotions : "category_id"
    users |o--o{ report_exports : "requested_by"
    permissions ||--o{ role_permissions : "permission_id"
    roles ||--o{ role_permissions : "role_id"
    users |o--o{ support_tickets : "assignee_id"
    users ||--o{ support_tickets : "user_id"
    roles ||--o{ user_roles : "role_id"
    users ||--o{ user_roles : "user_id"
    users ||--o{ user_sessions : "user_id"
    users ||--o{ wishlists : "user_id"
    carts ||--o{ cart_items : "cart_id"
    products ||--o{ cart_items : "product_id"
    product_variants |o--o{ cart_items : "variant_id"
    coupons ||--o{ coupon_usages : "coupon_id"
    orders ||--o{ coupon_usages : "order_id"
    users ||--o{ coupon_usages : "user_id"
    products ||--o{ inventory : "product_id"
    product_variants |o--o{ inventory : "variant_id"
    orders ||--o{ invoices : "order_id"
    users |o--o{ order_status_history : "actor_id"
    orders ||--o{ order_status_history : "order_id"
    orders ||--o{ payments : "order_id"
    user_sessions ||--o{ refresh_tokens : "session_id"
    users |o--o{ return_requests : "decided_by"
    orders ||--o{ return_requests : "order_id"
    users ||--o{ return_requests : "user_id"
    orders ||--o{ shipments : "order_id"
    products ||--o{ wishlist_items : "product_id"
    wishlists ||--o{ wishlist_items : "wishlist_id"
    users |o--o{ inventory_movements : "actor_id"
    inventory ||--o{ inventory_movements : "inventory_id"
    orders |o--o{ inventory_movements : "order_id"
    inventory |o--o{ order_items : "inventory_id"
    orders ||--o{ order_items : "order_id"
    products ||--o{ order_items : "product_id"
    product_variants |o--o{ order_items : "variant_id"
    payments |o--o{ payment_events : "payment_id"
    payments ||--o{ payment_transactions : "payment_id"
    users |o--o{ refunds : "actor_id"
    orders ||--o{ refunds : "order_id"
    payments ||--o{ refunds : "payment_id"
    return_requests |o--o{ refunds : "return_id"
    users |o--o{ uploaded_files : "owner_id"
    return_requests |o--o{ uploaded_files : "return_id"
    uploaded_files |o--o{ customer_profiles : "avatar_file_id"
    users ||--o{ customer_profiles : "user_id"
    uploaded_files |o--o{ product_images : "file_id"
    products ||--o{ product_images : "product_id"
    refunds ||--o{ refund_transactions : "refund_id"
    order_items ||--o{ return_items : "order_item_id"
    return_requests ||--o{ return_items : "return_id"
    users ||--o{ support_messages : "author_id"
    uploaded_files |o--o{ support_messages : "file_id"
    support_tickets ||--o{ support_messages : "ticket_id"
```

## Relationships explained

- A **user** has roles (and through them permissions), sessions with rotating refresh tokens, one profile, addresses, one cart, one wishlist, orders, reviews and tickets.
- A **product** belongs to many categories and has images, variants and attributes. Stock lives in **inventory**: one row per variant, or one row for a product without variants. Every change is an **inventory movement**.
- An **order** snapshots prices and addresses, so later edits never change history. It owns items, status history, payments, shipments, one invoice and return requests.
- A **payment** has transactions and provider events; a **refund** points to a payment and order, optionally to the return that caused it.

## Tables

### addresses

| Column | Type | Null | Key |
|---|---|---|---|
| user_id | INTEGER | no | FK → users.id |
| kind | VARCHAR(16) | no |  |
| full_name | VARCHAR(160) | no |  |
| line1 | VARCHAR(200) | no |  |
| line2 | VARCHAR(200) | yes |  |
| city | VARCHAR(100) | no |  |
| state | VARCHAR(100) | yes |  |
| postal_code | VARCHAR(24) | no |  |
| country | VARCHAR(2) | no |  |
| phone | VARCHAR(32) | yes |  |
| is_default | BOOLEAN | no |  |
| deleted_at | DATETIME | yes |  |
| id | INTEGER | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

### application_settings

| Column | Type | Null | Key |
|---|---|---|---|
| key | VARCHAR(64) | no | unique |
| value | JSONB | no |  |
| id | INTEGER | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

### audit_logs

| Column | Type | Null | Key |
|---|---|---|---|
| actor_id | INTEGER | yes | FK → users.id |
| actor_role | VARCHAR(64) | no |  |
| action | VARCHAR(64) | no |  |
| resource_type | VARCHAR(48) | no |  |
| resource_id | VARCHAR(64) | yes |  |
| request_id | VARCHAR(64) | no |  |
| outcome | VARCHAR(16) | no |  |
| details | JSONB | no |  |
| id | INTEGER | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

### cart_items

| Column | Type | Null | Key |
|---|---|---|---|
| cart_id | INTEGER | no | FK → carts.id |
| product_id | INTEGER | no | FK → products.id |
| variant_id | INTEGER | yes | FK → product_variants.id |
| quantity | INTEGER | no |  |
| id | INTEGER | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

### carts

| Column | Type | Null | Key |
|---|---|---|---|
| user_id | INTEGER | yes | FK → users.id |
| token_hash | VARCHAR(64) | yes | unique |
| coupon_id | INTEGER | yes | FK → coupons.id |
| expires_at | DATETIME | no |  |
| id | INTEGER | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

### categories

| Column | Type | Null | Key |
|---|---|---|---|
| name | VARCHAR(100) | no | unique |
| slug | VARCHAR(120) | no | unique |
| description | TEXT | no |  |
| is_active | BOOLEAN | no |  |
| id | INTEGER | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

### coupon_usages

| Column | Type | Null | Key |
|---|---|---|---|
| coupon_id | INTEGER | no | FK → coupons.id |
| user_id | INTEGER | no | FK → users.id |
| order_id | INTEGER | no | FK → orders.id |
| discount_amount | NUMERIC(12, 2) | no |  |
| released | BOOLEAN | no |  |
| id | INTEGER | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

### coupons

| Column | Type | Null | Key |
|---|---|---|---|
| code | VARCHAR(40) | no | unique |
| kind | VARCHAR(10) | no |  |
| value | NUMERIC(12, 2) | no |  |
| min_order_amount | NUMERIC(12, 2) | no |  |
| max_discount_amount | NUMERIC(12, 2) | yes |  |
| starts_at | DATETIME | yes |  |
| expires_at | DATETIME | yes |  |
| usage_limit | INTEGER | yes |  |
| per_customer_limit | INTEGER | yes |  |
| product_ids | JSONB | no |  |
| category_ids | JSONB | no |  |
| is_active | BOOLEAN | no |  |
| id | INTEGER | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

### customer_profiles

| Column | Type | Null | Key |
|---|---|---|---|
| user_id | INTEGER | no | FK → users.id |
| avatar_file_id | INTEGER | yes | FK → uploaded_files.id |
| bio | VARCHAR(500) | yes |  |
| admin_note | VARCHAR(500) | yes |  |
| id | INTEGER | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

### email_verification_tokens

| Column | Type | Null | Key |
|---|---|---|---|
| user_id | INTEGER | no | FK → users.id |
| token_hash | VARCHAR(64) | no | unique |
| expires_at | DATETIME | no |  |
| used_at | DATETIME | yes |  |
| id | INTEGER | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

### integration_settings

| Column | Type | Null | Key |
|---|---|---|---|
| name | VARCHAR(32) | no | unique |
| enabled | BOOLEAN | no |  |
| config | JSONB | no |  |
| last_status | VARCHAR(32) | no |  |
| last_checked_at | DATETIME | yes |  |
| id | INTEGER | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

### inventory

| Column | Type | Null | Key |
|---|---|---|---|
| product_id | INTEGER | no | FK → products.id |
| variant_id | INTEGER | yes | FK → product_variants.id |
| on_hand | INTEGER | no |  |
| reserved | INTEGER | no |  |
| sold | INTEGER | no |  |
| low_stock_threshold | INTEGER | no |  |
| id | INTEGER | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

### inventory_movements

| Column | Type | Null | Key |
|---|---|---|---|
| inventory_id | INTEGER | no | FK → inventory.id |
| kind | VARCHAR(24) | no |  |
| quantity | INTEGER | no |  |
| order_id | INTEGER | yes | FK → orders.id |
| actor_id | INTEGER | yes | FK → users.id |
| note | VARCHAR(255) | no |  |
| id | INTEGER | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

### invoices

| Column | Type | Null | Key |
|---|---|---|---|
| order_id | INTEGER | no | FK → orders.id |
| number | VARCHAR(32) | no | unique |
| total | NUMERIC(12, 2) | no |  |
| id | INTEGER | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

### login_attempts

| Column | Type | Null | Key |
|---|---|---|---|
| email | VARCHAR(255) | no |  |
| user_id | INTEGER | yes | FK → users.id |
| ip_address | VARCHAR(64) | yes |  |
| success | BOOLEAN | no |  |
| reason | VARCHAR(64) | yes |  |
| id | INTEGER | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

### notification_preferences

| Column | Type | Null | Key |
|---|---|---|---|
| user_id | INTEGER | no | FK → users.id |
| login_alerts | BOOLEAN | no |  |
| order_updates | BOOLEAN | no |  |
| support_updates | BOOLEAN | no |  |
| id | INTEGER | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

### notifications

| Column | Type | Null | Key |
|---|---|---|---|
| user_id | INTEGER | yes | FK → users.id |
| recipient | VARCHAR(255) | no |  |
| kind | VARCHAR(48) | no |  |
| subject | VARCHAR(200) | no |  |
| body | TEXT | no |  |
| sensitive | BOOLEAN | no |  |
| status | VARCHAR(16) | no |  |
| attempts | INTEGER | no |  |
| next_attempt_at | DATETIME | yes |  |
| sent_at | DATETIME | yes |  |
| last_error | VARCHAR(255) | yes |  |
| id | INTEGER | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

### order_items

| Column | Type | Null | Key |
|---|---|---|---|
| order_id | INTEGER | no | FK → orders.id |
| product_id | INTEGER | no | FK → products.id |
| variant_id | INTEGER | yes | FK → product_variants.id |
| inventory_id | INTEGER | yes | FK → inventory.id |
| product_name | VARCHAR(320) | no |  |
| sku | VARCHAR(64) | no |  |
| unit_price | NUMERIC(12, 2) | no |  |
| quantity | INTEGER | no |  |
| discount_amount | NUMERIC(12, 2) | no |  |
| tax_rate | NUMERIC(5, 4) | no |  |
| tax_amount | NUMERIC(12, 2) | no |  |
| line_total | NUMERIC(12, 2) | no |  |
| returned_quantity | INTEGER | no |  |
| id | INTEGER | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

### order_status_history

| Column | Type | Null | Key |
|---|---|---|---|
| order_id | INTEGER | no | FK → orders.id |
| from_status | VARCHAR(24) | yes |  |
| to_status | VARCHAR(24) | no |  |
| actor_id | INTEGER | yes | FK → users.id |
| note | VARCHAR(255) | no |  |
| id | INTEGER | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

### orders

| Column | Type | Null | Key |
|---|---|---|---|
| reference | VARCHAR(24) | no | unique |
| user_id | INTEGER | no | FK → users.id |
| idempotency_key | VARCHAR(80) | no |  |
| status | VARCHAR(24) | no |  |
| subtotal | NUMERIC(12, 2) | no |  |
| discount_amount | NUMERIC(12, 2) | no |  |
| tax_amount | NUMERIC(12, 2) | no |  |
| shipping_amount | NUMERIC(12, 2) | no |  |
| total | NUMERIC(12, 2) | no |  |
| currency | VARCHAR(3) | no |  |
| shipping_method | VARCHAR(32) | no |  |
| shipping_address | JSONB | no |  |
| billing_address | JSONB | no |  |
| coupon_code | VARCHAR(40) | yes |  |
| payment_reference | VARCHAR(120) | yes |  |
| expires_at | DATETIME | yes |  |
| paid_at | DATETIME | yes |  |
| delivered_at | DATETIME | yes |  |
| stock_state | VARCHAR(12) | no |  |
| id | INTEGER | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

### password_reset_tokens

| Column | Type | Null | Key |
|---|---|---|---|
| user_id | INTEGER | no | FK → users.id |
| token_hash | VARCHAR(64) | no | unique |
| expires_at | DATETIME | no |  |
| used_at | DATETIME | yes |  |
| id | INTEGER | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

### payment_events

| Column | Type | Null | Key |
|---|---|---|---|
| provider | VARCHAR(16) | no |  |
| event_id | VARCHAR(255) | no |  |
| event_type | VARCHAR(80) | no |  |
| payment_id | INTEGER | yes | FK → payments.id |
| payload | JSONB | no |  |
| id | INTEGER | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

### payment_transactions

| Column | Type | Null | Key |
|---|---|---|---|
| payment_id | INTEGER | no | FK → payments.id |
| kind | VARCHAR(24) | no |  |
| status | VARCHAR(24) | no |  |
| amount | NUMERIC(12, 2) | no |  |
| provider_ref | VARCHAR(255) | yes |  |
| id | INTEGER | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

### payments

| Column | Type | Null | Key |
|---|---|---|---|
| order_id | INTEGER | no | FK → orders.id |
| provider | VARCHAR(16) | no |  |
| status | VARCHAR(24) | no |  |
| amount | NUMERIC(12, 2) | no |  |
| refunded_amount | NUMERIC(12, 2) | no |  |
| currency | VARCHAR(3) | no |  |
| session_ref | VARCHAR(255) | yes | unique |
| intent_ref | VARCHAR(255) | yes |  |
| checkout_url | VARCHAR(2000) | yes |  |
| failure_reason | VARCHAR(255) | yes |  |
| id | INTEGER | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

### permissions

| Column | Type | Null | Key |
|---|---|---|---|
| code | VARCHAR(64) | no | unique |
| description | VARCHAR(255) | no |  |
| id | INTEGER | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

### product_attributes

| Column | Type | Null | Key |
|---|---|---|---|
| product_id | INTEGER | no | FK → products.id |
| name | VARCHAR(80) | no |  |
| value | VARCHAR(200) | no |  |
| id | INTEGER | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

### product_categories

| Column | Type | Null | Key |
|---|---|---|---|
| product_id | INTEGER | no | PK, FK → products.id |
| category_id | INTEGER | no | PK, FK → categories.id |

### product_images

| Column | Type | Null | Key |
|---|---|---|---|
| product_id | INTEGER | no | FK → products.id |
| file_id | INTEGER | yes | FK → uploaded_files.id |
| url | VARCHAR(500) | no |  |
| alt_text | VARCHAR(200) | no |  |
| position | INTEGER | no |  |
| id | INTEGER | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

### product_reviews

| Column | Type | Null | Key |
|---|---|---|---|
| product_id | INTEGER | no | FK → products.id |
| user_id | INTEGER | no | FK → users.id |
| rating | INTEGER | no |  |
| title | VARCHAR(150) | no |  |
| content | TEXT | no |  |
| status | VARCHAR(16) | no |  |
| verified_purchase | BOOLEAN | no |  |
| id | INTEGER | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

### product_variants

| Column | Type | Null | Key |
|---|---|---|---|
| product_id | INTEGER | no | FK → products.id |
| sku | VARCHAR(64) | no | unique |
| name | VARCHAR(120) | no |  |
| price_delta | NUMERIC(12, 2) | no |  |
| is_active | BOOLEAN | no |  |
| id | INTEGER | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

### products

| Column | Type | Null | Key |
|---|---|---|---|
| sku | VARCHAR(64) | no | unique |
| name | VARCHAR(200) | no |  |
| slug | VARCHAR(220) | no | unique |
| short_description | VARCHAR(300) | no |  |
| description | TEXT | no |  |
| brand | VARCHAR(100) | no |  |
| price | NUMERIC(12, 2) | no |  |
| discount_price | NUMERIC(12, 2) | yes |  |
| tax_rate | NUMERIC(5, 4) | yes |  |
| currency | VARCHAR(3) | no |  |
| status | VARCHAR(16) | no |  |
| is_featured | BOOLEAN | no |  |
| rating_avg | NUMERIC(3, 2) | no |  |
| review_count | INTEGER | no |  |
| sales_count | INTEGER | no |  |
| deleted_at | DATETIME | yes |  |
| id | INTEGER | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

### promotions

| Column | Type | Null | Key |
|---|---|---|---|
| name | VARCHAR(120) | no |  |
| percent | NUMERIC(5, 2) | no |  |
| category_id | INTEGER | yes | FK → categories.id |
| starts_at | DATETIME | yes |  |
| ends_at | DATETIME | yes |  |
| is_active | BOOLEAN | no |  |
| id | INTEGER | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

### refresh_tokens

| Column | Type | Null | Key |
|---|---|---|---|
| session_id | INTEGER | no | FK → user_sessions.id |
| token_hash | VARCHAR(64) | no | unique |
| expires_at | DATETIME | no |  |
| used_at | DATETIME | yes |  |
| id | INTEGER | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

### refund_transactions

| Column | Type | Null | Key |
|---|---|---|---|
| refund_id | INTEGER | no | FK → refunds.id |
| status | VARCHAR(16) | no |  |
| provider_ref | VARCHAR(255) | yes |  |
| message | VARCHAR(255) | no |  |
| id | INTEGER | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

### refunds

| Column | Type | Null | Key |
|---|---|---|---|
| payment_id | INTEGER | no | FK → payments.id |
| order_id | INTEGER | no | FK → orders.id |
| return_id | INTEGER | yes | FK → return_requests.id |
| amount | NUMERIC(12, 2) | no |  |
| reason | VARCHAR(255) | no |  |
| status | VARCHAR(16) | no |  |
| actor_id | INTEGER | yes | FK → users.id |
| provider_ref | VARCHAR(255) | yes |  |
| id | INTEGER | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

### report_exports

| Column | Type | Null | Key |
|---|---|---|---|
| requested_by | INTEGER | yes | FK → users.id |
| kind | VARCHAR(24) | no |  |
| format | VARCHAR(8) | no |  |
| filters | JSONB | no |  |
| status | VARCHAR(12) | no |  |
| row_count | INTEGER | no |  |
| content | TEXT | yes |  |
| id | INTEGER | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

### return_items

| Column | Type | Null | Key |
|---|---|---|---|
| return_id | INTEGER | no | FK → return_requests.id |
| order_item_id | INTEGER | no | FK → order_items.id |
| quantity | INTEGER | no |  |
| id | INTEGER | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

### return_requests

| Column | Type | Null | Key |
|---|---|---|---|
| order_id | INTEGER | no | FK → orders.id |
| user_id | INTEGER | no | FK → users.id |
| status | VARCHAR(16) | no |  |
| reason | TEXT | no |  |
| inspection_notes | TEXT | yes |  |
| decided_by | INTEGER | yes | FK → users.id |
| order_status_before | VARCHAR(24) | no |  |
| id | INTEGER | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

### role_permissions

| Column | Type | Null | Key |
|---|---|---|---|
| role_id | INTEGER | no | PK, FK → roles.id |
| permission_id | INTEGER | no | PK, FK → permissions.id |

### roles

| Column | Type | Null | Key |
|---|---|---|---|
| name | VARCHAR(64) | no | unique |
| description | VARCHAR(255) | no |  |
| is_system | BOOLEAN | no |  |
| id | INTEGER | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

### shipments

| Column | Type | Null | Key |
|---|---|---|---|
| order_id | INTEGER | no | FK → orders.id |
| carrier | VARCHAR(64) | no |  |
| tracking_number | VARCHAR(64) | no | unique |
| status | VARCHAR(24) | no |  |
| shipped_at | DATETIME | yes |  |
| delivered_at | DATETIME | yes |  |
| id | INTEGER | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

### support_messages

| Column | Type | Null | Key |
|---|---|---|---|
| ticket_id | INTEGER | no | FK → support_tickets.id |
| author_id | INTEGER | no | FK → users.id |
| body | TEXT | no |  |
| is_staff | BOOLEAN | no |  |
| file_id | INTEGER | yes | FK → uploaded_files.id |
| id | INTEGER | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

### support_tickets

| Column | Type | Null | Key |
|---|---|---|---|
| user_id | INTEGER | no | FK → users.id |
| assignee_id | INTEGER | yes | FK → users.id |
| subject | VARCHAR(200) | no |  |
| category | VARCHAR(24) | no |  |
| priority | VARCHAR(12) | no |  |
| status | VARCHAR(16) | no |  |
| id | INTEGER | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

### uploaded_files

| Column | Type | Null | Key |
|---|---|---|---|
| owner_id | INTEGER | yes | FK → users.id |
| purpose | VARCHAR(24) | no |  |
| original_name | VARCHAR(255) | no |  |
| storage_path | VARCHAR(255) | no | unique |
| content_type | VARCHAR(100) | no |  |
| size | INTEGER | no |  |
| is_public | BOOLEAN | no |  |
| return_id | INTEGER | yes | FK → return_requests.id |
| deleted_at | DATETIME | yes |  |
| id | INTEGER | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

### user_roles

| Column | Type | Null | Key |
|---|---|---|---|
| user_id | INTEGER | no | PK, FK → users.id |
| role_id | INTEGER | no | PK, FK → roles.id |

### user_sessions

| Column | Type | Null | Key |
|---|---|---|---|
| public_id | VARCHAR(64) | no | unique |
| user_id | INTEGER | no | FK → users.id |
| ip_address | VARCHAR(64) | yes |  |
| user_agent | VARCHAR(255) | yes |  |
| last_seen_at | DATETIME | no |  |
| expires_at | DATETIME | no |  |
| revoked_at | DATETIME | yes |  |
| id | INTEGER | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

### users

| Column | Type | Null | Key |
|---|---|---|---|
| email | VARCHAR(255) | no | unique |
| password_hash | VARCHAR(255) | no |  |
| first_name | VARCHAR(80) | no |  |
| last_name | VARCHAR(80) | no |  |
| phone | VARCHAR(32) | yes |  |
| is_active | BOOLEAN | no |  |
| email_verified_at | DATETIME | yes |  |
| terms_accepted_at | DATETIME | yes |  |
| locked_until | DATETIME | yes |  |
| failed_logins | INTEGER | no |  |
| last_login_at | DATETIME | yes |  |
| totp_secret | VARCHAR(255) | yes |  |
| totp_enabled | BOOLEAN | no |  |
| totp_last_step | INTEGER | yes |  |
| id | INTEGER | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

### wishlist_items

| Column | Type | Null | Key |
|---|---|---|---|
| wishlist_id | INTEGER | no | FK → wishlists.id |
| product_id | INTEGER | no | FK → products.id |
| id | INTEGER | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

### wishlists

| Column | Type | Null | Key |
|---|---|---|---|
| user_id | INTEGER | no | FK → users.id |
| id | INTEGER | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |
