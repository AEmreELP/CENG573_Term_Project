from __future__ import annotations

import time
import uuid

from fastapi import Request, Response
from sqlalchemy import select
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

from app.core.database import SessionLocal
from app.core.logging import get_logger, request_id_ctx
from app.models.admin import ApplicationSetting

logger = get_logger("nexacommerce.http")

MAINTENANCE_EXEMPT_PREFIXES = (
    "/api/v1/health",
    "/api/v1/ready",
    "/api/v1/auth/login",
    "/api/v1/auth/refresh",
    "/api/v1/superadmin",
    "/docs",
    "/openapi.json",
)


class RequestContextMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        req_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:16]
        token = request_id_ctx.set(req_id)
        request.state.request_id = req_id
        start = time.perf_counter()

        try:
            path = request.url.path
            if request.method not in ("GET", "HEAD", "OPTIONS") and not any(
                path.startswith(prefix) for prefix in MAINTENANCE_EXEMPT_PREFIXES
            ):
                if self._is_maintenance_mode_active():
                    from fastapi.responses import JSONResponse
                    return JSONResponse(
                        status_code=503,
                        content={
                            "detail": "NexaCommerce is temporarily in maintenance mode. Only Super Administrators may perform write operations.",
                            "error": {
                                "code": "MAINTENANCE_MODE",
                                "message": "System maintenance mode is enabled.",
                                "details": None,
                                "request_id": req_id,
                            },
                        },
                    )

            response = await call_next(request)
            elapsed_ms = (time.perf_counter() - start) * 1000
            response.headers["X-Request-ID"] = req_id
            response.headers["X-Process-Time-Ms"] = f"{elapsed_ms:.2f}"
            logger.info("%s %s -> %s (%.1fms)", request.method, request.url.path, response.status_code, elapsed_ms)
            return response
        finally:
            request_id_ctx.reset(token)

    @staticmethod
    def _is_maintenance_mode_active() -> bool:
        try:
            with SessionLocal() as db:
                setting = db.scalar(
                    select(ApplicationSetting).where(ApplicationSetting.key == "maintenance_mode")
                )
                if setting and isinstance(setting.value_json, dict):
                    return bool(setting.value_json.get("enabled", False))
                if setting and isinstance(setting.value_json, bool):
                    return setting.value_json
        except Exception:
            return False
        return False
