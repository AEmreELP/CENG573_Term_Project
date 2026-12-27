from __future__ import annotations

from typing import Any

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.core.logging import get_logger, request_id_ctx

logger = get_logger("nexacommerce.exceptions")


class AppException(Exception):
    def __init__(
        self,
        message: str,
        status_code: int = status.HTTP_400_BAD_REQUEST,
        code: str = "BAD_REQUEST",
        details: Any = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code
        self.details = details


class AuthenticationError(AppException):
    def __init__(self, message: str = "Authentication required or invalid credentials.", code: str = "AUTHENTICATION_FAILED") -> None:
        super().__init__(message=message, status_code=status.HTTP_401_UNAUTHORIZED, code=code)


class AuthorizationError(AppException):
    def __init__(self, message: str = "You do not have permission to perform this action.", code: str = "FORBIDDEN") -> None:
        super().__init__(message=message, status_code=status.HTTP_403_FORBIDDEN, code=code)


class NotFoundError(AppException):
    def __init__(self, message: str = "Requested resource was not found.", code: str = "NOT_FOUND") -> None:
        super().__init__(message=message, status_code=status.HTTP_404_NOT_FOUND, code=code)


class ConflictError(AppException):
    def __init__(self, message: str = "Resource conflict or duplicate record.", code: str = "CONFLICT", details: Any = None) -> None:
        super().__init__(message=message, status_code=status.HTTP_409_CONFLICT, code=code, details=details)


class InventoryConflictError(ConflictError):
    def __init__(self, message: str = "Insufficient available inventory for requested product.", details: Any = None) -> None:
        super().__init__(message=message, code="INVENTORY_CONFLICT", details=details)


class InvalidStateTransitionError(AppException):
    def __init__(self, message: str = "Invalid status transition requested.") -> None:
        super().__init__(message=message, status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, code="INVALID_STATE_TRANSITION")


class ExternalIntegrationError(AppException):
    def __init__(self, message: str = "External service request failed.", details: Any = None) -> None:
        super().__init__(message=message, status_code=status.HTTP_502_BAD_GATEWAY, code="EXTERNAL_SERVICE_ERROR", details=details)


class MaintenanceModeError(AppException):
    def __init__(self, message: str = "NexaCommerce is temporarily undergoing scheduled maintenance.") -> None:
        super().__init__(message=message, status_code=status.HTTP_503_SERVICE_UNAVAILABLE, code="MAINTENANCE_MODE")


def _error_payload(code: str, message: str, details: Any = None) -> dict[str, Any]:
    req_id = request_id_ctx.get("-")
    return {
        "detail": message,
        "error": {
            "code": code,
            "message": message,
            "details": details,
            "request_id": req_id,
        },
    }


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppException)
    async def handle_app_exception(_request: Request, exc: AppException) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_payload(exc.code, exc.message, exc.details),
        )

    @app.exception_handler(HTTPException)
    async def handle_http_exception(_request: Request, exc: HTTPException) -> JSONResponse:
        msg = exc.detail if isinstance(exc.detail, str) else "HTTP error occurred."
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_payload(f"HTTP_{exc.status_code}", msg, None if isinstance(exc.detail, str) else exc.detail),
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_exception(_request: Request, exc: RequestValidationError) -> JSONResponse:
        sanitized_errors = []
        for err in exc.errors():
            sanitized_errors.append(
                {
                    "loc": [str(part) for part in err.get("loc", [])],
                    "msg": err.get("msg", "Invalid value"),
                    "type": err.get("type", "value_error"),
                }
            )
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content=_error_payload("VALIDATION_ERROR", "Request payload or parameters failed validation.", sanitized_errors),
        )

    @app.exception_handler(IntegrityError)
    async def handle_integrity_error(_request: Request, exc: IntegrityError) -> JSONResponse:
        logger.warning("Database integrity violation: %s", type(exc).__name__)
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content=_error_payload("DATABASE_INTEGRITY_ERROR", "A conflicting or duplicate record violates data constraints."),
        )

    @app.exception_handler(SQLAlchemyError)
    async def handle_sqlalchemy_error(_request: Request, exc: SQLAlchemyError) -> JSONResponse:
        logger.error("Database operation failed: %s", type(exc).__name__)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=_error_payload("DATABASE_ERROR", "A database error occurred while processing the request."),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(_request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled application error: %s", type(exc).__name__)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=_error_payload("INTERNAL_SERVER_ERROR", "An unexpected internal error occurred."),
        )
