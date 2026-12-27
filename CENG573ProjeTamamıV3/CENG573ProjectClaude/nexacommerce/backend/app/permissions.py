"""The role and permission matrix (also rendered in docs/roles.md)."""
ADMIN_PERMISSIONS = {
    "dashboard:view": "View the administration dashboard",
    "products:manage": "Manage products, categories and images",
    "inventory:manage": "Manage stock",
    "users:read": "View customer accounts",
    "users:write": "Update customer accounts",
    "orders:read": "View orders",
    "orders:manage": "Update order status",
    "payments:read": "View payments and refunds",
    "refunds:manage": "Issue refunds",
    "returns:manage": "Process returns",
    "coupons:manage": "Manage coupons and promotions",
    "reviews:moderate": "Moderate reviews",
    "support:manage": "Handle support tickets",
    "reports:export": "Sales reports and data export",
    "customers:export": "Export customer data",
    "data:import": "Import CSV data",
    "logs:view": "View operational logs",
}
SUPER_PERMISSIONS = {
    "system:view": "View the super administration dashboard",
    "admins:manage": "Manage administrator accounts",
    "roles:manage": "Manage roles and permissions",
    "settings:manage": "Manage application settings, tax, shipping, flags and maintenance",
    "integrations:manage": "Manage integrations",
    "sessions:manage": "Revoke any session",
    "audit:view": "View system-wide audit logs",
    "reports:financial": "Export financial reports",
}
SUPER_ONLY = set(SUPER_PERMISSIONS)
ALL_PERMISSIONS = {**ADMIN_PERMISSIONS, **SUPER_PERMISSIONS}
ROLES = {
    "super_admin": ("Full system access", set(ALL_PERMISSIONS)),
    "admin": ("Store administration", set(ADMIN_PERMISSIONS)),
    "customer": ("Registered shopper", set()),
}
