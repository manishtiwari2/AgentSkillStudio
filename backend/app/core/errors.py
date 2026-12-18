"""Consistent API error responses.

Every error leaves the API as::

    {"error": {"code": "...", "message": "...", "details": {...}}}
"""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


class ApiError(Exception):
    def __init__(self, status_code: int, code: str, message: str, details: dict | None = None):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details or {}


def not_found(resource: str = "Resource") -> ApiError:
    return ApiError(404, "not_found", f"{resource} not found")


def validation_error(message: str, details: dict | None = None) -> ApiError:
    return ApiError(422, "validation_error", message, details)


def conflict(message: str) -> ApiError:
    return ApiError(409, "conflict", message)


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api_error_handler(request: Request, exc: ApiError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": exc.code, "message": exc.message, "details": exc.details}},
        )

    @app.exception_handler(Exception)
    async def _unhandled_handler(request: Request, exc: Exception) -> JSONResponse:
        # Never leak stack traces or secrets to clients.
        return JSONResponse(
            status_code=500,
            content={"error": {"code": "internal_error", "message": "Internal server error", "details": {}}},
        )
