# NexaCommerce — REST API Endpoint Inventory (`/api/v1`)

Interactive OpenAPI 3.1 documentation and Swagger UI are served automatically at `/docs` (and ReDoc at `/redoc`, raw schema at `/openapi.json`).

All error responses follow a standardized envelope:

```json
{
  "detail": "Human-readable error summary",
  "error": {
    "code": "MACHINE_READABLE_CODE",
    "message": "Human-readable error summary",
    "details": null,
    "request_id": "a1b2c3d4e5f6"
  }
}
```

## 1. System & Health
| Method | Path | Auth | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/health` | Public | Liveness probe returning service status and UTC timestamp |
| `GET` | `/api/v1/ready` | Public | Readiness probe checking PostgreSQL, Redis mode, and integrations |
| `GET` | `/api/v1/public-config` | Public | Storefront currency, shipping thresholds, feature flags, maintenance flag |

## 2. Authentication (`/api/v1/auth`)
| Method | Path | Auth | Description |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/auth/register` | Public | Register customer account, merge guest cart, send verification email (`201`) |
| `POST` | `/api/v1/auth/login` | Public | Authenticate with lockout protection, optional TOTP, and guest cart merge (`200`) |
| `POST` | `/api/v1/auth/logout` | Bearer | Revoke active session and refresh tokens (`200`) |
| `POST` | `/api/v1/auth/refresh` | Public | Rotate refresh token and issue fresh access token (`200` / `401`) |
| `POST` | `/api/v1/auth/forgot-password` | Public | Generate 1-hour password reset token and dispatch email (`200`) |
| `POST` | `/api/v1/auth/reset-password` | Public | Reset password with token and revoke active sessions (`200` / `400`) |
| `POST` | `/api/v1/auth/verify-email` | Public | Confirm email address using verification token (`200` / `400`) |
| `POST` | `/api/v1/auth/change-password` | Bearer | Change password after verifying current password (`200` / `401`) |
| `GET` | `/api/v1/auth/sessions` | Bearer | List active and historical sessions for caller (`200`) |
| `DELETE` | `/api/v1/auth/sessions/{session_id}` | Bearer | Revoke a specific session owned by caller (`200` / `404`) |
| `POST` | `/api/v1/auth/totp/setup` | Bearer | Provision TOTP secret and `otpauth://` URI (`200`) |
| `POST` | `/api/v1/auth/totp/enable` | Bearer | Verify 6-digit code and enable 2FA (`200` / `400`) |
| `POST` | `/api/v1/auth/totp/disable` | Bearer | Disable TOTP 2FA (`200` / `400`) |

## 3. Customer Account (`/api/v1/users`)
| Method | Path | Auth | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/users/me` | Bearer | Current user profile, roles, permissions, loyalty points (`200`) |
| `PATCH` | `/api/v1/users/me` | Bearer | Update personal details, avatar file ID, company, currency (`200`) |
| `GET` | `/api/v1/users/me/addresses` | Bearer | List saved shipping and billing addresses (`200`) |
| `POST` | `/api/v1/users/me/addresses` | Bearer | Create shipping/billing address (`201`) |
| `PATCH` | `/api/v1/users/me/addresses/{address_id}` | Bearer | Update saved address (`200` / `404`) |
| `DELETE` | `/api/v1/users/me/addresses/{address_id}` | Bearer | Soft-delete address (`200` / `404`) |
| `GET` | `/api/v1/users/me/orders` | Bearer | Paginated personal order history (`200`) |
| `GET` | `/api/v1/users/me/returns` | Bearer | Personal return requests (`200`) |
| `GET` | `/api/v1/users/me/refunds` | Bearer | Personal processed refunds (`200`) |
| `GET` | `/api/v1/users/me/notifications` | Bearer | Paginated transactional notification history (`200`) |
| `PATCH` | `/api/v1/users/me/notifications/{id}/read` | Bearer | Mark notification read (`200`) |
| `GET` / `PATCH` | `/api/v1/users/me/preferences` | Bearer | View or update email notification preferences (`200`) |
| `GET` / `POST` | `/api/v1/users/me/wishlist` | Bearer | List or add saved wishlist items (`200` / `201`) |
| `DELETE` | `/api/v1/users/me/wishlist/{item_id}` | Bearer | Remove wishlist item (`200`) |
| `GET` | `/api/v1/users/me/reviews` | Bearer | List product reviews submitted by caller (`200`) |
| `GET` | `/api/v1/users/me/activity` | Bearer | View personal security and account audit activity (`200`) |

## 4. Product Catalog & Reviews (`/api/v1/products`, `/categories`, `/reviews`)
| Method | Path | Auth | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/categories` | Public | Active categories with product counts (`200`) |
| `GET` | `/api/v1/categories/{category_id}` | Public | Category detail by ID or slug (`200` / `404`) |
| `GET` | `/api/v1/products` | Public | Filter, sort, and paginate products (`200`) |
| `GET` | `/api/v1/products/search` | Public / Staff | Combined keyword & filter search (`sku` enabled for staff) (`200`) |
| `GET` | `/api/v1/products/promotions` | Public | Active promotional campaigns (`200`) |
| `GET` | `/api/v1/products/brands` | Public | Distinct active catalog brands (`200`) |
| `GET` | `/api/v1/products/{product_id}` | Public | Full product details, variants, images, attributes, related items (`200`) |
| `GET` | `/api/v1/products/{product_id}/reviews` | Public | Paginated approved product reviews (`200`) |
| `POST` | `/api/v1/products/{product_id}/reviews` | Bearer | Submit product review with verified-purchase detection (`201`) |
| `PATCH` | `/api/v1/reviews/{review_id}` | Owner / Staff | Edit own product review (`200` / `403`) |
| `DELETE` | `/api/v1/reviews/{review_id}` | Owner / Staff | Soft-delete review and recalculate product rating (`200`) |

## 5. Shopping Cart (`/api/v1/cart`)
| Method | Path | Auth | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/cart` | Guest / Bearer | Retrieve active cart and authoritative totals (`200`) |
| `POST` | `/api/v1/cart/items` | Guest / Bearer | Add product or variant with stock check (`201` / `409`) |
| `PATCH` | `/api/v1/cart/items/{item_id}` | Guest / Bearer | Update quantity (`0` removes item) (`200` / `409`) |
| `DELETE` | `/api/v1/cart/items/{item_id}` | Guest / Bearer | Remove cart item (`200`) |
| `POST` | `/api/v1/cart/coupon` | Guest / Bearer | Validate and apply discount coupon (`200` / `400`) |
| `DELETE` | `/api/v1/cart/coupon` | Guest / Bearer | Remove applied coupon (`200`) |
| `PATCH` | `/api/v1/cart/shipping` | Guest / Bearer | Set `standard` or `express` shipping method (`200`) |

## 6. Orders, Invoices, Returns & Payments (`/api/v1/orders`, `/payments`)
| Method | Path | Auth | Description |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/orders` | Bearer | Create order from cart, validate coupon, reserve stock (`201` / `409`) |
| `GET` | `/api/v1/orders` | Bearer | List caller's paginated orders (`200`) |
| `GET` | `/api/v1/orders/{order_id}` | Owner / Staff | Order details, items, status history, shipments (`200` / `403`) |
| `POST` | `/api/v1/orders/{order_id}/cancel` | Owner / Staff | Cancel eligible order and release/restock inventory (`200` / `422`) |
| `GET` | `/api/v1/orders/{order_id}/invoice` | Owner / Staff | Stream generated PDF tax invoice (`200 application/pdf`) |
| `POST` | `/api/v1/orders/{order_id}/returns` | Owner | Submit product return request (`201`) |
| `POST` | `/api/v1/payments/checkout` | Bearer | Initialize Stripe test or sandbox payment session (`201`) |
| `GET` | `/api/v1/payments/{payment_id}` | Owner / Staff | Retrieve payment status and transaction log (`200`) |
| `POST` | `/api/v1/payments/{payment_id}/simulate` | Owner / Staff | Complete, fail, or cancel sandbox payment session (`200`) |
| `POST` | `/api/v1/payments/webhook` | Signature | Verify signature and process idempotent webhook event (`200` / `400`) |

## 7. Files & Customer Support (`/api/v1/files`, `/support`)
| Method | Path | Auth | Description |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/files/upload` | Bearer | Multipart upload with MIME/extension/size/image validation (`201`) |
| `GET` | `/api/v1/files/{file_id}` | Public / Owner | Retrieve public image or authorized private attachment (`200` / `403`) |
| `DELETE` | `/api/v1/files/{file_id}` | Owner / Staff | Delete file (`200`) |
| `GET` | `/api/v1/support/tickets` | Bearer | List own tickets (or `all_tickets=true` for staff) (`200`) |
| `POST` | `/api/v1/support/tickets` | Bearer | Create support ticket with initial message (`201`) |
| `GET` | `/api/v1/support/tickets/{ticket_id}` | Owner / Staff | Retrieve ticket thread (`200` / `403`) |
| `POST` | `/api/v1/support/tickets/{ticket_id}/messages` | Owner / Staff | Post customer message or staff reply (`201`) |
| `PATCH` | `/api/v1/support/tickets/{ticket_id}/status` | Owner / Staff | Close, reopen, assign, or reprioritize ticket (`200`) |

## 8. Administration (`/api/v1/admin` — RBAC Protected)
- `GET /api/v1/admin/dashboard` — KPIs, 14-day sales chart, low-stock items, status distribution
- `GET /api/v1/admin/users`, `GET /api/v1/admin/users/{user_id}`, `PATCH /api/v1/admin/users/{user_id}`
- `GET /api/v1/admin/products`, `POST /api/v1/admin/products`, `PATCH /api/v1/admin/products/{product_id}`, `DELETE /api/v1/admin/products/{product_id}`
- `GET /api/v1/admin/categories`, `POST /api/v1/admin/categories`, `PATCH /api/v1/admin/categories/{category_id}`
- `GET /api/v1/admin/orders`, `PATCH /api/v1/admin/orders/{order_id}/status`
- `GET /api/v1/admin/payments`, `GET /api/v1/admin/refunds`, `POST /api/v1/admin/refunds`
- `GET /api/v1/admin/returns`, `PATCH /api/v1/admin/returns/{return_id}`
- `GET /api/v1/admin/inventory`, `PATCH /api/v1/admin/inventory/{inventory_id}`, `GET /api/v1/admin/inventory/{inventory_id}/movements`
- `GET /api/v1/admin/coupons`, `POST /api/v1/admin/coupons`, `PATCH /api/v1/admin/coupons/{coupon_id}`
- `GET /api/v1/admin/promotions`, `POST /api/v1/admin/promotions`
- `GET /api/v1/admin/reviews`, `PATCH /api/v1/admin/reviews/{review_id}/moderate`
- `POST /api/v1/admin/import/products`, `POST /api/v1/admin/import/inventory`
- `GET /api/v1/admin/export/orders`, `GET /api/v1/admin/export/products`, `GET /api/v1/admin/export/customers`, `GET /api/v1/admin/export/financial`, `GET /api/v1/admin/export/sales-json`, `GET /api/v1/admin/exports`
- `GET /api/v1/admin/reports/sales`, `GET /api/v1/admin/logs`

## 9. Super Administration (`/api/v1/superadmin` — `super_administrator` Only)
- `GET /api/v1/superadmin/dashboard`
- `GET /api/v1/superadmin/admins`, `POST /api/v1/superadmin/admins`, `PATCH /api/v1/superadmin/admins/{admin_id}`
- `GET /api/v1/superadmin/roles`, `POST /api/v1/superadmin/roles`, `PATCH /api/v1/superadmin/roles/{role_id}`
- `GET /api/v1/superadmin/permissions`
- `GET /api/v1/superadmin/settings`, `PATCH /api/v1/superadmin/settings` (secrets masked)
- `GET /api/v1/superadmin/integrations`, `PATCH /api/v1/superadmin/integrations/{integration_id}` (secrets masked)
- `GET /api/v1/superadmin/feature-flags`, `POST /api/v1/superadmin/feature-flags`, `PATCH /api/v1/superadmin/feature-flags/{flag_id}`
- `GET /api/v1/superadmin/sessions`, `DELETE /api/v1/superadmin/sessions/{session_id}`
- `GET /api/v1/superadmin/audit-logs`
- `GET /api/v1/superadmin/reports/financial`
- `POST /api/v1/superadmin/tasks/run`
