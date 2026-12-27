from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.v1 import (
    admin,
    auth,
    cart,
    files,
    orders,
    payments,
    products,
    reviews,
    superadmin,
    support,
    system,
    users,
)
from app.core.config import settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging
from app.middleware.request_context import RequestContextMiddleware

configure_logging()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    storage_root = Path(settings.UPLOAD_DIRECTORY)
    for sub in (
        "public/products",
        "private/profiles",
        "private/support",
        "private/returns",
        "private/imports",
        "private/exports",
        "private/invoices",
    ):
        (storage_root / sub).mkdir(parents=True, exist_ok=True)
    yield


def create_application() -> FastAPI:
    app = FastAPI(
        title=f"{settings.APP_NAME} API",
        description="Modular Full-Stack E-Commerce and Operations Management REST API",
        version="1.0.0",
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID", "X-Process-Time-Ms"],
    )
    app.add_middleware(RequestContextMiddleware)

    register_exception_handlers(app)

    api_v1 = APIRouter(prefix=settings.API_V1_PREFIX)
    api_v1.include_router(system.router)
    api_v1.include_router(auth.router)
    api_v1.include_router(users.router)
    api_v1.include_router(products.router)
    api_v1.include_router(cart.router)
    api_v1.include_router(orders.router)
    api_v1.include_router(payments.router)
    api_v1.include_router(reviews.router)
    api_v1.include_router(files.router)
    api_v1.include_router(support.router)
    api_v1.include_router(admin.router)
    api_v1.include_router(superadmin.router)
    app.include_router(api_v1)

    public_storage = Path(settings.UPLOAD_DIRECTORY) / "public"
    public_storage.mkdir(parents=True, exist_ok=True)
    app.mount("/storage/public", StaticFiles(directory=str(public_storage)), name="public_storage")

    return app


app = create_application()
