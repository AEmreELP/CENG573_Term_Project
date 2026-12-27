# NexaCommerce — Architecture & Database Engineering Specification

## 1. Architectural Pattern: Modular Monolith

NexaCommerce implements a **modular monolithic architecture** separating presentation, HTTP transport, business services, transactional persistence, caching, background maintenance, and external integration adapters.

```mermaid
flowchart LR
    Browser["React + TypeScript SPA"] --> Nginx["Nginx Reverse Proxy (:8080)"]
    Nginx --> FrontendStatic["Frontend Container (Vite Dist)"]
    Nginx --> FastAPI["FastAPI Backend (/api/v1)"]

    subgraph BackendModules["FastAPI Modular Monolith (Python 3.12)"]
        MW["RequestContext & Maintenance Middleware"]
        AuthSvc["Authentication & RBAC Service"]
        CatSvc["Catalog & Search Service"]
        InvSvc["Transactional Inventory Service"]
        CartSvc["Cart & Coupon Discount Engine"]
        OrdSvc["Checkout & Order State Machine"]
        PaySvc["Payment, Webhook & Refund Service"]
        RetSvc["Returns & Inspection Service"]
        FileSvc["Public/Private File & Import/Export Service"]
        SupSvc["Reviews & Support Ticket Service"]
        NotifSvc["Notification & Email Template Service"]
        RepSvc["Reporting & Audit Trail Service"]
        Tasks["Background Cleanup Workers"]
    end

    FastAPI --> MW --> AuthSvc
    MW --> CatSvc
    MW --> InvSvc
    MW --> CartSvc
    MW --> OrdSvc
    MW --> PaySvc
    MW --> RetSvc
    MW --> FileSvc
    MW --> SupSvc
    MW --> RepSvc

    BackendModules --> Postgres[("PostgreSQL 16 (50 Tables)")]
    BackendModules --> Redis[("Redis 7 (Cache & Locks + Memory Fallback)")]
    FileSvc --> Storage[("Local Volume (/data/storage)")]
    PaySvc --> Stripe["Stripe Test SDK / Sandbox Adapter"]
    NotifSvc --> Mailpit["Mailpit / SMTP (:1025 / :8025)"]
    OrdSvc --> Shipping["Configurable Carrier & Tracking Adapter"]
```

### Key Architectural Decisions

1. **Direct `bcrypt` & `PyJWT` Cryptography on Python 3.12**: Avoids deprecated `passlib` / `python-jose` wrappers. Passwords use 12-round salted `bcrypt`; refresh tokens, password-reset tokens, and email-verification tokens store only SHA-256 digests (`token_hash`) in PostgreSQL so raw tokens are never persisted at rest.
2. **Resilient Redis Cache Manager (`app/core/redis_client.py`)**: Product catalog queries, category trees, and transient checkout states are cached in Redis with prefix-based invalidation (`catalog:*`) on any product, category, review, or inventory mutation. If Redis is temporarily unreachable, `CacheManager` degrades gracefully to a thread-safe in-memory TTL store without interrupting customer traffic.
3. **Dual-Mode Payment Gateway (`app/integrations/stripe_service.py`)**: Uses the official `stripe` Python SDK in test mode whenever `PAYMENT_PROVIDER_MODE=stripe` and a non-placeholder `sk_test_...` key is supplied, while defaulting to a deterministic `MockSandboxPaymentAdapter` (`PAYMENT_PROVIDER_MODE=mock`) for offline academic evaluation without external credentials. Raw card numbers and CVV codes are never collected or stored.
4. **Public vs. Private Storage Isolation (`app/services/file_service.py`)**: Public catalog images live under `storage/public/products` and are served statically, whereas customer profile avatars, support attachments, return evidence, CSV imports, report exports, and ReportLab PDF invoices live under `storage/private/*` and enforce strict owner-or-staff RBAC checks before streaming.

---

## 2. Relational Database Schema (50 Tables)

All monetary amounts use fixed-point `NUMERIC(12, 2)` columns (`Numeric(5, 4)` for tax rates) to eliminate floating-point rounding drift. Timestamps use timezone-aware UTC `TIMESTAMP WITH TIME ZONE`.

### Domain Breakdown

1. **Identity & Access Management (10 tables)**:
   `users`, `roles`, `permissions`, `user_roles`, `role_permissions`, `user_sessions`, `refresh_tokens`, `password_reset_tokens`, `email_verification_tokens`, `login_attempts`
2. **Customer Management (5 tables)**:
   `customer_profiles`, `addresses`, `notification_preferences`, `wishlists`, `wishlist_items`
3. **Product & Inventory Management (9 tables)**:
   `categories`, `products`, `product_categories`, `product_images`, `product_variants`, `product_attributes`, `product_reviews`, `inventory`, `inventory_movements`
4. **Shopping & Discounts (5 tables)**:
   `carts`, `cart_items`, `coupons`, `coupon_usages`, `promotions`
5. **Order & Fulfillment Management (7 tables)**:
   `orders`, `order_items`, `order_status_history`, `shipments`, `invoices`, `return_requests`, `return_items`
6. **Financial Management (5 tables)**:
   `payments`, `payment_transactions`, `payment_events`, `refunds`, `refund_transactions`
7. **Administrative & Operations Management (9 tables)**:
   `audit_logs`, `application_settings`, `integration_settings`, `feature_flags`, `notifications`, `support_tickets`, `support_messages`, `uploaded_files`, `report_exports`

---

## 3. Entity Relationship Diagram

```mermaid
erDiagram
    USERS ||--o{ USER_ROLES : "assigned"
    ROLES ||--o{ USER_ROLES : "grants"
    ROLES ||--o{ ROLE_PERMISSIONS : "contains"
    PERMISSIONS ||--o{ ROLE_PERMISSIONS : "mapped_to"
    USERS ||--o{ USER_SESSIONS : "opens"
    USER_SESSIONS ||--o{ REFRESH_TOKENS : "rotates"
    USERS ||--o| CUSTOMER_PROFILES : "has"
    USERS ||--o{ ADDRESSES : "manages"
    USERS ||--o| NOTIFICATION_PREFERENCES : "configures"
    USERS ||--o{ WISHLISTS : "maintains"
    WISHLISTS ||--o{ WISHLIST_ITEMS : "contains"

    CATEGORIES ||--o{ PRODUCT_CATEGORIES : "classifies"
    PRODUCTS ||--o{ PRODUCT_CATEGORIES : "belongs_to"
    PRODUCTS ||--o{ PRODUCT_IMAGES : "displays"
    PRODUCTS ||--o{ PRODUCT_VARIANTS : "offers"
    PRODUCTS ||--o{ PRODUCT_ATTRIBUTES : "describes"
    PRODUCTS ||--o{ PRODUCT_REVIEWS : "receives"
    PRODUCTS ||--o{ INVENTORY : "tracks"
    PRODUCT_VARIANTS ||--o| INVENTORY : "tracks_variant"
    INVENTORY ||--o{ INVENTORY_MOVEMENTS : "audits"

    USERS ||--o{ CARTS : "owns"
    CARTS ||--o{ CART_ITEMS : "holds"
    COUPONS ||--o{ CARTS : "discounts"
    COUPONS ||--o{ COUPON_USAGES : "records"

    USERS ||--o{ ORDERS : "places"
    ORDERS ||--o{ ORDER_ITEMS : "snapshots"
    ORDERS ||--o{ ORDER_STATUS_HISTORY : "transitions"
    ORDERS ||--o{ SHIPMENTS : "dispatches"
    ORDERS ||--o| INVOICES : "bills"
    ORDERS ||--o{ RETURN_REQUESTS : "returns"
    RETURN_REQUESTS ||--o{ RETURN_ITEMS : "itemizes"

    ORDERS ||--o{ PAYMENTS : "settles"
    PAYMENTS ||--o{ PAYMENT_TRANSACTIONS : "logs"
    PAYMENTS ||--o{ PAYMENT_EVENTS : "deduplicates"
    PAYMENTS ||--o{ REFUNDS : "reverses"
    REFUNDS ||--o{ REFUND_TRANSACTIONS : "records"

    USERS ||--o{ SUPPORT_TICKETS : "submits"
    SUPPORT_TICKETS ||--o{ SUPPORT_MESSAGES : "threads"
    USERS ||--o{ UPLOADED_FILES : "uploads"
    USERS ||--o{ AUDIT_LOGS : "triggers"
```

### Principal Relationships Explained

- **RBAC Many-to-Many**: `users` join to `roles` via `user_roles`, and `roles` join to `permissions` via `role_permissions`. Sessions (`user_sessions`) own rotated `refresh_tokens`, enabling granular per-device revocation or global SuperAdmin session termination.
- **Catalog & Variant Inventory**: A `Product` may have zero or more `ProductVariant` rows. `Inventory` has a composite uniqueness constraint `(product_id, variant_id)` and an optimistic `version` counter, while every stock mutation appends an immutable `InventoryMovement` ledger entry.
- **Historical Order Snapshots**: `Order` stores immutable JSON address snapshots (`shipping_address_snapshot`, `billing_address_snapshot`) and `OrderItem` stores `sku_snapshot`, `product_name_snapshot`, `unit_price`, and `tax_rate` at purchase time so subsequent catalog price edits or address soft-deletions never corrupt historical financial records.
- **Financial & Webhook Ledger**: `Order` links to one or more `Payment` attempts (allowing retries after a failed attempt). Each `Payment` records low-level `PaymentTransaction` entries, deduplicated `PaymentEvent` webhook payloads (`provider_event_id` unique index), and partial/full `Refund` + `RefundTransaction` records.
