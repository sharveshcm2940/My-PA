"""Domain exceptions and FastAPI error handlers."""

from __future__ import annotations

import sqlite3

from fastapi import FastAPI, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


class SenseiError(Exception):
    """Base domain exception for the Sensei backend."""

    status_code: int = status.HTTP_400_BAD_REQUEST

    def __init__(self, message: str, *, code: str = "bad_request") -> None:
        super().__init__(message)
        self.message = message
        self.code = code


class NotFoundError(SenseiError):
    """Raised when a requested entity does not exist."""

    status_code = status.HTTP_404_NOT_FOUND

    def __init__(self, message: str) -> None:
        super().__init__(message, code="not_found")


class ConflictError(SenseiError):
    """Raised on duplicate keys or conflicting state."""

    status_code = status.HTTP_409_CONFLICT

    def __init__(self, message: str) -> None:
        super().__init__(message, code="conflict")


class ValidationDomainError(SenseiError):
    """Raised when domain validation fails."""

    status_code = status.HTTP_422_UNPROCESSABLE_CONTENT

    def __init__(self, message: str) -> None:
        super().__init__(message, code="validation_error")


class MissingTimeEstimateError(SenseiError):
    """Raised when a task is submitted without an estimated_minutes value."""

    status_code = status.HTTP_422_UNPROCESSABLE_CONTENT

    def __init__(self, task_title: str) -> None:
        super().__init__(
            f"Time estimate required: how many minutes will '{task_title}' take? "
            "Provide estimated_minutes to add this task.",
            code="missing_time_estimate",
        )


class OllamaUnavailableError(SenseiError):
    """Raised when the local Ollama server cannot be reached or fails."""

    status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    def __init__(self, message: str) -> None:
        super().__init__(message, code="ollama_unavailable")


class UnauthorizedError(SenseiError):
    """Raised when authentication is missing, invalid, or expired."""

    status_code = status.HTTP_401_UNAUTHORIZED

    def __init__(self, message: str = "Authentication required.", *, code: str = "unauthorized") -> None:
        super().__init__(message, code=code)


class ForbiddenError(SenseiError):
    """Raised when CSRF validation or permission check fails."""

    status_code = status.HTTP_403_FORBIDDEN

    def __init__(self, message: str = "Forbidden.", *, code: str = "forbidden") -> None:
        super().__init__(message, code=code)


class AccountLockedError(SenseiError):
    """Raised when an account is temporarily locked due to failed login attempts."""

    status_code = status.HTTP_423_LOCKED

    def __init__(self, message: str) -> None:
        super().__init__(message, code="account_locked")


class RateLimitError(SenseiError):
    """Raised when login rate limit is exceeded."""

    status_code = status.HTTP_429_TOO_MANY_REQUESTS

    def __init__(self, message: str = "Too many login attempts. Please wait a minute and try again.") -> None:
        super().__init__(message, code="rate_limit_exceeded")


def register_exception_handlers(app: FastAPI) -> None:
    """Attach consistent JSON error handlers to the FastAPI app."""

    @app.exception_handler(SenseiError)
    async def handle_sensei_error(_request: Request, exc: SenseiError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": exc.code, "message": exc.message}},
        )

    @app.exception_handler(sqlite3.IntegrityError)
    async def handle_sqlite_integrity(_request: Request, exc: sqlite3.IntegrityError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={
                "error": {
                    "code": "database_conflict",
                    "message": f"Database constraint violated: {exc}",
                }
            },
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content={
                "error": {
                    "code": "request_validation_error",
                    "message": "Invalid request payload or parameters.",
                    "details": jsonable_encoder(exc.errors()),
                }
            },
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(_request: Request, exc: Exception) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "error": {
                    "code": "internal_server_error",
                    "message": str(exc) or "Unexpected internal error.",
                }
            },
        )
