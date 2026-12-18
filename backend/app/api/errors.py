"""Exception handlers producing the error envelope (API.md §0.5)."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.middleware import API_CSP, SECURITY_HEADERS, PayloadTooLargeError
from app.core.errors import AppError
from app.core.logging import request_id_var

logger = logging.getLogger(__name__)
_HTTP_CODES = {
    400: "bad_request",
    401: "unauthenticated",
    403: "forbidden_role",
    404: "not_found",
    405: "bad_request",
    413: "payload_too_large",
}


def envelope(
    status: int, code: str, message: str, details: dict[str, Any] | None = None, headers: dict[str, str] | None = None
) -> JSONResponse:
    body = {"error": {"code": code, "message": message, "details": details or {}, "request_id": request_id_var.get()}}
    return JSONResponse(status_code=status, content=body, headers=headers or None)


async def app_error_handler(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, AppError)  # noqa: S101 - registered for AppError only
    if exc.status >= 500:
        logger.error("app error %s: %s", exc.code, exc.message)
    elif exc.status == 429:
        logger.warning("rate limited: %s", exc.details.get("policy"))
    return envelope(exc.status, exc.code, exc.message, exc.details, exc.headers)


async def validation_error_handler(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)  # noqa: S101
    errors = [{"loc": list(e.get("loc", ())), "type": e.get("type", "value_error")} for e in exc.errors()]
    return envelope(422, "validation_error", "Request validation failed", {"errors": errors})


async def http_error_handler(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, StarletteHTTPException)  # noqa: S101
    if isinstance(exc.__cause__, PayloadTooLargeError):
        # Body parsing may wrap the streamed-limit error in a generic 400; report the real cause.
        exc = exc.__cause__
    code = _HTTP_CODES.get(exc.status_code, "bad_request")
    details: dict[str, Any] = {"resource": "route"} if exc.status_code == 404 else {}
    if exc.status_code == 413:
        details = {"max_bytes": getattr(exc, "max_bytes", None)}
    return envelope(exc.status_code, code, str(exc.detail), details)


async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
    # ServerErrorMiddleware runs outside user middleware, after its context and header wrappers unwind.
    request_id = request.state.request_id
    token = request_id_var.set(request_id)
    try:
        logger.exception("unhandled error", exc_info=exc)
        headers = {key.decode(): value.decode() for key, value in SECURITY_HEADERS}
        headers.update(
            {
                "X-Request-ID": request_id,
                "Content-Security-Policy": API_CSP,
                "Cache-Control": "no-store",
                "Pragma": "no-cache",
            }
        )
        return envelope(500, "internal_error", "Internal server error", headers=headers)
    finally:
        request_id_var.reset(token)


def install(app: FastAPI) -> None:
    app.add_exception_handler(AppError, app_error_handler)
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.add_exception_handler(StarletteHTTPException, http_error_handler)
    app.add_exception_handler(Exception, unhandled_error_handler)
