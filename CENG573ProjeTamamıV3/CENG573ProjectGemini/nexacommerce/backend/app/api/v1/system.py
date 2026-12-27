from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.core.config import settings
from app.core.redis_client import cache_manager
from app.integrations.shipping_service import shipping_integration
from app.integrations.smtp_service import smtp_integration
from app.integrations.stripe_service import payment_gateway
from app.models.admin import ApplicationSetting, FeatureFlag

router = APIRouter(tags=["System & Health"])


@router.get("/health")
def health_check() -> dict[str, Any]:
    """Liveness check confirming the FastAPI service is running."""
    return {
        "status": "healthy",
        "service": settings.APP_NAME,
        "environment": settings.APP_ENV,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/ready")
def readiness_check(db: Session = Depends(get_db)) -> JSONResponse:
    """Readiness check validating database connectivity, Redis availability, and external adapters."""
    db_ok = False
    try:
        db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False

    redis_ok, redis_mode = cache_manager.ping()
    payload = {
        "status": "ready" if db_ok else "not_ready",
        "database": "connected" if db_ok else "unreachable",
        "redis": redis_mode,
        "redis_connected": redis_ok,
        "integrations": {
            "payment": payment_gateway.get_status(),
            "smtp": smtp_integration.get_status(),
            "shipping": shipping_integration.get_status(),
        },
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    code = status.HTTP_200_OK if db_ok else status.HTTP_503_SERVICE_UNAVAILABLE
    return JSONResponse(status_code=code, content=payload)


@router.get("/public-config")
def get_public_storefront_config(db: Session = Depends(get_db)) -> dict[str, Any]:
    """Return non-sensitive storefront configuration, active feature flags, and maintenance status."""
    flags = {
        f.key: f.is_enabled
        for f in db.scalars(select(FeatureFlag)).all()
    }
    maint = db.scalar(select(ApplicationSetting).where(ApplicationSetting.key == "maintenance_mode"))
    maint_enabled = bool(
        maint and isinstance(maint.value_json, dict) and maint.value_json.get("enabled", False)
    )
    return {
        "app_name": settings.APP_NAME,
        "currency": settings.DEFAULT_CURRENCY,
        "default_tax_rate": str(settings.DEFAULT_TAX_RATE),
        "free_shipping_threshold": str(settings.FREE_SHIPPING_THRESHOLD),
        "standard_shipping_rate": str(settings.STANDARD_SHIPPING_RATE),
        "express_shipping_rate": str(settings.EXPRESS_SHIPPING_RATE),
        "payment_provider_mode": "stripe" if payment_gateway.use_live_stripe_sdk else "mock",
        "maintenance_mode": maint_enabled,
        "feature_flags": flags,
    }
