"""Request id, size limit, security headers, access log and maintenance mode."""
import logging
import re
import time
import uuid

from fastapi import FastAPI, Request
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from app.core import security
from app.core.config import settings
from app.core.db import SessionLocal
from app.core.errors import envelope
from app.core.logging import request_id_var
from app.models import User, UserSession
from app.services import app_settings

log = logging.getLogger("app.access")
OPEN_DURING_MAINTENANCE = ("/api/v1/auth", "/api/v1/health", "/api/v1/ready", "/api/v1/superadmin",
                           "/api/v1/payments/webhook", "/api/v1/store", "/api/docs", "/api/openapi.json")


def _maintenance_block(path: str, authorization: str) -> str | None:
    if path.startswith(OPEN_DURING_MAINTENANCE):
        return None
    with SessionLocal() as db:
        mode = app_settings.get(db, "maintenance")
        if not mode["enabled"]:
            return None
        payload = security.decode_access_token(authorization.removeprefix("Bearer "))
        if payload:
            session = db.scalar(select(UserSession).where(UserSession.public_id == payload["sid"],
                                                          UserSession.revoked_at.is_(None)))
            if session and db.get(User, session.user_id).is_staff:
                return None
        return mode["message"]


def register_middleware(app: FastAPI) -> None:
    @app.middleware("http")
    async def context(request: Request, call_next):
        incoming = request.headers.get("x-request-id", "")
        rid = incoming if re.fullmatch(r"[A-Za-z0-9-]{8,64}", incoming) else uuid.uuid4().hex
        request.state.request_id = rid
        token = request_id_var.set(rid)
        started = time.perf_counter()
        try:
            length = request.headers.get("content-length", "0")
            if length.isdigit() and int(length) > settings.MAX_UPLOAD_SIZE + 64 * 1024:
                response = envelope(request, 413, "request_too_large", "The request body is too large.")
            else:
                message = None
                try:
                    message = await run_in_threadpool(_maintenance_block, request.url.path,
                                                      request.headers.get("authorization", ""))
                    response = (envelope(request, 503, "maintenance", message) if message
                                else await call_next(request))
                except Exception:
                    log.exception("unhandled error")
                    response = envelope(request, 500, "internal_error", "An unexpected error occurred.")
            response.headers["X-Request-ID"] = rid
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["Referrer-Policy"] = "no-referrer"
            log.info("%s %s %s %.0fms", request.method, request.url.path, response.status_code,
                     (time.perf_counter() - started) * 1000)
            return response
        finally:
            request_id_var.reset(token)
