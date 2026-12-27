from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.iam import Permission, Role, RolePermission

ROLE_GUEST = "guest"
ROLE_CUSTOMER = "customer"
ROLE_ADMIN = "administrator"
ROLE_SUPERADMIN = "super_administrator"

PERMISSIONS_CATALOG: list[tuple[str, str, str]] = [
    ("catalog:read", "catalog", "Browse public catalog and categories"),
    ("catalog:sku_search", "catalog", "Search catalog by internal SKU"),
    ("products:write", "catalog", "Create, update, and deactivate products and images"),
    ("categories:write", "catalog", "Create, update, and manage categories"),
    ("inventory:read", "inventory", "View warehouse inventory and stock movements"),
    ("inventory:write", "inventory", "Adjust stock levels and import inventory"),
    ("cart:manage", "shopping", "Manage personal shopping cart and apply coupons"),
    ("orders:create", "orders", "Place customer orders and complete checkout"),
    ("orders:read_own", "orders", "View personal order history and download own invoices"),
    ("orders:read_all", "orders", "View all customer orders across the store"),
    ("orders:manage", "orders", "Update order statuses and shipments"),
    ("returns:request", "returns", "Request returns and refunds on own orders"),
    ("returns:manage", "returns", "Approve, reject, and inspect product return requests"),
    ("refunds:process", "finance", "Initiate and process authorized payment refunds"),
    ("payments:read_all", "finance", "View payment records and transaction logs"),
    ("coupons:manage", "marketing", "Create and manage discount coupons and promotions"),
    ("reviews:write", "reviews", "Create and edit personal product reviews"),
    ("reviews:moderate", "reviews", "Moderate, approve, and reject customer reviews"),
    ("support:create", "support", "Submit and reply to own customer support tickets"),
    ("support:respond", "support", "Manage, assign, and respond to all customer tickets"),
    ("customers:read", "customers", "View customer accounts and profiles"),
    ("customers:manage", "customers", "Update permitted customer account properties"),
    ("reports:sales", "reports", "Generate sales reports and operational exports"),
    ("reports:financial", "reports", "View system-wide financial and reconciliation reports"),
    ("logs:operational", "audit", "View operational activity logs"),
    ("audit:view_all", "audit", "View system-wide security and administrative audit logs"),
    ("admins:manage", "superadmin", "Create, update, and deactivate administrator accounts"),
    ("roles:manage", "superadmin", "Create and modify user roles and permission assignments"),
    ("settings:manage", "superadmin", "Manage global application, tax, shipping, email, and maintenance settings"),
    ("integrations:manage", "superadmin", "Configure external payment, SMTP, and shipping integrations"),
    ("sessions:revoke_any", "superadmin", "Inspect and revoke active sessions across all users"),
    ("feature_flags:manage", "superadmin", "Toggle and configure application feature flags"),
]

ROLE_DEFINITIONS: dict[str, dict[str, object]] = {
    ROLE_GUEST: {
        "display_name": "Guest Visitor",
        "description": "Unauthenticated storefront visitor with temporary shopping cart access.",
        "is_system": True,
        "permissions": ["catalog:read"],
    },
    ROLE_CUSTOMER: {
        "display_name": "Customer",
        "description": "Registered customer account able to shop, review products, manage orders, and open tickets.",
        "is_system": True,
        "permissions": [
            "catalog:read",
            "cart:manage",
            "orders:create",
            "orders:read_own",
            "returns:request",
            "reviews:write",
            "support:create",
        ],
    },
    ROLE_ADMIN: {
        "display_name": "Administrator",
        "description": "Store operations administrator managing catalog, inventory, orders, returns, coupons, and support.",
        "is_system": True,
        "permissions": [
            "catalog:read",
            "catalog:sku_search",
            "products:write",
            "categories:write",
            "inventory:read",
            "inventory:write",
            "orders:read_all",
            "orders:manage",
            "returns:manage",
            "refunds:process",
            "payments:read_all",
            "coupons:manage",
            "reviews:moderate",
            "support:respond",
            "customers:read",
            "customers:manage",
            "reports:sales",
            "logs:operational",
        ],
    },
    ROLE_SUPERADMIN: {
        "display_name": "Super Administrator",
        "description": "Platform super administrator with full governance over admins, RBAC, integrations, settings, and audits.",
        "is_system": True,
        "permissions": [code for code, _, _ in PERMISSIONS_CATALOG],
    },
}


def ensure_default_roles_and_permissions(db: Session) -> dict[str, Role]:
    existing_perms = {p.code: p for p in db.scalars(select(Permission)).all()}
    for code, module, desc in PERMISSIONS_CATALOG:
        if code not in existing_perms:
            perm = Permission(code=code, module=module, description=desc)
            db.add(perm)
            existing_perms[code] = perm
    db.flush()

    existing_roles = {r.name: r for r in db.scalars(select(Role)).all()}
    for role_name, meta in ROLE_DEFINITIONS.items():
        role = existing_roles.get(role_name)
        if role is None:
            role = Role(
                name=role_name,
                display_name=str(meta["display_name"]),
                description=str(meta["description"]),
                is_system=bool(meta["is_system"]),
            )
            db.add(role)
            db.flush()
            existing_roles[role_name] = role

        current_perm_ids = {
            rp.permission_id
            for rp in db.scalars(select(RolePermission).where(RolePermission.role_id == role.id)).all()
        }
        for perm_code in meta["permissions"]:  # type: ignore[union-attr]
            perm_obj = existing_perms[str(perm_code)]
            if perm_obj.id not in current_perm_ids:
                db.add(RolePermission(role_id=role.id, permission_id=perm_obj.id))

    db.flush()
    return existing_roles
