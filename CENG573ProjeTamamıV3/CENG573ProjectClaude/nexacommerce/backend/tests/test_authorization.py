from sqlalchemy import select

from app.models import AuditLog, Role
from tests.conftest import Actor, make_product


def test_anonymous_and_customer_are_blocked_from_staff_routes(client, customer):
    for path in ("/admin/dashboard", "/admin/orders", "/admin/users", "/superadmin/settings"):
        assert client.get(f"/api/v1{path}").status_code == 401
        customer.get(path, 403)
    customer.post("/admin/products", {"sku": "X", "name": "Xx", "price": "1.00"}, 403)


def test_admin_cannot_use_superadmin_functions(admin):
    admin.get("/admin/dashboard")
    for path in ("/superadmin/dashboard", "/superadmin/admins", "/superadmin/roles", "/superadmin/audit-logs"):
        admin.get(path, 403)
    admin.get("/admin/export/financial", 403)


def test_superadmin_access_and_secret_masking(root):
    for path in ("/superadmin/dashboard", "/superadmin/admins", "/superadmin/roles", "/superadmin/settings",
                 "/superadmin/permissions", "/superadmin/audit-logs"):
        root.get(path)
    integrations = root.get("/superadmin/integrations")
    smtp = next(i for i in integrations if i["name"] == "smtp")
    root.patch(f"/superadmin/integrations/{smtp['id']}", {"config": {"password": "secret"}}, 422)


def test_admin_cannot_see_or_edit_staff_accounts(admin, root):
    admin.get(f"/admin/users/{root.id}", 404)
    admin.patch(f"/admin/users/{root.id}", {"is_active": False}, 404)


def test_permission_changes_take_effect_and_are_audited(root, db):
    staff = Actor("staff@test.example", "admin")
    role_id = db.scalar(select(Role.id).where(Role.name == "admin"))
    staff.get("/admin/orders")
    root.patch(f"/superadmin/roles/{role_id}", {"permissions": ["dashboard:view"]})
    staff.get("/admin/orders", 403)
    root.patch(f"/superadmin/roles/{role_id}", {"permissions": ["roles:manage"]}, 403)
    assert db.scalar(select(AuditLog).where(AuditLog.action == "role.permissions"))


def test_last_super_admin_is_protected(root):
    root.patch(f"/superadmin/admins/{root.id}", {"is_active": False}, 403)


def test_resource_ownership(customer):
    product = make_product()
    order = customer.order(product)
    address = customer.addresses()[0]
    intruder = Actor("intruder@test.example")
    intruder.get(f"/orders/{order['id']}", 404)
    intruder.call("GET", f"/orders/{order['id']}/invoice", 404)
    intruder.post(f"/orders/{order['id']}/cancel", {}, 404)
    intruder.post("/payments/checkout", {"order_id": order["id"]}, 404)
    intruder.call("DELETE", f"/users/me/addresses/{address}", 404)
    ticket = customer.post("/support/tickets", {"subject": "Help me", "category": "general", "message": "Hello"}, 201)
    intruder.get(f"/support/tickets/{ticket['id']}", 404)


def test_maintenance_mode(root, customer, client):
    root.patch("/superadmin/settings", {"settings": {"maintenance": {"enabled": True}}})
    assert client.get("/api/v1/products").status_code == 503
    customer.get("/users/me", 503)
    root.get("/admin/dashboard")
    assert client.get("/api/v1/health").status_code == 200
    root.patch("/superadmin/settings", {"settings": {"maintenance": {"enabled": False}}})
    assert client.get("/api/v1/products").status_code == 200


def test_invalid_settings_are_rejected(root):
    for value in ({"tax": {"default_rate": "2"}}, {"tax": {"default_rate": "NaN"}},
                  {"shipping": {"methods": {}}}, {"unknown": {"a": 1}}):
        root.patch("/superadmin/settings", {"settings": value}, 422)


def test_super_admin_can_rename_self_but_not_change_own_roles(root, db):
    ids = {r.name: r.id for r in db.scalars(select(Role))}
    assert root.patch(f"/superadmin/admins/{root.id}", {"first_name": "Renamed", "role_ids": [ids["super_admin"]]})["first_name"] == "Renamed"
    root.patch(f"/superadmin/admins/{root.id}", {"role_ids": [ids["admin"]]}, 403)
