from typing import Any, Optional
import uuid
from sqlalchemy.orm import Session
from app.models.admin import AuditLog
from app.models.iam import User

FORBIDDEN_LOG_KEYS = {
    "password",
    "new_password",
    "current_password",
    "password_confirmation",
    "password_hash",
    "access_token",
    "refresh_token",
    "token",
    "secret",
    "totp_secret",
    "card_number",
    "cvv",
    "cvc",
    "stripe_secret_key",
}


def _sanitize_metadata(data: Optional[dict[str, Any]]) -> dict[str, Any]:
    if not data:
        return {}
    cleaned: dict[str, Any] = {}
    for k, v in data.items():
        if k.lower() in FORBIDDEN_LOG_KEYS or "secret" in k.lower() or "password" in k.lower():
            cleaned[k] = "[REDACTED]"
        elif isinstance(v, dict):
            cleaned[k] = _sanitize_metadata(v)
        else:
            cleaned[k] = v
    return cleaned


def record_audit_event(
    db: Session,
    *,
    action_type: str,
    resource_type: str,
    resource_id: Optional[str | int] = None,
    actor: Optional[User] = None,
    actor_id: Optional[int] = None,
    actor_role: Optional[str] = None,
    request_id: Optional[str] = None,
    ip_address: Optional[str] = None,
    outcome: str = "success",
    metadata: Optional[dict[str, Any]] = None,
) -> AuditLog:
    resolved_actor_id = actor.id if actor is not None else actor_id
    if actor_role:
        resolved_role = actor_role
    elif actor is not None and actor.role_names:
        resolved_role = ",".join(actor.role_names)
    else:
        resolved_role = "guest"

    entry = AuditLog(
        event_uuid=str(uuid.uuid4()),
        actor_id=resolved_actor_id,
        actor_role=resolved_role,
        action_type=action_type,
        resource_type=resource_type,
        resource_id=str(resource_id) if resource_id is not None else None,
        request_id=request_id,
        ip_address=ip_address,
        outcome=outcome,
        metadata_json=_sanitize_metadata(metadata),
    )
    db.add(entry)
    db.flush()
    return entry
