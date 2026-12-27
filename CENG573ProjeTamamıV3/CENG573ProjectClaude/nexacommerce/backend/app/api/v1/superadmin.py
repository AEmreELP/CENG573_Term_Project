"""Super administration: staff, roles, settings, integrations, sessions, audit."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import Page, paging, superadmin
from app.api.v1.admin import audit_out
from app.core import redis
from app.core.config import settings
from app.core.db import get_db
from app.core.errors import Conflict, Forbidden, Invalid, NotFound
from app.core.security import hash_password, now
from app.integrations import smtp
from app.models import AuditLog, IntegrationSetting, Permission, Role, User, UserSession
from app.permissions import SUPER_ONLY
from app.repositories.common import get_or_404, like, paginate
from app.schemas import common as s
from app.services import app_settings, audit, auth, notifications, reports

router = APIRouter(prefix="/superadmin", tags=["Super administration"])


def mask(secret: str) -> str | None:
    """Never returns more than the last four characters."""
    return f"••••{secret[-4:]}" if len(secret) >= 12 else ("••••" if secret else None)


@router.get("/dashboard")
def dashboard(actor: User = Depends(superadmin("system:view")), db: Session = Depends(get_db)):
    count = lambda stmt: db.scalar(select(func.count()).select_from(stmt.subquery()))  # noqa: E731
    return {"staff": count(select(User.id).where(User.roles.any(Role.name != "customer"))),
            "users": count(select(User.id)),
            "active_sessions": count(select(UserSession.id).where(UserSession.revoked_at.is_(None),
                                                                  UserSession.expires_at > now())),
            "failed_logins_24h": count(select(AuditLog.id).where(
                AuditLog.action == "auth.login", AuditLog.outcome == "failure",
                AuditLog.created_at > func.now() - func.make_interval(0, 0, 0, 1))),
            "maintenance": app_settings.get(db, "maintenance")["enabled"], "redis": redis.available(),
            "finance": {k: v for k, v in reports.sales(db).items() if k != "rows"},
            "recent_admin_activity": [audit_out(a) for a in db.scalars(
                select(AuditLog).where(AuditLog.actor_role.in_(["admin", "super_admin"]))
                .order_by(AuditLog.id.desc()).limit(10))]}


def admin_out(u: User) -> dict:
    return {"id": u.id, "email": u.email, "first_name": u.first_name, "last_name": u.last_name,
            "is_active": u.is_active, "roles": sorted(u.role_names), "role_ids": [r.id for r in u.roles],
            "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None}


@router.get("/admins")
def admins(page: Page = Depends(paging), actor: User = Depends(superadmin("admins:manage")),
           db: Session = Depends(get_db)):
    stmt = select(User).where(User.roles.any(Role.name != "customer")).order_by(User.id)
    return paginate(db, stmt, page.page, page.size, admin_out)


def load_roles(db: Session, ids: list[int]) -> list[Role]:
    roles = db.scalars(select(Role).where(Role.id.in_(ids))).all()
    if len(roles) != len(set(ids)):
        raise Invalid("Unknown role.")
    return list(roles)


@router.post("/admins", status_code=201)
def create_admin(body: s.AdminCreate, actor: User = Depends(superadmin("admins:manage")),
                 db: Session = Depends(get_db)):
    if auth.find_user(db, body.email):
        raise Conflict("An account with this email already exists.", code="email_taken")
    roles = load_roles(db, body.role_ids)
    if all(r.name == "customer" for r in roles):
        raise Invalid("An administrator needs a staff role.")
    user = User(email=body.email.lower(), password_hash=hash_password(body.password), first_name=body.first_name,
                last_name=body.last_name, email_verified_at=now(), terms_accepted_at=now(), roles=roles)
    db.add(user)
    db.flush()
    audit.record(db, actor, "admin.create", "user", user.id, roles=[r.name for r in roles])
    db.commit()
    return admin_out(user)


def other_super_admins(db: Session, user_id: int) -> int:
    # Lock the role row so two concurrent demotions cannot remove the last super administrator.
    db.execute(select(Role.id).where(Role.name == "super_admin").with_for_update())
    return db.scalar(select(func.count()).select_from(User).where(
        User.id != user_id, User.is_active, User.roles.any(Role.name == "super_admin")))


def guard_account(db: Session, actor: User, target: User, deactivate: bool, roles: list[Role] | None) -> None:
    demote = roles is not None and "super_admin" not in {r.name for r in roles}
    if target.id == actor.id and (deactivate or roles is not None):
        raise Forbidden("You cannot change your own roles or status.")
    if "super_admin" in target.role_names and (deactivate or demote) and not other_super_admins(db, target.id):
        raise Conflict("At least one active super administrator is required.")


@router.patch("/admins/{admin_id}")
def edit_admin(admin_id: int, body: s.AdminPatch, actor: User = Depends(superadmin("admins:manage")),
               db: Session = Depends(get_db)):
    target = get_or_404(db, User, admin_id)
    data = body.model_dump(exclude_unset=True, exclude_none=True)
    roles = load_roles(db, data.pop("role_ids")) if "role_ids" in data else None
    if roles is not None and {r.id for r in roles} == {r.id for r in target.roles}:
        roles = None  # unchanged roles are not a role change
    guard_account(db, actor, target, data.get("is_active") is False, roles)
    for key, value in data.items():
        setattr(target, key, value)
    if roles is not None:
        audit.record(db, actor, "user.roles", "user", target.id, before=sorted(target.role_names),
                     after=sorted(r.name for r in roles))
        target.roles = roles
    if data.get("is_active") is False or roles is not None:
        auth.revoke_sessions(db, target.id)
    audit.record(db, actor, "admin.update", "user", target.id, **data)
    notifications.queue(db, target, "account_changed", change="access or profile")
    db.commit()
    return admin_out(target)


@router.get("/users")
def all_users(q: str | None = Query(None, max_length=100), page: Page = Depends(paging),
              actor: User = Depends(superadmin("admins:manage")), db: Session = Depends(get_db)):
    stmt = select(User).order_by(User.id)
    if q:
        stmt = stmt.where(User.email.ilike(like(q)))
    return paginate(db, stmt, page.page, page.size, admin_out)


def role_out(r: Role) -> dict:
    return {"id": r.id, "name": r.name, "description": r.description, "is_system": r.is_system,
            "permissions": sorted(p.code for p in r.permissions)}


def load_permissions(db: Session, codes: list[str]) -> list[Permission]:
    found = db.scalars(select(Permission).where(Permission.code.in_(codes))).all()
    if len(found) != len(set(codes)):
        raise Invalid("Unknown permission.")
    if set(codes) & SUPER_ONLY:
        raise Forbidden("Super administrator permissions cannot be granted to other roles.")
    return list(found)


@router.get("/roles")
def roles(actor: User = Depends(superadmin("roles:manage")), db: Session = Depends(get_db)):
    return [role_out(r) for r in db.scalars(select(Role).order_by(Role.id))]


@router.post("/roles", status_code=201)
def create_role(body: s.RoleIn, actor: User = Depends(superadmin("roles:manage")), db: Session = Depends(get_db)):
    if db.scalar(select(Role.id).where(Role.name == body.name)):
        raise Conflict("A role with this name already exists.")
    row = Role(name=body.name, description=body.description, permissions=load_permissions(db, body.permissions))
    db.add(row)
    db.flush()
    audit.record(db, actor, "role.create", "role", row.id, permissions=body.permissions)
    db.commit()
    return role_out(row)


@router.patch("/roles/{role_id}")
def edit_role(role_id: int, body: s.RolePatch, actor: User = Depends(superadmin("roles:manage")),
              db: Session = Depends(get_db)):
    row = get_or_404(db, Role, role_id)
    if body.permissions is not None:
        if row.name in ("super_admin", "customer"):
            raise Forbidden("The permissions of this system role are fixed.")
        before = sorted(p.code for p in row.permissions)
        row.permissions = load_permissions(db, body.permissions)
        audit.record(db, actor, "role.permissions", "role", row.id, before=before, after=body.permissions)
    if body.description is not None:
        row.description = body.description
    db.commit()
    return role_out(row)


@router.get("/permissions")
def permissions(actor: User = Depends(superadmin("roles:manage")), db: Session = Depends(get_db)):
    return [{"id": p.id, "code": p.code, "description": p.description, "super_only": p.code in SUPER_ONLY}
            for p in db.scalars(select(Permission).order_by(Permission.code))]


@router.get("/settings")
def get_settings(actor: User = Depends(superadmin("settings:manage")), db: Session = Depends(get_db)):
    return app_settings.all_settings(db)


@router.patch("/settings")
def patch_settings(body: s.SettingsPatch, actor: User = Depends(superadmin("settings:manage")),
                   db: Session = Depends(get_db)):
    for key, value in body.settings.items():
        before = app_settings.get(db, key)
        after = app_settings.put(db, key, value)
        audit.record(db, actor, "settings.update", "setting", key, before=before, after=after)
    db.commit()
    redis.invalidate_catalog()
    return app_settings.all_settings(db)


INTEGRATION_FIELDS = {"payments": set(), "smtp": {"host", "port", "email_from"}, "shipping": set()}


def integration_out(row: IntegrationSetting) -> dict:
    secrets = {
        "payments": {"STRIPE_SECRET_KEY": mask(settings.STRIPE_SECRET_KEY),
                     "STRIPE_WEBHOOK_SECRET": mask(settings.STRIPE_WEBHOOK_SECRET),
                     "STRIPE_PUBLISHABLE_KEY": mask(settings.STRIPE_PUBLISHABLE_KEY)},
        "smtp": {"SMTP_PASSWORD": mask(settings.SMTP_PASSWORD)}, "shipping": {}}[row.name]
    mode = {"payments": "stripe-test" if settings.stripe_enabled else "mock", "smtp": "smtp", "shipping": "mock"}
    return {"id": row.id, "name": row.name, "enabled": row.enabled, "config": row.config, "mode": mode[row.name],
            "environment_secrets": secrets, "last_status": row.last_status,
            "last_checked_at": row.last_checked_at.isoformat() if row.last_checked_at else None}


@router.get("/integrations")
def integrations(actor: User = Depends(superadmin("integrations:manage")), db: Session = Depends(get_db)):
    return [integration_out(r) for r in db.scalars(select(IntegrationSetting).order_by(IntegrationSetting.id))]


@router.patch("/integrations/{integration_id}")
def patch_integration(integration_id: int, body: s.IntegrationPatch,
                      actor: User = Depends(superadmin("integrations:manage")), db: Session = Depends(get_db)):
    row = get_or_404(db, IntegrationSetting, integration_id)
    if body.config is not None:
        unknown = set(body.config) - INTEGRATION_FIELDS[row.name]
        if unknown:
            raise Invalid("Only non-secret fields can be configured here; credentials belong in the environment.")
        port = body.config.get("port")
        if port and not (port.isdigit() and 0 < int(port) < 65536):
            raise Invalid("Invalid port.")
        row.config = body.config
    if body.enabled is not None:
        row.enabled = body.enabled
    audit.record(db, actor, "integration.update", "integration", row.id, enabled=row.enabled, config=row.config)
    db.commit()
    return integration_out(row)


@router.post("/integrations/{integration_id}/check")
def check_integration(integration_id: int, actor: User = Depends(superadmin("integrations:manage")),
                      db: Session = Depends(get_db)):
    row = get_or_404(db, IntegrationSetting, integration_id)
    if row.name == "smtp":
        status = smtp.check(db)
    elif row.name == "payments":
        status = "configured" if settings.stripe_enabled else "mock"
    else:
        status = "ok"
    row.last_status, row.last_checked_at = status, now()
    db.commit()
    return integration_out(row)


@router.get("/sessions")
def sessions(page: Page = Depends(paging), actor: User = Depends(superadmin("sessions:manage")),
             db: Session = Depends(get_db)):
    stmt = select(UserSession).where(UserSession.revoked_at.is_(None), UserSession.expires_at > now()).order_by(
        UserSession.last_seen_at.desc())
    return paginate(db, stmt, page.page, page.size, lambda x: {
        "id": x.id, "user_id": x.user_id, "email": db.get(User, x.user_id).email, "ip_address": x.ip_address,
        "user_agent": x.user_agent, "last_seen_at": x.last_seen_at.isoformat()})


@router.delete("/sessions/{session_id}", status_code=204)
def revoke(session_id: int, actor: User = Depends(superadmin("sessions:manage")), db: Session = Depends(get_db)):
    row = get_or_404(db, UserSession, session_id)
    if not row:
        raise NotFound("Session was not found.")
    row.revoked_at = row.revoked_at or now()
    audit.record(db, actor, "auth.session_revoked", "session", row.id, user_id=row.user_id)
    db.commit()


@router.get("/audit-logs")
def audit_logs(action: str | None = Query(None, max_length=64), resource_type: str | None = None,
               actor_id: int | None = None, outcome: str | None = None, page: Page = Depends(paging),
               actor: User = Depends(superadmin("audit:view")), db: Session = Depends(get_db)):
    """Audit records are append-only: there is deliberately no update or delete endpoint."""
    stmt = select(AuditLog).order_by(AuditLog.id.desc())
    if action:
        stmt = stmt.where(AuditLog.action.ilike(like(action)))
    if resource_type:
        stmt = stmt.where(AuditLog.resource_type == resource_type)
    if actor_id:
        stmt = stmt.where(AuditLog.actor_id == actor_id)
    if outcome:
        stmt = stmt.where(AuditLog.outcome == outcome)
    return paginate(db, stmt, page.page, page.size, audit_out)
