# Roles and permission matrix

Generated from `app/permissions.py`. Guests have no role: they browse, search, use a cart and register.

| Permission | Description | super_admin | admin | customer |
|---|---|---|---|---|
| `dashboard:view` | View the administration dashboard | ✔ | ✔ |  |
| `products:manage` | Manage products, categories and images | ✔ | ✔ |  |
| `inventory:manage` | Manage stock | ✔ | ✔ |  |
| `users:read` | View customer accounts | ✔ | ✔ |  |
| `users:write` | Update customer accounts | ✔ | ✔ |  |
| `orders:read` | View orders | ✔ | ✔ |  |
| `orders:manage` | Update order status | ✔ | ✔ |  |
| `payments:read` | View payments and refunds | ✔ | ✔ |  |
| `refunds:manage` | Issue refunds | ✔ | ✔ |  |
| `returns:manage` | Process returns | ✔ | ✔ |  |
| `coupons:manage` | Manage coupons and promotions | ✔ | ✔ |  |
| `reviews:moderate` | Moderate reviews | ✔ | ✔ |  |
| `support:manage` | Handle support tickets | ✔ | ✔ |  |
| `reports:export` | Sales reports and data export | ✔ | ✔ |  |
| `customers:export` | Export customer data | ✔ | ✔ |  |
| `data:import` | Import CSV data | ✔ | ✔ |  |
| `logs:view` | View operational logs | ✔ | ✔ |  |
| `system:view` | View the super administration dashboard | ✔ |  |  |
| `admins:manage` | Manage administrator accounts | ✔ |  |  |
| `roles:manage` | Manage roles and permissions | ✔ |  |  |
| `settings:manage` | Manage application settings, tax, shipping, flags and maintenance | ✔ |  |  |
| `integrations:manage` | Manage integrations | ✔ |  |  |
| `sessions:manage` | Revoke any session | ✔ |  |  |
| `audit:view` | View system-wide audit logs | ✔ |  |  |
| `reports:financial` | Export financial reports | ✔ |  |  |

Super-admin-only permissions (8) cannot be granted to custom roles, and those endpoints also require the `super_admin` role.

Customers need no permission codes: their endpoints are limited to records they own, and other customers' records are reported as 404.
