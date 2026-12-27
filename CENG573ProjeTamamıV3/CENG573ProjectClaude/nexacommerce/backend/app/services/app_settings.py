"""Typed access to application settings and feature flags."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import Invalid
from app.models import ApplicationSetting

DEFAULTS: dict[str, dict] = {
    "tax": {"default_rate": str(settings.DEFAULT_TAX_RATE)},
    "shipping": {"free_threshold": "100.00",
                 "methods": {"standard": {"label": "Standard (3-5 days)", "price": "5.00"},
                             "express": {"label": "Express (1-2 days)", "price": "15.00"}}},
    "features": {"reviews": True, "wishlist": True, "guest_cart": True, "support": True},
    "maintenance": {"enabled": False, "message": "We are performing scheduled maintenance."},
    "store": {"name": "NexaCommerce", "support_email": "support@nexacommerce.example"},
}


def get(db: Session, key: str) -> dict:
    row = db.scalar(select(ApplicationSetting).where(ApplicationSetting.key == key))
    return {**DEFAULTS.get(key, {}), **(row.value if row else {})}


def all_settings(db: Session) -> dict:
    return {key: get(db, key) for key in DEFAULTS}


def _validate(key: str, value: dict) -> None:
    from decimal import Decimal, InvalidOperation

    def number(raw, low, high):
        try:
            parsed = Decimal(str(raw))
        except InvalidOperation:
            raise Invalid(f"{key}: '{raw}' is not a number.")
        if not parsed.is_finite() or not low <= parsed <= high:
            raise Invalid(f"{key}: value must be between {low} and {high}.")

    if key == "tax":
        number(value["default_rate"], 0, 1)
    elif key == "shipping":
        number(value["free_threshold"], 0, 10**9)
        if not isinstance(value["methods"], dict) or not value["methods"]:
            raise Invalid("At least one shipping method is required.")
        for method in value["methods"].values():
            if not isinstance(method, dict) or not method.get("label"):
                raise Invalid("Each shipping method needs a label and a price.")
            number(method.get("price"), 0, 10**6)
    elif key in ("features", "maintenance"):
        flags = value.values() if key == "features" else [value.get("enabled")]
        if not all(isinstance(v, bool) for v in flags):
            raise Invalid(f"{key}: flags must be true or false.")


def put(db: Session, key: str, value: dict) -> dict:
    if key not in DEFAULTS:
        raise Invalid(f"Unknown setting '{key}'.")
    unknown = set(value) - set(DEFAULTS[key])
    if unknown:
        raise Invalid(f"Unknown fields for {key}: {', '.join(sorted(unknown))}")
    merged = {**get(db, key), **value}
    _validate(key, merged)
    row = db.scalar(select(ApplicationSetting).where(ApplicationSetting.key == key))
    if row:
        row.value = merged
    else:
        db.add(ApplicationSetting(key=key, value=merged))
    db.flush()
    return merged


def feature_enabled(db: Session, name: str) -> bool:
    return bool(get(db, "features").get(name, True))
