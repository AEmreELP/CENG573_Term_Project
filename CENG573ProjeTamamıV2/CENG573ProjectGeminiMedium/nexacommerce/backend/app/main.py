import logging
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from app.api.v1 import admin, auth, cart, files, orders, payments, products, superadmin, support, users
from app.core.config import get_settings
from app.core.database import check_db_ready
from app.core.exceptions import register_exception_handlers
from app.integrations.redis_client import cache_client
from app.integrations.stripe_gateway import payment_gateway
from app.middleware.request_context import RequestContextMiddleware


def create_app() -> FastAPI:
    settings = get_settings()
    logging.basicConfig(
        level=getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO),
        format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
    )

    app = FastAPI(
        title=f"{settings.APP_NAME} API",
        description="Full-Stack E-Commerce and Management Platform REST API (Sandbox Academic Evaluation)",
        version="1.0.0",
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )

    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID"],
    )

    register_exception_handlers(app)

    # Mount public product media directory
    public_products_dir = Path(settings.UPLOAD_DIRECTORY) / "public" / "products"
    public_products_dir.mkdir(parents=True, exist_ok=True)
    app.mount("/media/products", StaticFiles(directory=str(public_products_dir)), name="product_media")

    # Health & Readiness endpoints (both root and /api/v1)
    @app.get("/health", tags=["System"])
    @app.get("/api/v1/health", tags=["System"])
    def health_check():
        return {"status": "healthy", "service": settings.APP_NAME, "environment": settings.APP_ENV}

    @app.get("/ready", tags=["System"])
    @app.get("/api/v1/ready", tags=["System"])
    def readiness_check():
        db_ok = check_db_ready()
        redis_info = cache_client.health_status()
        status_code = 200 if db_ok else 503
        return JSONResponse(
            status_code=status_code,
            content={
                "ready": db_ok,
                "database": "connected" if db_ok else "unavailable",
                "cache": redis_info,
                "payment_gateway": payment_gateway.status_report(),
            },
        )

    api_prefix = "/api/v1"
    app.include_router(auth.router, prefix=api_prefix)
    app.include_router(users.router, prefix=api_prefix)
    app.include_router(products.router, prefix=api_prefix)
    app.include_router(cart.router, prefix=api_prefix)
    app.include_router(orders.router, prefix=api_prefix)
    app.include_router(payments.router, prefix=api_prefix)
    app.include_router(files.router, prefix=api_prefix)
    app.include_router(support.router, prefix=api_prefix)
    app.include_router(admin.router, prefix=api_prefix)
    app.include_router(superadmin.router, prefix=api_prefix)

    return app


app = create_app()
