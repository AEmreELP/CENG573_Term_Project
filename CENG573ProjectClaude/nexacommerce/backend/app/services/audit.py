from sqlalchemy.orm import Session

from app.core.logging import request_id_var
from app.models import AuditLog, User

SECRET_WORDS = ("password", "token", "secret", "card", "cvc", "authorization")


def _clean(data: dict) -> dict:
    out = {}
    for key, value in data.items():
        if any(w in key.lower() for w in SECRET_WORDS):
            out[key] = "[redacted]"
        elif isinstance(value, dict):
            out[key] = _clean(value)
        elif isinstance(value, (str, int, float, bool, list, type(None))):
            out[key] = value
        else:
            out[key] = str(value)
    return out


def record(db: Session, actor: User | None, action: str, resource_type: str, resource_id=None,
           outcome: str = "success", **details) -> None:
    """Adds the audit row to the caller's transaction so it commits atomically with the change."""
    role = "anonymous"
    if actor is not None:
        names = actor.role_names
        role = next((r for r in ("super_admin", "admin", "customer") if r in names), ",".join(sorted(names)))
    db.add(AuditLog(actor_id=actor.id if actor else None, actor_role=role, action=action,
                    resource_type=resource_type, resource_id=None if resource_id is None else str(resource_id),
                    request_id=request_id_var.get(), outcome=outcome, details=_clean(details)))
