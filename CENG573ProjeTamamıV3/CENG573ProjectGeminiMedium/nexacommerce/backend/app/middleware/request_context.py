import logging
import time
import uuid
from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from app.core.config import get_settings
import app.core.database as db_module
from app.core.security import decode_access_token
from app.models.admin import ApplicationSetting

logger = logging.getLogger("nexacommerce.http")


class RequestContextMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        request.state.request_id = request_id
        settings = get_settings()

        # Check Content-Length against MAX_UPLOAD_SIZE (+ 512 KB multipart overhead)
        cl_header = request.headers.get("content-length")
        if cl_header and cl_header.isdigit():
            if int(cl_header) > settings.MAX_UPLOAD_SIZE + 524_288:
                return JSONResponse(
                    status_code=413,
                    content={
                        "error": "payload_too_large",
                        "message": f"Request exceeds maximum allowed upload size ({settings.MAX_UPLOAD_SIZE} bytes).",
                        "request_id": request_id,
                    },
                    headers={"X-Request-ID": request_id},
                )

        # Check Maintenance Mode (exempt health, ready, auth, and super_admin requests)
        path = request.url.path
        exempt_prefixes = ("/health", "/ready", "/api/v1/health", "/api/v1/ready", "/api/v1/auth", "/api/v1/superadmin", "/docs", "/openapi.json")
        if not any(path.startswith(p) for p in exempt_prefixes):
            is_maintenance = False
            try:
                with db_module.SessionLocal() as session:
                    setting = (
                        session.query(ApplicationSetting)
                        .filter(ApplicationSetting.key == "maintenance_mode")
                        .first()
                    )
                    if setting and setting.value_json.get("enabled") is True:
                        is_maintenance = True
            except Exception:
                is_maintenance = False

            if is_maintenance:
                is_super = False
                auth_header = request.headers.get("Authorization", "")
                if auth_header.startswith("Bearer "):
                    try:
                        payload = decode_access_token(auth_header[7:].strip())
                        if "super_admin" in (payload.get("roles") or []):
                            is_super = True
                    except Exception:
                        is_super = False
                if not is_super:
                    return JSONResponse(
                        status_code=503,
                        content={
                            "error": "maintenance_mode",
                            "message": "NexaCommerce is temporarily undergoing scheduled maintenance.",
                            "request_id": request_id,
                        },
                        headers={"X-Request-ID": request_id},
                    )

        start = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = (time.perf_counter() - start) * 1000.0

        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=(), payment=(), usb=()"
        response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
        response.headers["Cross-Origin-Embedder-Policy"] = "require-corp"
        response.headers["Cross-Origin-Resource-Policy"] = "same-origin"
        if not path.startswith(("/docs", "/redoc")):
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; "
                "script-src 'self'; "
                "style-src 'self'; "
                "img-src 'self' data: blob:; "
                "font-src 'self' data:; "
                "connect-src 'self'; "
                "object-src 'none'; "
                "base-uri 'self'; "
                "frame-ancestors 'none'; "
                "form-action 'self'"
            )
        if "server" in response.headers:
            del response.headers["server"]
        logger.info(
            "%s %s -> %s (%.1f ms) [req_id=%s]",
            request.method,
            path,
            response.status_code,
            elapsed_ms,
            request_id,
        )
        return response
