# NexaCommerce — Workflows, RBAC Matrix & Business Rules

## 1. User Roles & Permission Matrix

NexaCommerce enforces role-based and permission-based authorization in FastAPI dependencies (`require_roles`, `require_permission`, `assert_owner_or_staff`). Frontend navigation visibility is strictly a UX convenience and never the sole security boundary.

| Permission Code | Module | Guest | Customer | Administrator | Super Administrator |
| :--- | :--- | :---: | :---: | :---: | :---: |
| `catalog:read` | Catalog | Yes | Yes | Yes | Yes |
| `catalog:sku_search` | Catalog | - | - | Yes | Yes |
| `cart:manage` | Shopping | Guest Token | Yes | Yes | Yes |
| `orders:create` | Orders | - | Yes | Yes | Yes |
| `orders:read_own` | Orders | - | Yes (Owner) | Yes | Yes |
| `returns:request` | Returns | - | Yes (Owner) | Yes | Yes |
| `reviews:write` | Reviews | - | Yes (Owner) | Yes | Yes |
| `support:create` | Support | - | Yes (Owner) | Yes | Yes |
| `products:write` | Catalog | - | - | Yes | Yes |
| `categories:write` | Catalog | - | - | Yes | Yes |
| `inventory:read` / `inventory:write` | Inventory | - | - | Yes | Yes |
| `orders:read_all` / `orders:manage` | Orders | - | - | Yes | Yes |
| `returns:manage` | Returns | - | - | Yes | Yes |
| `refunds:process` | Finance | - | - | Yes | Yes |
| `payments:read_all` | Finance | - | - | Yes | Yes |
| `coupons:manage` | Marketing | - | - | Yes | Yes |
| `reviews:moderate` | Reviews | - | - | Yes | Yes |
| `support:respond` | Support | - | - | Yes | Yes |
| `customers:read` / `customers:manage` | Customers | - | - | Yes (Customers only) | Yes |
| `reports:sales` / `logs:operational` | Reports | - | - | Yes | Yes |
| `admins:manage` | Governance | - | - | - | Yes |
| `roles:manage` | Governance | - | - | - | Yes |
| `settings:manage` | Governance | - | - | - | Yes |
| `integrations:manage` | Governance | - | - | - | Yes |
| `sessions:revoke_any` | Governance | - | - | - | Yes |
| `feature_flags:manage` | Governance | - | - | - | Yes |
| `audit:view_all` / `reports:financial` | Governance | - | - | - | Yes |

---

## 2. Authentication & Session Lifecycle

```mermaid
sequenceDiagram
    actor User
    participant SPA as React SPA
    participant API as FastAPI Auth Service
    participant DB as PostgreSQL
    participant SMTP as Mailpit / SMTP

    User->>SPA: Submit registration + guest_cart_token
    SPA->>API: POST /api/v1/auth/register
    API->>DB: Insert User (bcrypt hash), UserRole(customer), Profile, Session, RefreshToken(sha256)
    API->>DB: Merge active Guest Cart items into User Cart
    API->>SMTP: Dispatch verification email template
    API-->>SPA: 201 Created (access_token, refresh_token, session_id)

    User->>SPA: Protected API call after access token expiry
    SPA->>API: POST /api/v1/auth/refresh
    API->>DB: Verify unrevoked RefreshToken hash & active UserSession
    API->>DB: Revoke old RefreshToken (replaced_by_jti) & store rotated RefreshToken
    API-->>SPA: 200 OK (rotated tokens)
```

### Security Rules
- **Failed Login Lockout**: Five (`MAX_FAILED_LOGIN_ATTEMPTS=5`) consecutive failed password attempts lock the account for `ACCOUNT_LOCKOUT_MINUTES=15` and record `LoginAttempt` + `AuditLog` entries.
- **Refresh Token Rotation**: Every refresh call invalidates the consumed `RefreshToken` (`is_revoked=True`, `replaced_by_jti`) so replay attempts return `401 REFRESH_REVOKED`.
- **Optional TOTP 2FA**: Users who enroll via `/auth/totp/setup` and `/auth/totp/enable` must supply a valid 6-digit RFC 6238 code during login.

---

## 3. Order Lifecycle & State Machine

```mermaid
stateDiagram-v2
    [*] --> pending_payment: Checkout reserves stock (30m TTL)
    pending_payment --> paid: Payment succeeded (commits stock & issues PDF invoice)
    pending_payment --> canceled: Customer/Admin cancel or TTL expiry (releases reserved stock)
    paid --> processing: Admin prepares fulfillment
    paid --> shipped: Carrier label & tracking generated
    paid --> canceled: Pre-shipment cancellation (restocks sold units)
    processing --> shipped: Carrier label & tracking generated
    processing --> canceled: Pre-shipment cancellation
    shipped --> delivered: Carrier confirms delivery
    paid --> return_requested: Customer submits return
    shipped --> return_requested: Customer submits return
    delivered --> return_requested: Customer submits return
    return_requested --> returned: Warehouse inspects & restocks
    return_requested --> partially_refunded: Partial refund issued
    return_requested --> refunded: Full refund issued
    returned --> partially_refunded: Partial refund issued
    returned --> refunded: Full refund issued
    partially_refunded --> refunded: Remaining balance refunded
```

---

## 4. Payment & Idempotent Webhook Workflow

```mermaid
sequenceDiagram
    actor Customer
    participant SPA as React Checkout
    participant API as Payment Service
    participant GW as Stripe SDK / Sandbox Adapter
    participant DB as PostgreSQL

    Customer->>SPA: Confirm order summary
    SPA->>API: POST /api/v1/orders (idempotency_key)
    API->>DB: Atomic stock reservation (available -> reserved, version + 1)
    API-->>SPA: 201 Order (pending_payment)

    SPA->>API: POST /api/v1/payments/checkout
    API->>GW: Create sandbox session / PaymentIntent
    API->>DB: Record Payment(pending) + PaymentTransaction(authorization)
    API-->>SPA: 201 Payment session

    GW->>API: POST /api/v1/payments/webhook (Stripe-Signature HMAC)
    API->>DB: Check PaymentEvent.provider_event_id uniqueness
    alt Duplicate webhook event
        API-->>GW: 200 OK (duplicate=true, no side effects)
    else New succeeded event
        API->>DB: Payment -> succeeded, Order -> paid
        API->>DB: Commit inventory (reserved -> sold) & generate PDF Invoice
        API-->>GW: 200 OK (processed)
    end
```

---

## 5. Return & Refund Workflow

```mermaid
flowchart TD
    A["Customer selects paid/delivered Order"] --> B["POST /api/v1/orders/{id}/returns"]
    B --> C{"Validate item quantities <= (ordered - returned)"}
    C -- Invalid --> D["400 INVALID_RETURN_QUANTITY"]
    C -- Valid --> E["Create ReturnRequest + proportional refund estimate"]
    E --> F["Admin inspects via PATCH /api/v1/admin/returns/{id}"]
    F -- Rejected --> G["Status: rejected + customer notified"]
    F -- Approved --> H["Increment returned_quantity & restock Inventory"]
    H --> I["POST /api/v1/admin/refunds (Partial or Full)"]
    I --> J{"Validate amount <= (payment.amount - payment.refunded_amount)"}
    J -- Valid --> K["Issue gateway refund + update Payment & Order status + notify customer"]
```

---

## 6. Documented Business Rules

1. **Authoritative Totals**: Frontend displays cart totals from `/api/v1/cart`, and `/api/v1/orders` recalculates line prices, discounts, proportional line taxes, and shipping rates directly from database records. Client-supplied prices are never trusted.
2. **Concurrency-Safe Stock Reservations**: `reserve_stock()` executes an atomic conditional SQL update (`WHERE id = :id AND version = :ver AND available_stock >= :qty`) combined with row-level `FOR UPDATE` locking on PostgreSQL, preventing overselling or negative stock under concurrent checkouts.
3. **Proportional Tax & Discount Allocation**: Order-level coupon discounts reduce taxable line amounts proportionally (`discount_ratio = (subtotal - discount) / subtotal`) before applying each product's `tax_rate`.
4. **Shipping Threshold**: Standard shipping is free (`$0.00`) when post-discount subtotal meets `FREE_SHIPPING_THRESHOLD` (`$100.00`), `$9.99` below threshold, and `$24.99` for Express Priority Air.
5. **Verified Purchase Reviews**: When a customer submits a product review, the backend queries `orders` + `order_items` for any paid/shipped/delivered order containing that `product_id` and sets `is_verified_purchase` automatically.
6. **Maintenance Mode Write-Lock**: When SuperAdmin enables `maintenance_mode`, `RequestContextMiddleware` returns `503 MAINTENANCE_MODE` on non-SuperAdmin mutating HTTP requests while keeping `/health`, `/ready`, `/auth/login`, and `/superadmin/*` operational so SuperAdmin can lift maintenance cleanly.
