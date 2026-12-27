from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import RequestContext, get_db, get_request_context, require_roles
from app.core.exceptions import AppException, ConflictError, NotFoundError
from app.core.rbac import (
    ROLE_ADMIN,
    ROLE_SUPERADMIN,
    ensure_default_roles_and_permissions,
)
from app.core.security import hash_password, mask_secret
from app.integrations.shipping_service import shipping_integration
from app.integrations.smtp_service import smtp_integration
from app.integrations.stripe_service import payment_gateway
from app.models.admin import (
    ApplicationSetting,
    AuditLog,
    FeatureFlag,
    IntegrationSetting,
)
from app.models.customer import CustomerProfile, NotificationPreference
from app.models.iam import (
    Permission,
    Role,
    RolePermission,
    User,
    UserRole,
    UserSession,
)
from app.schemas.auth import UserSummaryResponse
from app.schemas.common import MessageResponse, PaginationMeta
from app.services import reporting_service
from app.services.audit_service import record_audit_event
from app.services.auth_service import build_user_summary
from app.tasks.maintenance_tasks import run_all_maintenance_tasks

router = APIRouter(prefix="/superadmin", tags=["Super Administration"])


class CreateAdminAccountRequest(BaseModel):
    first_name: str = Field(..., min_length=1, max_length=100)
    last_name: str = Field(..., min_length=1, max_length=100)
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=72)
    role_name: str = Field(default=ROLE_ADMIN)
    is_active: bool = True


class UpdateAdminAccountRequest(BaseModel):
    first_name: str | None = Field(default=None, min_length=1, max_length=100)
    last_name: str | None = Field(default=None, min_length=1, max_length=100)
    is_active: bool | None = None
    role_names: list[str] | None = None


class CreateRoleRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=64)
    display_name: str = Field(..., min_length=2, max_length=120)
    description: str | None = None
    permission_codes: list[str] = []


class UpdateRoleRequest(BaseModel):
    display_name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = None
    permission_codes: list[str] | None = None


class SettingItemPatch(BaseModel):
    key: str = Field(..., min_length=2, max_length=100)
    category: str = Field(default="general", max_length=40)
    value_json: Any
    description: str | None = None
    is_secret: bool = False
    is_public: bool = False


class PatchSettingsRequest(BaseModel):
    settings: list[SettingItemPatch]


class PatchIntegrationRequest(BaseModel):
    is_enabled: bool | None = None
    mode: str | None = Field(default=None, pattern="^(sandbox|mock|disabled)$")
    config_json: dict[str, Any] | None = None
    new_secret_key: str | None = None


class FeatureFlagPatchRequest(BaseModel):
    is_enabled: bool | None = None
    rollout_percentage: int | None = Field(default=None, ge=0, le=100)
    description: str | None = None


class FeatureFlagCreateRequest(BaseModel):
    key: str = Field(..., min_length=2, max_length=80)
    name: str = Field(..., min_length=2, max_length=120)
    description: str | None = None
    is_enabled: bool = True
    rollout_percentage: int = Field(default=100, ge=0, le=100)


def _sanitize_setting_value(setting: ApplicationSetting) -> Any:
    if not setting.is_secret:
        if isinstance(setting.value_json, dict):
            masked_dict = {}
            for k, v in setting.value_json.items():
                if any(s in k.lower() for s in ("secret", "password", "api_key")):
                    masked_dict[k] = mask_secret(str(v))
                else:
                    masked_dict[k] = v
            return masked_dict
        return setting.value_json
    return mask_secret(str(setting.value_json))


@router.get("/dashboard")
def get_superadmin_dashboard(
    _actor: User = Depends(require_roles(ROLE_SUPERADMIN)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """System-wide Super Administration governance overview, financial reconciliation, and integration health."""
    fin = reporting_service.generate_financial_reconciliation_report(db)
    admin_count = int(
        db.scalar(
            select(func.count(func.distinct(UserRole.user_id)))
            .join(Role, Role.id == UserRole.role_id)
            .where(Role.name.in_((ROLE_ADMIN, ROLE_SUPERADMIN)))
        )
        or 0
    )
    maint_setting = db.scalar(select(ApplicationSetting).where(ApplicationSetting.key == "maintenance_mode"))
    maint_enabled = bool(
        maint_setting
        and isinstance(maint_setting.value_json, dict)
        and maint_setting.value_json.get("enabled", False)
    )
    flags = db.scalars(select(FeatureFlag).order_by(FeatureFlag.key.asc())).all()

    return {
        "financial_summary": fin,
        "admin_account_count": admin_count,
        "maintenance_mode_enabled": maint_enabled,
        "integrations_live_status": [
            payment_gateway.get_status(),
            smtp_integration.get_status(),
            shipping_integration.get_status(),
        ],
        "feature_flags": [
            {"id": f.id, "key": f.key, "name": f.name, "is_enabled": f.is_enabled, "rollout_percentage": f.rollout_percentage}
            for f in flags
        ],
    }


@router.get("/admins", response_model=list[UserSummaryResponse])
def list_admins(
    _actor: User = Depends(require_roles(ROLE_SUPERADMIN)),
    db: Session = Depends(get_db),
) -> list[UserSummaryResponse]:
    """List all administrator and super administrator accounts."""
    stmt = (
        select(User)
        .join(UserRole, UserRole.user_id == User.id)
        .join(Role, Role.id == UserRole.role_id)
        .options(selectinload(User.user_roles).selectinload(UserRole.role))
        .where(Role.name.in_((ROLE_ADMIN, ROLE_SUPERADMIN)), User.deleted_at.is_(None))
        .distinct()
        .order_by(User.id.asc())
    )
    rows = db.scalars(stmt).all()
    return [build_user_summary(db, u) for u in rows]


@router.post("/admins", response_model=UserSummaryResponse, status_code=status.HTTP_201_CREATED)
def create_admin(
    payload: CreateAdminAccountRequest,
    actor: User = Depends(require_roles(ROLE_SUPERADMIN)),
    ctx: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
) -> UserSummaryResponse:
    """Create a new administrator account and assign a system role."""
    roles_map = ensure_default_roles_and_permissions(db)
    email_norm = payload.email.strip().lower()
    if db.scalar(select(User).where(User.email == email_norm)) is not None:
        raise ConflictError("An account with this email already exists.")

    role_obj = roles_map.get(payload.role_name) or db.scalar(select(Role).where(Role.name == payload.role_name))
    if role_obj is None:
        raise NotFoundError(f"Role '{payload.role_name}' not found.")

    user = User(
        email=email_norm,
        password_hash=hash_password(payload.password),
        first_name=payload.first_name.strip(),
        last_name=payload.last_name.strip(),
        terms_accepted=True,
        is_active=payload.is_active,
        is_verified=True,
    )
    db.add(user)
    db.flush()
    db.add(UserRole(user_id=user.id, role_id=role_obj.id, assigned_by=actor.id))
    db.add(CustomerProfile(user_id=user.id))
    db.add(NotificationPreference(user_id=user.id))
    db.flush()

    record_audit_event(
        db,
        action_type="superadmin.admin_created",
        resource_type="user",
        resource_id=user.id,
        actor=actor,
        ip_address=ctx.ip_address,
        metadata={"email": user.email, "role": role_obj.name},
    )
    db.commit()
    reloaded = db.scalar(
        select(User).options(selectinload(User.user_roles).selectinload(UserRole.role)).where(User.id == user.id)
    )
    if reloaded is None:
        raise NotFoundError("Account not found.")
    return build_user_summary(db, reloaded)


@router.patch("/admins/{admin_id}", response_model=UserSummaryResponse)
def update_admin(
    admin_id: int,
    payload: UpdateAdminAccountRequest,
    actor: User = Depends(require_roles(ROLE_SUPERADMIN)),
    ctx: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
) -> UserSummaryResponse:
    """Update an administrator's status, details, or assigned roles."""
    target = db.scalar(
        select(User)
        .options(selectinload(User.user_roles).selectinload(UserRole.role))
        .where(User.id == admin_id, User.deleted_at.is_(None))
    )
    if target is None:
        raise NotFoundError("Account not found.")
    if target.id == actor.id and payload.is_active is False:
        raise AppException("You cannot deactivate your own active super administrator account.")

    if payload.first_name is not None:
        target.first_name = payload.first_name.strip()
    if payload.last_name is not None:
        target.last_name = payload.last_name.strip()
    if payload.is_active is not None:
        target.is_active = payload.is_active
        if not payload.is_active:
            now = datetime.now(timezone.utc)
            for s in db.scalars(select(UserSession).where(UserSession.user_id == target.id, UserSession.is_active.is_(True))).all():
                s.is_active = False
                s.revoked_at = now
                s.revoked_reason = "account_deactivated"

    if payload.role_names is not None:
        ensure_default_roles_and_permissions(db)
        db.query(UserRole).where(UserRole.user_id == target.id).delete()
        for r_name in set(payload.role_names):
            r_obj = db.scalar(select(Role).where(Role.name == r_name))
            if r_obj is None:
                raise NotFoundError(f"Role '{r_name}' does not exist.")
            db.add(UserRole(user_id=target.id, role_id=r_obj.id, assigned_by=actor.id))

    record_audit_event(
        db,
        action_type="superadmin.account_updated",
        resource_type="user",
        resource_id=target.id,
        actor=actor,
        ip_address=ctx.ip_address,
        metadata={"is_active": target.is_active, "roles": payload.role_names},
    )
    db.commit()
    reloaded = db.scalar(
        select(User).options(selectinload(User.user_roles).selectinload(UserRole.role)).where(User.id == target.id)
    )
    if reloaded is None:
        raise NotFoundError("Account not found.")
    return build_user_summary(db, reloaded)


@router.get("/roles")
def list_roles(
    _actor: User = Depends(require_roles(ROLE_SUPERADMIN)),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """List all roles and their mapped permission codes."""
    ensure_default_roles_and_permissions(db)
    roles = db.scalars(
        select(Role)
        .options(selectinload(Role.role_permissions).selectinload(RolePermission.permission))
        .order_by(Role.id.asc())
    ).all()
    return [
        {
            "id": r.id,
            "name": r.name,
            "display_name": r.display_name,
            "description": r.description,
            "is_system": r.is_system,
            "permissions": sorted([rp.permission.code for rp in r.role_permissions if rp.permission]),
        }
        for r in roles
    ]


@router.post("/roles", status_code=status.HTTP_201_CREATED)
def create_role(
    payload: CreateRoleRequest,
    actor: User = Depends(require_roles(ROLE_SUPERADMIN)),
    ctx: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Create a custom RBAC role and assign permissions."""
    ensure_default_roles_and_permissions(db)
    name_norm = payload.name.strip().lower().replace(" ", "_")
    if db.scalar(select(Role).where(Role.name == name_norm)) is not None:
        raise ConflictError(f"Role '{name_norm}' already exists.")

    role = Role(
        name=name_norm,
        display_name=payload.display_name.strip(),
        description=payload.description,
        is_system=False,
    )
    db.add(role)
    db.flush()

    for code in set(payload.permission_codes):
        perm = db.scalar(select(Permission).where(Permission.code == code))
        if perm is not None:
            db.add(RolePermission(role_id=role.id, permission_id=perm.id))

    record_audit_event(
        db,
        action_type="superadmin.role_created",
        resource_type="role",
        resource_id=role.id,
        actor=actor,
        ip_address=ctx.ip_address,
        metadata={"name": role.name, "permissions": payload.permission_codes},
    )
    db.commit()
    return {
        "id": role.id,
        "name": role.name,
        "display_name": role.display_name,
        "description": role.description,
        "is_system": role.is_system,
        "permissions": sorted(set(payload.permission_codes)),
    }


@router.patch("/roles/{role_id}")
def update_role(
    role_id: int,
    payload: UpdateRoleRequest,
    actor: User = Depends(require_roles(ROLE_SUPERADMIN)),
    ctx: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Modify role metadata and permission assignments."""
    role = db.get(Role, role_id)
    if role is None:
        raise NotFoundError("Role not found.")
    if payload.display_name is not None:
        role.display_name = payload.display_name.strip()
    if payload.description is not None:
        role.description = payload.description

    if payload.permission_codes is not None:
        if role.name == ROLE_SUPERADMIN:
            raise AppException("Super Administrator permissions cannot be restricted.")
        db.query(RolePermission).where(RolePermission.role_id == role.id).delete()
        for code in set(payload.permission_codes):
            perm = db.scalar(select(Permission).where(Permission.code == code))
            if perm is not None:
                db.add(RolePermission(role_id=role.id, permission_id=perm.id))

    record_audit_event(
        db,
        action_type="superadmin.role_updated",
        resource_type="role",
        resource_id=role.id,
        actor=actor,
        ip_address=ctx.ip_address,
        metadata={"role": role.name, "permissions": payload.permission_codes},
    )
    db.commit()
    reloaded = db.scalar(
        select(Role)
        .options(selectinload(Role.role_permissions).selectinload(RolePermission.permission))
        .where(Role.id == role.id)
    )
    if reloaded is None:
        raise NotFoundError("Role not found.")
    return {
        "id": reloaded.id,
        "name": reloaded.name,
        "display_name": reloaded.display_name,
        "description": reloaded.description,
        "is_system": reloaded.is_system,
        "permissions": sorted([rp.permission.code for rp in reloaded.role_permissions if rp.permission]),
    }


@router.get("/permissions")
def list_permissions(
    _actor: User = Depends(require_roles(ROLE_SUPERADMIN)),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """List all granular permissions in the system."""
    ensure_default_roles_and_permissions(db)
    perms = db.scalars(select(Permission).order_by(Permission.module.asc(), Permission.code.asc())).all()
    return [
        {"id": p.id, "code": p.code, "module": p.module, "description": p.description}
        for p in perms
    ]


@router.get("/settings")
def get_settings(
    _actor: User = Depends(require_roles(ROLE_SUPERADMIN)),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """List application settings with secret credentials masked."""
    rows = db.scalars(select(ApplicationSetting).order_by(ApplicationSetting.category.asc(), ApplicationSetting.key.asc())).all()
    return [
        {
            "id": s.id,
            "key": s.key,
            "category": s.category,
            "value_json": _sanitize_setting_value(s),
            "description": s.description,
            "is_secret": s.is_secret,
            "is_public": s.is_public,
            "updated_at": s.updated_at.isoformat(),
        }
        for s in rows
    ]


@router.patch("/settings")
def patch_settings(
    payload: PatchSettingsRequest,
    actor: User = Depends(require_roles(ROLE_SUPERADMIN)),
    ctx: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """Upsert application settings (general, tax, shipping, email, payment, maintenance) and audit changes."""
    updated_keys: list[str] = []
    for item in payload.settings:
        setting = db.scalar(select(ApplicationSetting).where(ApplicationSetting.key == item.key))
        if setting is None:
            setting = ApplicationSetting(
                key=item.key,
                category=item.category,
                value_json=item.value_json,
                description=item.description,
                is_secret=item.is_secret,
                is_public=item.is_public,
                updated_by=actor.id,
            )
            db.add(setting)
        else:
            setting.category = item.category
            setting.value_json = item.value_json
            if item.description is not None:
                setting.description = item.description
            setting.is_secret = item.is_secret
            setting.is_public = item.is_public
            setting.updated_by = actor.id
        updated_keys.append(item.key)

    record_audit_event(
        db,
        action_type="superadmin.settings_updated",
        resource_type="application_settings",
        actor=actor,
        ip_address=ctx.ip_address,
        metadata={"updated_keys": updated_keys},
    )
    db.commit()
    return get_settings(actor, db)


@router.get("/integrations")
def list_integrations(
    _actor: User = Depends(require_roles(ROLE_SUPERADMIN)),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """List external integration configurations without exposing raw secrets."""
    rows = db.scalars(select(IntegrationSetting).order_by(IntegrationSetting.id.asc())).all()
    out = []
    for r in rows:
        safe_cfg = {}
        for k, v in (r.config_json or {}).items():
            if any(s in k.lower() for s in ("secret", "password", "token", "private")):
                safe_cfg[k] = mask_secret(str(v))
            else:
                safe_cfg[k] = v
        out.append(
            {
                "id": r.id,
                "provider_key": r.provider_key,
                "display_name": r.display_name,
                "is_enabled": r.is_enabled,
                "mode": r.mode,
                "config_json": safe_cfg,
                "secret_masked_preview": r.secret_masked_preview,
                "status": r.status,
                "last_checked_at": r.last_checked_at.isoformat() if r.last_checked_at else None,
            }
        )
    return out


@router.patch("/integrations/{integration_id}")
def patch_integration(
    integration_id: int,
    payload: PatchIntegrationRequest,
    actor: User = Depends(require_roles(ROLE_SUPERADMIN)),
    ctx: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Update external integration configuration and mask stored credentials."""
    integ = db.get(IntegrationSetting, integration_id)
    if integ is None:
        raise NotFoundError("Integration configuration not found.")

    if payload.is_enabled is not None:
        integ.is_enabled = payload.is_enabled
    if payload.mode is not None:
        integ.mode = payload.mode
    if payload.config_json is not None:
        merged = dict(integ.config_json or {})
        merged.update(payload.config_json)
        integ.config_json = merged
    if payload.new_secret_key:
        integ.secret_masked_preview = mask_secret(payload.new_secret_key)

    integ.last_checked_at = datetime.now(timezone.utc)
    integ.updated_by = actor.id

    record_audit_event(
        db,
        action_type="superadmin.integration_updated",
        resource_type="integration_setting",
        resource_id=integ.id,
        actor=actor,
        ip_address=ctx.ip_address,
        metadata={"provider_key": integ.provider_key, "mode": integ.mode, "is_enabled": integ.is_enabled},
    )
    db.commit()
    all_items = list_integrations(actor, db)
    return next(item for item in all_items if item["id"] == integ.id)


@router.get("/feature-flags")
def list_feature_flags(
    _actor: User = Depends(require_roles(ROLE_SUPERADMIN)),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """List application feature flags."""
    rows = db.scalars(select(FeatureFlag).order_by(FeatureFlag.key.asc())).all()
    return [
        {
            "id": f.id,
            "key": f.key,
            "name": f.name,
            "description": f.description,
            "is_enabled": f.is_enabled,
            "rollout_percentage": f.rollout_percentage,
            "updated_at": f.updated_at.isoformat(),
        }
        for f in rows
    ]


@router.post("/feature-flags", status_code=status.HTTP_201_CREATED)
def create_feature_flag(
    payload: FeatureFlagCreateRequest,
    actor: User = Depends(require_roles(ROLE_SUPERADMIN)),
    ctx: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Create a new feature flag."""
    key_norm = payload.key.strip().lower()
    if db.scalar(select(FeatureFlag).where(FeatureFlag.key == key_norm)) is not None:
        raise ConflictError("Feature flag key already exists.")
    flag = FeatureFlag(
        key=key_norm,
        name=payload.name.strip(),
        description=payload.description,
        is_enabled=payload.is_enabled,
        rollout_percentage=payload.rollout_percentage,
        updated_by=actor.id,
    )
    db.add(flag)
    record_audit_event(
        db,
        action_type="superadmin.feature_flag_created",
        resource_type="feature_flag",
        actor=actor,
        ip_address=ctx.ip_address,
        metadata={"key": key_norm, "is_enabled": flag.is_enabled},
    )
    db.commit()
    db.refresh(flag)
    return {
        "id": flag.id,
        "key": flag.key,
        "name": flag.name,
        "description": flag.description,
        "is_enabled": flag.is_enabled,
        "rollout_percentage": flag.rollout_percentage,
        "updated_at": flag.updated_at.isoformat(),
    }


@router.patch("/feature-flags/{flag_id}")
def update_feature_flag(
    flag_id: int,
    payload: FeatureFlagPatchRequest,
    actor: User = Depends(require_roles(ROLE_SUPERADMIN)),
    ctx: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Toggle or update rollout percentage on a feature flag."""
    flag = db.get(FeatureFlag, flag_id)
    if flag is None:
        raise NotFoundError("Feature flag not found.")
    if payload.is_enabled is not None:
        flag.is_enabled = payload.is_enabled
    if payload.rollout_percentage is not None:
        flag.rollout_percentage = payload.rollout_percentage
    if payload.description is not None:
        flag.description = payload.description
    flag.updated_by = actor.id

    record_audit_event(
        db,
        action_type="superadmin.feature_flag_updated",
        resource_type="feature_flag",
        resource_id=flag.id,
        actor=actor,
        ip_address=ctx.ip_address,
        metadata={"key": flag.key, "is_enabled": flag.is_enabled},
    )
    db.commit()
    db.refresh(flag)
    return {
        "id": flag.id,
        "key": flag.key,
        "name": flag.name,
        "description": flag.description,
        "is_enabled": flag.is_enabled,
        "rollout_percentage": flag.rollout_percentage,
        "updated_at": flag.updated_at.isoformat(),
    }


@router.get("/sessions")
def list_active_sessions(
    _actor: User = Depends(require_roles(ROLE_SUPERADMIN)),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """List active user sessions across the entire platform."""
    rows = db.scalars(
        select(UserSession)
        .options(selectinload(UserSession.user))
        .where(UserSession.is_active.is_(True))
        .order_by(UserSession.last_seen_at.desc())
        .limit(100)
    ).all()
    return [
        {
            "id": s.id,
            "user_id": s.user_id,
            "user_email": s.user.email if s.user else "",
            "ip_address": s.ip_address,
            "user_agent": s.user_agent,
            "last_seen_at": s.last_seen_at.isoformat(),
            "expires_at": s.expires_at.isoformat(),
            "created_at": s.created_at.isoformat(),
        }
        for s in rows
    ]


@router.delete("/sessions/{session_id}", response_model=MessageResponse)
def revoke_any_session(
    session_id: str,
    actor: User = Depends(require_roles(ROLE_SUPERADMIN)),
    ctx: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
) -> MessageResponse:
    """Force-revoke an active user session across the platform."""
    sess = db.get(UserSession, session_id)
    if sess is None:
        raise NotFoundError("Session not found.")
    now = datetime.now(timezone.utc)
    sess.is_active = False
    sess.revoked_at = now
    sess.revoked_reason = f"revoked_by_superadmin:{actor.id}"
    for rt in sess.refresh_tokens:
        rt.is_revoked = True
        rt.revoked_at = now

    record_audit_event(
        db,
        action_type="superadmin.session_revoked",
        resource_type="session",
        resource_id=session_id,
        actor=actor,
        ip_address=ctx.ip_address,
    )
    db.commit()
    return MessageResponse(message="Session revoked.")


@router.get("/audit-logs")
def get_system_audit_logs(
    q: str | None = Query(default=None),
    action_type: str | None = Query(default=None),
    resource_type: str | None = Query(default=None),
    outcome: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=30, ge=1, le=100),
    _actor: User = Depends(require_roles(ROLE_SUPERADMIN)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Query system-wide security, financial, and administrative audit logs."""
    stmt = select(AuditLog)
    if q and q.strip():
        pat = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                AuditLog.actor_email.ilike(pat),
                AuditLog.action_type.ilike(pat),
                AuditLog.resource_type.ilike(pat),
                AuditLog.resource_id.ilike(pat),
            )
        )
    if action_type:
        stmt = stmt.where(AuditLog.action_type.ilike(f"%{action_type}%"))
    if resource_type:
        stmt = stmt.where(AuditLog.resource_type == resource_type)
    if outcome:
        stmt = stmt.where(AuditLog.outcome == outcome)

    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    rows = db.scalars(
        stmt.order_by(AuditLog.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return {
        "items": [
            {
                "id": r.id,
                "event_uuid": r.event_uuid,
                "actor_id": r.actor_id,
                "actor_email": r.actor_email,
                "actor_role": r.actor_role,
                "action_type": r.action_type,
                "resource_type": r.resource_type,
                "resource_id": r.resource_id,
                "request_id": r.request_id,
                "ip_address": r.ip_address,
                "outcome": r.outcome,
                "metadata": r.metadata_json,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ],
        "meta": PaginationMeta.create(page=page, page_size=page_size, total_items=total).model_dump(),
    }


@router.get("/reports/financial")
def get_financial_report(
    _actor: User = Depends(require_roles(ROLE_SUPERADMIN)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Retrieve system-wide financial volume and refund reconciliation report."""
    return reporting_service.generate_financial_reconciliation_report(db)


@router.post("/tasks/run")
def trigger_maintenance_tasks(
    actor: User = Depends(require_roles(ROLE_SUPERADMIN)),
    ctx: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Execute background maintenance cleanup and notification retry tasks."""
    summary = run_all_maintenance_tasks(db)
    record_audit_event(
        db,
        action_type="superadmin.maintenance_tasks_executed",
        resource_type="system",
        actor=actor,
        ip_address=ctx.ip_address,
        metadata=summary,
    )
    db.commit()
    return summary
