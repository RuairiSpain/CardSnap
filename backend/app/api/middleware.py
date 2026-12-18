"""Pure-ASGI middleware: request id propagation, security headers and the 10 MB request body limit (413)."""

from __future__ import annotations

import json
import re
import uuid
from typing import Any

from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.logging import club_id_var, request_id_var, user_id_var

MAX_BODY_BYTES = 10 * 1024 * 1024
_SAFE_ID = re.compile(r"^[A-Za-z0-9._-]{1,100}$")


def _header(scope: Scope, name: bytes) -> str | None:
    for key, value in scope.get("headers", []):
        if key.lower() == name:
            return str(value.decode("latin-1"))
    return None


class RequestIdMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        incoming = _header(scope, b"x-request-id")
        request_id = incoming if incoming and _SAFE_ID.match(incoming) else str(uuid.uuid4())
        tokens = (request_id_var.set(request_id), club_id_var.set(None), user_id_var.set(None))
        scope.setdefault("state", {})["request_id"] = request_id

        async def send_with_id(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                headers.append((b"x-request-id", request_id.encode()))
                message["headers"] = headers
            await send(message)

        try:
            await self.app(scope, receive, send_with_id)
        finally:
            request_id_var.reset(tokens[0])
            club_id_var.reset(tokens[1])
            user_id_var.reset(tokens[2])


class PayloadTooLargeError(StarletteHTTPException):
    """Raised from `receive` once a streamed body passes the limit; FastAPI re-raises HTTPException unchanged."""

    def __init__(self, max_bytes: int) -> None:
        super().__init__(status_code=413, detail="Request body too large")
        self.max_bytes = max_bytes


class BodyLimitMiddleware:
    """413 payload_too_large for bodies over `max_bytes`: by Content-Length up front, and while streaming (chunked)."""

    def __init__(self, app: ASGIApp, max_bytes: int = MAX_BODY_BYTES) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def _reject(self, send: Send) -> None:
        body: dict[str, Any] = {
            "error": {
                "code": "payload_too_large",
                "message": "Request body too large",
                "details": {"max_bytes": self.max_bytes},
                "request_id": request_id_var.get(),
            }
        }
        payload = json.dumps(body).encode()
        await send(
            {
                "type": "http.response.start",
                "status": 413,
                "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(payload)).encode())],
            }
        )
        await send({"type": "http.response.body", "body": payload})

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        length = _header(scope, b"content-length")
        if length is not None and length.isdigit() and int(length) > self.max_bytes:
            await self._reject(send)
            return
        received = 0
        started = False

        async def limited_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self.max_bytes:
                    raise PayloadTooLargeError(self.max_bytes)
            return message

        async def tracking_send(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self.app(scope, limited_receive, tracking_send)
        except PayloadTooLargeError:
            if started:
                raise
            await self._reject(send)


# API responses are JSON/CSV/images consumed by fetch(); none of them is meant to be rendered as a page or framed.
API_CSP = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
# Swagger UI (non-prod only) loads its bundle from a CDN; it gets no CSP override beyond framing.
DOCS_CSP = "frame-ancestors 'none'"
SECURITY_HEADERS: tuple[tuple[bytes, bytes], ...] = (
    (b"strict-transport-security", b"max-age=63072000; includeSubDomains"),
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"DENY"),
    (b"referrer-policy", b"no-referrer"),
    (b"permissions-policy", b"camera=(), microphone=(), geolocation=(), payment=(), usb=()"),
    (b"cross-origin-opener-policy", b"same-origin"),
    (b"x-permitted-cross-domain-policies", b"none"),
)


class SecurityHeadersMiddleware:
    """Adds hardening headers to every HTTP response (ADR-0025). Handlers may set their own values; this middleware
    only fills in missing ones. `Cache-Control: no-store` is the default for every API response (they are
    per-user/per-club and often personal data); `Server` headers are dropped."""

    def __init__(self, app: ASGIApp, docs_prefix: str = "/api/v1/docs") -> None:
        self.app = app
        self.docs_prefixes = (docs_prefix, docs_prefix.rsplit("/", 1)[0] + "/openapi.json")

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        is_docs = str(scope.get("path", "")).startswith(self.docs_prefixes)

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = [(k, v) for k, v in message.get("headers", []) if k.lower() != b"server"]
                present = {k.lower() for k, _ in headers}
                extra = [*SECURITY_HEADERS, (b"content-security-policy", (DOCS_CSP if is_docs else API_CSP).encode())]
                if not is_docs:
                    extra.append((b"cache-control", b"no-store"))
                    extra.append((b"pragma", b"no-cache"))
                headers.extend((k, v) for k, v in extra if k not in present)
                message["headers"] = headers
            await send(message)

        await self.app(scope, receive, send_with_headers)
