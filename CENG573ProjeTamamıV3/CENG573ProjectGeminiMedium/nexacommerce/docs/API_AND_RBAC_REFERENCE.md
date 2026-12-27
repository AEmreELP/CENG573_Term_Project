# NexaCommerce — REST API (`/api/v1`), RBAC Matrix & Business Rules

All interactive OpenAPI 3.1 schemas are served live at `/docs` (Swagger UI), `/redoc`, and `/openapi.json`. Every error response conforms to the standardized envelope:

```json
{
  "error": "error_code_identifier",
  "message": "Human-readable explanation",
  "details": null,
  "request_id": "uuid-v4"
}
```

---

## 1. Role-Based Access Control (RBAC) Matrix

| Capability / Resource | Guest | Customer | Administrator | Super Administrator |
| --- | :---: | :---: | :---: | :---: |
| Browse catalog, categories, search, filters, public reviews | Yes | Yes | Yes | Yes |
| Guest cart (`X-Guest-Token`) & coupon preview | Yes | Yes | Yes | Yes |
| Register, Login, Forgot/Reset Password, Verify Email | Yes | Yes | Yes | Yes |
| Manage own profile, avatar, addresses, sessions, TOTP 2FA | — | Yes | Yes | Yes |
| Place orders, pay in sandbox, download own PDF invoices | — | Yes | Yes | Yes |
| Cancel eligible own orders, request returns, write/edit own reviews | — | Yes | Yes | Yes |
| SKU search, product/category/variant CRUD, CSV product/inventory import | — | — | Yes | Yes |
| Inventory adjustments, order status transitions, return inspections | — | — | Yes | Yes |
| Initiate partial/full refunds, create coupons/promotions, moderate reviews | — | — | Yes | Yes |
| View/update customer accounts (cannot edit Admin/Super Admin accounts) | — | — | Yes | Yes |
| Sales reports, CSV/JSON exports, operational logs | — | — | Yes | Yes |
| Create/manage Administrators, Roles & Permission assignments | — | — | — | **Yes** |
| System settings, tax/shipping config, feature flags, maintenance mode | — | — | — | **Yes** |
| External integration config (masked secrets), revoke any active session | — | — | — | **Yes** |
| System-wide audit logs & platform financial reconciliation reports | — | — | — | **Yes** |

---

## 2. Versioned REST Endpoint Summary (`/api/v1`)

### System
- `GET /health` & `GET /api/v1/health` — Liveness probe (`200 OK`).
- `GET /ready` & `GET /api/v1/ready` — Database, Redis cache, and payment gateway readiness check (`200` / `503`).

### Authentication (`/api/v1/auth`)
- `POST /auth/register` — Creates customer account, profile, wishlist, verification token, session, and JWT/refresh tokens (`201`, `409`, `422`).
- `POST /auth/login` — Authenticates credentials (+ optional TOTP), tracks login attempts, enforces 5-attempt lockout, and merges guest cart (`200`, `401`, `403`).
- `POST /auth/logout` — Revokes current session and refresh tokens (`200`).
- `POST /auth/refresh` — Rotates opaque refresh token and issues new JWT access token (`200`, `401`).
- `POST /auth/forgot-password` & `POST /auth/reset-password` — Issues 30-minute reset token and resets password while revoking active sessions (`200`, `400`).
- `POST /auth/verify-email` — Verifies account email token (`200`, `400`).
- `POST /auth/change-password` — Updates password and revokes other sessions (`200`, `400`).
- `GET /auth/sessions` & `DELETE /auth/sessions/{session_id}` — Lists and terminates user sessions (`200`, `404`).
- `POST /auth/totp/setup`, `POST /auth/totp/enable`, `POST /auth/totp/disable` — Optional TOTP 2FA lifecycle.

### Customer Account (`/api/v1/users/me`)
- `GET /users/me` & `PATCH /users/me` — Profile retrieval and update.
- `GET /users/me/addresses`, `POST /users/me/addresses`, `PATCH /users/me/addresses/{id}`, `DELETE /users/me/addresses/{id}` — Shipping and billing address CRUD.
- `GET /users/me/orders` — Paginated customer order history.
- `GET /users/me/notifications`, `PATCH /users/me/notifications/{id}/read`, `GET|PATCH /users/me/notification-preferences` — Notification history & email preferences.
- `GET|POST /users/me/wishlist` & `DELETE /users/me/wishlist/{product_id}` — Customer wishlist.
- `GET /users/me/reviews`, `GET /users/me/returns`, `GET /users/me/refunds`, `GET /users/me/activity`.

### Product Catalog & Reviews (`/api/v1`)
- `GET /products` & `GET /products/search` — Search, filter (`category_id`, `category_slug`, `brand`, `min_price`, `max_price`, `in_stock`, `min_rating`, `discounted_only`, `featured_only`, staff-only `sku`), sort (`newest`, `price_asc`, `price_desc`, `popularity`), and paginate.
- `GET /products/brands`, `GET /products/{id_or_slug}`, `GET /products/{product_id}/related`.
- `GET /categories`, `GET /categories/{id_or_slug}`.
- `GET /products/{product_id}/reviews`, `POST /products/{product_id}/reviews` (Auth), `PATCH /reviews/{review_id}` (Owner), `DELETE /reviews/{review_id}` (Owner/Staff).

### Shopping Cart (`/api/v1/cart`)
- `GET /cart`, `POST /cart/items`, `PATCH /cart/items/{item_id}`, `DELETE /cart/items/{item_id}`, `POST /cart/coupon`, `DELETE /cart/coupon`, `PATCH /cart/shipping-method`, `POST /cart/merge`.

### Orders & Invoices (`/api/v1/orders`)
- `POST /orders` — Multi-step order creation with idempotency key, coupon validation, stock reservation, and PDF invoice generation (`201`, `400`, `409`).
- `GET /orders`, `GET /orders/{order_id}` (Owner/Staff), `POST /orders/{order_id}/cancel`, `GET /orders/{order_id}/invoice` (`application/pdf`), `POST /orders/{order_id}/returns`.

### Payments (`/api/v1/payments`)
- `POST /payments/checkout` — Creates Stripe test session or sandbox mock session (`201`).
- `GET /payments/{payment_id}`, `POST /payments/{payment_id}/confirm`, `POST /payments/{payment_id}/fail`.
- `POST /payments/webhook` — Verifies `Stripe-Signature` HMAC and processes payment events idempotently.

### Files & Customer Support (`/api/v1`)
- `POST /files/upload` (`product_image`, `profile_avatar`, `support_attachment`, `return_attachment`), `GET /files/{file_id}` (public or owner/staff), `DELETE /files/{file_id}`.
- `GET /support/tickets`, `POST /support/tickets`, `GET /support/tickets/{ticket_id}`, `POST /support/tickets/{ticket_id}/messages`, `PATCH /support/tickets/{ticket_id}`.

### Administration (`/api/v1/admin` — Role: `admin` or `super_admin`)
- `GET /admin/dashboard`, `GET /admin/users`, `GET|PATCH /admin/users/{user_id}`.
- `GET|POST /admin/products`, `PATCH|DELETE /admin/products/{product_id}`, `GET|POST /admin/categories`, `PATCH /admin/categories/{category_id}`.
- `GET /admin/orders`, `PATCH /admin/orders/{order_id}/status`, `GET /admin/returns`, `PATCH /admin/returns/{return_id}`.
- `GET /admin/payments`, `GET|POST /admin/refunds`, `GET /admin/inventory`, `PATCH /admin/inventory/{inventory_id}`, `GET /admin/inventory/movements`.
- `GET|POST /admin/coupons`, `PATCH /admin/coupons/{coupon_id}`, `GET|POST /admin/promotions`, `GET /admin/reviews`, `PATCH /admin/reviews/{review_id}`.
- `POST /admin/import/products`, `POST /admin/import/inventory`, `GET /admin/export/orders`, `GET /admin/export/{report_type}`, `GET /admin/reports/sales`, `GET /admin/logs`.

### Super Administration (`/api/v1/superadmin` — Role: `super_admin` strictly)
- `GET /superadmin/dashboard`, `GET|POST /superadmin/admins`, `PATCH /superadmin/admins/{admin_id}`.
- `GET|POST /superadmin/roles`, `PATCH /superadmin/roles/{role_id}`, `GET /superadmin/permissions`.
- `GET|PATCH /superadmin/settings`, `GET /superadmin/integrations`, `PATCH /superadmin/integrations/{integration_id}` (secrets masked).
- `GET /superadmin/sessions`, `DELETE /superadmin/sessions/{session_id}`, `GET /superadmin/audit-logs`, `GET /superadmin/reports/financial`, `POST /superadmin/maintenance/run-cleanup`.

---

## 3. Documented Business Rules (Section 32)

1. **Authoritative Pricing & Totals**: Order totals are computed exclusively on the backend (`subtotal - coupon/promotion discount + proportional per-item tax + tier shipping`).
2. **Coupon Eligibility**: Enforces active flag, start/expiration timestamps, minimum order subtotal, global `usage_limit`, `per_customer_limit`, maximum discount cap, and product/category scoping.
3. **Stock Reservation & Finalization**: `POST /orders` atomically decrements `available_stock` and increments `reserved_stock`. Payment confirmation moves `reserved_stock -> sold_stock`. Order cancellation or reservation expiration restores stock to `available_stock`.
4. **Return & Refund Bounds**: Customers can only return items from `shipped`, `delivered`, or `partially_refunded` orders up to `purchased_quantity - already_returned_quantity`. Refunds cannot exceed `payment.amount - payment.refunded_amount`.
5. **Privilege Escalation Prevention**: `admin` users cannot modify `admin` or `super_admin` accounts, cannot access `/api/v1/superadmin/*`, and `super_admin` users cannot deactivate or demote their own active session account.
