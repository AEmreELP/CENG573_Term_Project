from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.core.logging import get_logger, request_id_ctx
from app.models.admin import AuditLog
from app.models.iam import User

logger = get_logger("nexacommerce.audit")

SENSITIVE_KEYS = {
    "password",
    "new_password",
    "current_password",
    "password_confirmation",
    "password_hash",
    "access_token",
    "refresh_token",
    "token",
    "secret",
    "stripe_secret_key",
    "stripe_webhook_secret",
    "smtp_password",
    "totp_secret",
    "card_number",
    "cvv",
    "cvc",
}


def sanitize_metadata(data: dict[str, Any] | None) -> dict[str, Any]:
    if not data:
        return {}
    cleaned: dict[str, Any] = {}
    for k, v in data.items():
        if k.lower() in SENSITIVE_KEYS or any(s in k.lower() for s in ("password", "secret", "token", "cvv")):
            cleaned[k] = "[REDACTED]"
        elif isinstance(v, dict):
            cleaned[k] = sanitize_metadata(v)
        else:
            cleaned[k] = v
    return cleaned


def record_audit_event(
    db: Session,
    *,
    action_type: str,
    resource_type: str,
    resource_id: str | int | None = None,
    actor: User | None = None,
    actor_email: str | None = None,
    actor_role: str | None = None,
    ip_address: str | None = None,
    outcome: str = "success",
    metadata: dict[str, Any] | None = None,
) -> AuditLog:
    resolved_role = actor_role
    if resolved_role is None and actor is not None:
        roles = actor.role_names
        resolved_role = ",".join(roles) if roles else "customer"

    entry = AuditLog(
        event_uuid=uuid.uuid4().hex,
        actor_id=actor.id if actor else None,
        actor_email=actor_email or (actor.email if actor else None),
        actor_role=resolved_role,
        action_type=action_type,
        resource_type=resource_type,
        resource_id=str(resource_id) if resource_id is not None else None,
        request_id=request_id_ctx.get("-"),
        ip_address=ip_address,
        outcome=outcome,
        metadata_json=sanitize_metadata(metadata),
    )
    db.add(entry)
    db.flush()
    logger.info(
        "AUDIT action=%s resource=%s:%s actor=%s outcome=%s",
        action_type,
        resource_type,
        resource_id,
        entry.actor_email or "anonymous",
        outcome,
    )
    return entry
