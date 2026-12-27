from decimal import Decimal
from typing import Optional
from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import func
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.deps import get_request_meta, require_roles
from app.core.exceptions import AppError
from app.core.security import hash_password, mask_secret_value, utc_now
from app.integrations.redis_client import cache_client
from app.integrations.stripe_gateway import payment_gateway
from app.models.admin import ApplicationSetting, AuditLog, IntegrationSetting
from app.models.commerce import Order
from app.models.finance import Payment, Refund
from app.models.iam import Permission, RefreshToken, Role, User, UserSession
from app.schemas.admin import (
    ApplicationSettingOut,
    AuditLogOut,
    IntegrationSettingOut,
    IntegrationSettingUpdateRequest,
    PermissionOut,
    RoleCreateRequest,
    RoleOut,
    RoleUpdateRequest,
    SettingsBulkUpdateRequest,
    SuperAdminCreateAdminRequest,
    SuperAdminUpdateAdminRequest,
)
from app.schemas.auth import SessionOut, UserSummaryOut
from app.schemas.common import MessageResponse, PaginatedResponse, build_paginated, quantize_money
from app.services.audit_service import record_audit_event
from app.services.auth_service import ensure_default_roles_exist, serialize_user_summary
from app.tasks.maintenance_tasks import (
    cleanup_expired_carts,
    cleanup_expired_sessions,
    release_expired_order_reservations,
    retry_pending_notifications,
)

router = APIRouter(
    prefix="/superadmin",
    tags=["Super Administration"],
    dependencies=[Depends(require_roles("super_admin"))],
)


@router.get("/dashboard")
def superadmin_dashboard(db: Session = Depends(get_db)):
    total_users = db.query(func.count(User.id)).filter(User.deleted_at.is_(None)).scalar() or 0
    total_admins = (
        db.query(func.count(User.id))
        .filter(User.deleted_at.is_(None), User.roles.any(Role.name.in_(["admin", "super_admin"])))
        .scalar()
        or 0
    )
    active_sessions = (
        db.query(func.count(UserSession.id)).filter(UserSession.is_active.is_(True)).scalar() or 0
    )
    audit_count = db.query(func.count(AuditLog.id)).scalar() or 0
    gross_payments = (
        db.query(func.coalesce(func.sum(Payment.amount), 0))
        .filter(Payment.status.in_(["succeeded", "partially_refunded", "refunded"]))
        .scalar()
        or 0
    )
    total_refunds = (
        db.query(func.coalesce(func.sum(Refund.amount), 0))
        .filter(Refund.status == "succeeded")
        .scalar()
        or 0
    )
    maint_setting = db.query(ApplicationSetting).filter(ApplicationSetting.key == "maintenance_mode").first()
    maint_enabled = bool(maint_setting and maint_setting.value_json.get("enabled") is True)

    return {
        "system_metrics": {
            "total_users": int(total_users),
            "total_administrators": int(total_admins),
            "active_sessions": int(active_sessions),
            "audit_events_count": int(audit_count),
            "gross_processed_volume": str(quantize_money(gross_payments)),
            "total_refunded_volume": str(quantize_money(total_refunds)),
            "net_financial_volume": str(quantize_money(Decimal(str(gross_payments)) - Decimal(str(total_refunds)))),
            "maintenance_mode": maint_enabled,
        },
        "infrastructure_health": {
            "redis": cache_client.health_status(),
            "payment_gateway": payment_gateway.status_report(),
        },
        "recent_audit_logs": [
            AuditLogOut.model_validate(a)
            for a in db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(10).all()
        ],
    }


@router.get("/admins", response_model=list[UserSummaryOut])
def list_administrators(db: Session = Depends(get_db)):
    admins = (
        db.query(User)
        .filter(
            User.deleted_at.is_(None),
            User.roles.any(Role.name.in_(["admin", "super_admin"])),
        )
        .order_by(User.id.asc())
        .all()
    )
    return [serialize_user_summary(a) for a in admins]


@router.post("/admins", response_model=UserSummaryOut, status_code=status.HTTP_201_CREATED)
def create_administrator(
    payload: SuperAdminCreateAdminRequest,
    request: Request,
    actor: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
):
    req_id, ip, _ = get_request_meta(request)
    email_norm = payload.email.strip().lower()
    if db.query(User).filter(User.email == email_norm).first():
        raise AppError(409, "duplicate_email", "An account with this email already exists.")

    roles_map = ensure_default_roles_exist(db)
    admin_user = User(
        email=email_norm,
        password_hash=hash_password(payload.password),
        first_name=payload.first_name.strip(),
        last_name=payload.last_name.strip(),
        terms_accepted=True,
        is_active=True,
        is_verified=True,
    )
    admin_user.roles.append(roles_map[payload.role_name])
    db.add(admin_user)
    db.flush()

    record_audit_event(
        db,
        action_type="superadmin.admin_created",
        resource_type="user",
        resource_id=admin_user.id,
        actor=actor,
        request_id=req_id,
        ip_address=ip,
        metadata={"email": admin_user.email, "role": payload.role_name},
    )
    db.commit()
    db.refresh(admin_user)
    return serialize_user_summary(admin_user)


@router.patch("/admins/{admin_id}", response_model=UserSummaryOut)
def update_administrator(
    admin_id: int,
    payload: SuperAdminUpdateAdminRequest,
    request: Request,
    actor: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
):
    req_id, ip, _ = get_request_meta(request)
    target = db.query(User).filter(User.id == admin_id, User.deleted_at.is_(None)).first()
    if target is None:
        raise AppError(404, "admin_not_found", "Account not found.")

    if target.id == actor.id and payload.is_active is False:
        raise AppError(400, "cannot_deactivate_self", "Super Administrator cannot deactivate their own account.")

    if payload.first_name is not None:
        target.first_name = payload.first_name.strip()
    if payload.last_name is not None:
        target.last_name = payload.last_name.strip()
    if payload.is_active is not None:
        target.is_active = payload.is_active
    if payload.is_locked is not None:
        target.is_locked = payload.is_locked
        if not payload.is_locked:
            target.locked_until = None
            target.failed_login_count = 0

    if payload.role_names is not None:
        if target.id == actor.id and "super_admin" not in payload.role_names:
            raise AppError(400, "cannot_demote_self", "You cannot remove super_admin from your own account.")
        roles = db.query(Role).filter(Role.name.in_(payload.role_names)).all()
        if not roles:
            raise AppError(400, "invalid_roles", "No matching roles found.")
        target.roles = roles

    record_audit_event(
        db,
        action_type="superadmin.user_or_admin_updated",
        resource_type="user",
        resource_id=target.id,
        actor=actor,
        request_id=req_id,
        ip_address=ip,
        metadata={"roles": target.role_names, "is_active": target.is_active},
    )
    db.commit()
    db.refresh(target)
    return serialize_user_summary(target)


@router.get("/roles", response_model=list[RoleOut])
def list_roles(db: Session = Depends(get_db)):
    ensure_default_roles_exist(db)
    rows = db.query(Role).order_by(Role.id.asc()).all()
    return [RoleOut.model_validate(r) for r in rows]


@router.post("/roles", response_model=RoleOut, status_code=status.HTTP_201_CREATED)
def create_role(
    payload: RoleCreateRequest,
    request: Request,
    actor: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
):
    req_id, ip, _ = get_request_meta(request)
    rname = payload.name.strip().lower()
    if db.query(Role).filter(Role.name == rname).first():
        raise AppError(409, "duplicate_role", f"Role '{rname}' already exists.")

    perms = (
        db.query(Permission).filter(Permission.code.in_(payload.permission_codes)).all()
        if payload.permission_codes
        else []
    )
    role = Role(name=rname, description=payload.description.strip(), is_system=False, permissions=perms)
    db.add(role)
    db.flush()

    record_audit_event(
        db,
        action_type="superadmin.role_created",
        resource_type="role",
        resource_id=role.id,
        actor=actor,
        request_id=req_id,
        ip_address=ip,
        metadata={"name": role.name, "permissions": payload.permission_codes},
    )
    db.commit()
    db.refresh(role)
    return RoleOut.model_validate(role)


@router.patch("/roles/{role_id}", response_model=RoleOut)
def update_role(
    role_id: int,
    payload: RoleUpdateRequest,
    request: Request,
    actor: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
):
    req_id, ip, _ = get_request_meta(request)
    role = db.query(Role).filter(Role.id == role_id).first()
    if role is None:
        raise AppError(404, "role_not_found", "Role not found.")

    if payload.description is not None:
        role.description = payload.description.strip()
    if payload.permission_codes is not None:
        perms = db.query(Permission).filter(Permission.code.in_(payload.permission_codes)).all()
        role.permissions = perms

    record_audit_event(
        db,
        action_type="superadmin.role_permissions_updated",
        resource_type="role",
        resource_id=role.id,
        actor=actor,
        request_id=req_id,
        ip_address=ip,
        metadata={"role": role.name, "permission_count": len(role.permissions)},
    )
    db.commit()
    db.refresh(role)
    return RoleOut.model_validate(role)


@router.get("/permissions", response_model=list[PermissionOut])
def list_permissions(db: Session = Depends(get_db)):
    ensure_default_roles_exist(db)
    rows = db.query(Permission).order_by(Permission.module.asc(), Permission.code.asc()).all()
    return [PermissionOut.model_validate(p) for p in rows]


@router.get("/settings", response_model=list[ApplicationSettingOut])
def list_application_settings(db: Session = Depends(get_db)):
    rows = db.query(ApplicationSetting).order_by(ApplicationSetting.category.asc(), ApplicationSetting.key.asc()).all()
    out: list[ApplicationSettingOut] = []
    for s in rows:
        safe_val = dict(s.value_json)
        if s.is_secret:
            safe_val = {k: mask_secret_value(str(v)) for k, v in safe_val.items()}
        out.append(
            ApplicationSettingOut(
                id=s.id,
                key=s.key,
                category=s.category,
                value_json=safe_val,
                description=s.description,
                is_secret=s.is_secret,
                updated_at=s.updated_at,
            )
        )
    return out


@router.patch("/settings", response_model=list[ApplicationSettingOut])
def update_application_settings(
    payload: SettingsBulkUpdateRequest,
    request: Request,
    actor: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
):
    req_id, ip, _ = get_request_meta(request)
    updated_keys: list[str] = []
    for item in payload.settings:
        row = db.query(ApplicationSetting).filter(ApplicationSetting.key == item.key).first()
        if row is None:
            row = ApplicationSetting(
                key=item.key,
                category=item.category,
                value_json=item.value_json,
                description=item.description or item.key,
                updated_by_id=actor.id,
            )
            db.add(row)
        else:
            row.category = item.category or row.category
            row.value_json = item.value_json
            if item.description is not None:
                row.description = item.description
            row.updated_by_id = actor.id
        updated_keys.append(item.key)

    record_audit_event(
        db,
        action_type="superadmin.settings_updated",
        resource_type="application_settings",
        actor=actor,
        request_id=req_id,
        ip_address=ip,
        metadata={"updated_keys": updated_keys},
    )
    db.commit()
    return list_application_settings(db)


@router.get("/integrations", response_model=list[IntegrationSettingOut])
def list_integrations(db: Session = Depends(get_db)):
    rows = db.query(IntegrationSetting).order_by(IntegrationSetting.id.asc()).all()
    out: list[IntegrationSettingOut] = []
    for r in rows:
        safe_cfg = {}
        for k, v in (r.config_json or {}).items():
            if "secret" in k.lower() or "password" in k.lower() or "key" in k.lower():
                safe_cfg[k] = mask_secret_value(str(v))
            else:
                safe_cfg[k] = v
        out.append(
            IntegrationSettingOut(
                id=r.id,
                provider_key=r.provider_key,
                display_name=r.display_name,
                integration_type=r.integration_type,
                is_enabled=r.is_enabled,
                mode=r.mode,
                config_json=safe_cfg,
                secret_masked=r.secret_masked,
                status_message=r.status_message,
                updated_at=r.updated_at,
            )
        )
    return out


@router.patch("/integrations/{integration_id}", response_model=IntegrationSettingOut)
def update_integration(
    integration_id: int,
    payload: IntegrationSettingUpdateRequest,
    request: Request,
    actor: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
):
    req_id, ip, _ = get_request_meta(request)
    integ = db.query(IntegrationSetting).filter(IntegrationSetting.id == integration_id).first()
    if integ is None:
        raise AppError(404, "integration_not_found", "Integration setting not found.")

    if payload.is_enabled is not None:
        integ.is_enabled = payload.is_enabled
    if payload.mode is not None:
        integ.mode = payload.mode
    if payload.config_json is not None:
        # Ensure any secret fields inside config_json are never persisted raw without masking
        sanitized_cfg = {}
        for k, v in payload.config_json.items():
            if "secret" in k.lower() or "password" in k.lower():
                sanitized_cfg[k] = mask_secret_value(str(v))
            else:
                sanitized_cfg[k] = v
        integ.config_json = sanitized_cfg
    if payload.new_secret_value:
        integ.secret_masked = mask_secret_value(payload.new_secret_value)
    if payload.status_message is not None:
        integ.status_message = payload.status_message

    record_audit_event(
        db,
        action_type="superadmin.integration_updated",
        resource_type="integration",
        resource_id=integ.id,
        actor=actor,
        request_id=req_id,
        ip_address=ip,
        metadata={"provider_key": integ.provider_key, "mode": integ.mode, "is_enabled": integ.is_enabled},
    )
    db.commit()
    db.refresh(integ)
    return IntegrationSettingOut.model_validate(integ)


@router.get("/sessions", response_model=list[SessionOut])
def superadmin_list_active_sessions(
    request: Request,
    db: Session = Depends(get_db),
):
    curr_sid = getattr(request.state, "current_session_id", None)
    rows = (
        db.query(UserSession)
        .filter(UserSession.is_active.is_(True))
        .order_by(UserSession.last_seen_at.desc())
        .limit(100)
        .all()
    )
    return [
        SessionOut(
            id=s.id,
            ip_address=s.ip_address,
            user_agent=s.user_agent,
            is_active=s.is_active,
            is_current=(s.id == curr_sid),
            expires_at=s.expires_at,
            revoked_at=s.revoked_at,
            last_seen_at=s.last_seen_at,
            created_at=s.created_at,
        )
        for s in rows
    ]


@router.delete("/sessions/{session_id}", response_model=MessageResponse)
def superadmin_revoke_any_session(
    session_id: int,
    request: Request,
    actor: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
):
    req_id, ip, _ = get_request_meta(request)
    sess = db.query(UserSession).filter(UserSession.id == session_id).first()
    if sess is None:
        raise AppError(404, "session_not_found", "Session not found.")

    now = utc_now()
    sess.is_active = False
    sess.revoked_at = now
    db.query(RefreshToken).filter(
        RefreshToken.session_id == sess.id, RefreshToken.revoked_at.is_(None)
    ).update({"revoked_at": now}, synchronize_session=False)

    record_audit_event(
        db,
        action_type="superadmin.session_revoked",
        resource_type="session",
        resource_id=sess.id,
        actor=actor,
        request_id=req_id,
        ip_address=ip,
        metadata={"target_user_id": sess.user_id},
    )
    db.commit()
    return MessageResponse(message=f"Session #{session_id} revoked.")


@router.get("/audit-logs", response_model=PaginatedResponse[AuditLogOut])
def superadmin_audit_logs(
    action_type: Optional[str] = Query(default=None),
    actor_role: Optional[str] = Query(default=None),
    resource_type: Optional[str] = Query(default=None),
    outcome: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    db: Session = Depends(get_db),
):
    q = db.query(AuditLog)
    if action_type:
        q = q.filter(AuditLog.action_type.ilike(f"%{action_type}%"))
    if actor_role:
        q = q.filter(AuditLog.actor_role.ilike(f"%{actor_role}%"))
    if resource_type:
        q = q.filter(AuditLog.resource_type == resource_type)
    if outcome:
        q = q.filter(AuditLog.outcome == outcome)

    q = q.order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
    total = q.count()
    rows = q.offset((page - 1) * page_size).limit(page_size).all()
    return build_paginated([AuditLogOut.model_validate(a) for a in rows], total=total, page=page, page_size=page_size)


@router.get("/reports/financial")
def superadmin_financial_report(db: Session = Depends(get_db)):
    payments = db.query(Payment).all()
    refunds = db.query(Refund).filter(Refund.status == "succeeded").all()
    orders = db.query(Order).all()

    succeeded_vol = sum(
        (Decimal(str(p.amount)) for p in payments if p.status in {"succeeded", "partially_refunded", "refunded"}),
        Decimal("0.00"),
    )
    failed_count = sum(1 for p in payments if p.status == "failed")
    refunded_vol = sum((Decimal(str(r.amount)) for r in refunds), Decimal("0.00"))
    tax_vol = sum(
        (
            Decimal(str(o.tax_amount))
            for o in orders
            if o.status in {"paid", "processing", "shipped", "delivered", "partially_refunded"}
        ),
        Decimal("0.00"),
    )
    return {
        "total_payments_count": len(payments),
        "failed_payments_count": failed_count,
        "refund_transactions_count": len(refunds),
        "gross_settled_volume": str(quantize_money(succeeded_vol)),
        "total_refunded_volume": str(quantize_money(refunded_vol)),
        "net_retained_revenue": str(quantize_money(succeeded_vol - refunded_vol)),
        "tax_liability_collected": str(quantize_money(tax_vol)),
        "currency": "USD",
    }


@router.post("/maintenance/run-cleanup")
def superadmin_trigger_cleanup(
    request: Request,
    actor: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
):
    req_id, ip, _ = get_request_meta(request)
    s_cnt = cleanup_expired_sessions(db)
    c_cnt = cleanup_expired_carts(db)
    o_cnt = release_expired_order_reservations(db)
    n_cnt = retry_pending_notifications(db)
    record_audit_event(
        db,
        action_type="superadmin.maintenance_cleanup_executed",
        resource_type="system",
        actor=actor,
        request_id=req_id,
        ip_address=ip,
        metadata={
            "expired_sessions": s_cnt,
            "expired_carts": c_cnt,
            "released_orders": o_cnt,
            "retried_notifications": n_cnt,
        },
    )
    db.commit()
    return {
        "expired_sessions_cleaned": s_cnt,
        "expired_carts_cleaned": c_cnt,
        "expired_orders_released": o_cnt,
        "notifications_retried": n_cnt,
    }
