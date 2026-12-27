from fastapi import APIRouter, Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.v1 import admin, auth, files_support, orders, shop, superadmin, users
from app.core import redis
from app.core.config import settings
from app.core.db import get_db
from app.core.errors import register_error_handlers
from app.core.logging import configure_logging
from app.middleware.http import register_middleware
from app.services import app_settings

system = APIRouter(tags=["System"])


@system.get("/health")
def health():
    return {"status": "ok"}


@system.get("/ready")
def ready(db: Session = Depends(get_db)):
    """The database is required; Redis is optional (the application degrades without it)."""
    try:
        db.execute(text("SELECT 1"))
        database = True
    except Exception:
        database = False
    body = {"status": "ready" if database else "unavailable", "database": database, "redis": redis.available()}
    return JSONResponse(body, status_code=200 if database else 503)


@system.get("/store")
def store(db: Session = Depends(get_db)):
    """Public configuration needed by the storefront."""
    return {**app_settings.get(db, "store"), "features": app_settings.get(db, "features"),
            "maintenance": app_settings.get(db, "maintenance"), "currency": settings.PAYMENT_CURRENCY,
            "payment_mode": "stripe-test" if settings.stripe_enabled else "mock"}


def create_app() -> FastAPI:
    settings.validate_runtime()
    configure_logging(settings.LOG_LEVEL)
    app = FastAPI(title=f"{settings.APP_NAME} API", version="1.0.0", debug=False,
                  docs_url="/api/docs", redoc_url=None, openapi_url="/api/openapi.json",
                  description="Errors use the envelope {error: {code, message, details, request_id}}. "
                              "Typical statuses: 401, 403, 404, 409, 422, 429, 502, 503.")
    register_error_handlers(app)
    register_middleware(app)
    app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in settings.CORS_ALLOWED_ORIGINS.split(",")],
                       allow_credentials=True, allow_methods=["GET", "POST", "PATCH", "DELETE"],
                       allow_headers=["Authorization", "Content-Type", "X-Cart-Token", "X-Request-ID"],
                       expose_headers=["X-Cart-Token", "X-Request-ID", "Content-Disposition"])
    for module in (system, auth.router, users.router, shop.router, orders.router, files_support.router,
                   admin.router, superadmin.router):
        app.include_router(module, prefix="/api/v1")
    return app


app = create_app()
