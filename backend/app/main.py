"""ASGI application factory (`uvicorn app.main:create_app --factory`)."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import errors
from app.api.middleware import BodyLimitMiddleware, RequestIdMiddleware, SecurityHeadersMiddleware
from app.api.route_security import assert_routes_protected
from app.api.routers import (
    admin,
    admin_competitions,
    analytics,
    billing,
    competitions,
    courses,
    feedback,
    golfers,
    health,
    me,
    platform_dashboard,
    public,
    scans,
    team,
    templates,
    uploads,
    webhooks,
)
from app.core.config import Settings, get_settings
from app.core.container import Container, build_container, get_container, set_container
from app.core.logging import configure_logging

API_PREFIX = "/api/v1"
CORS_HEADERS = [
    "Authorization",
    "X-Club-Id",
    "Content-Type",
    "X-Request-Id",
    "Idempotency-Key",
    # The frontend sends the upload ticket headers verbatim, also to the local blob emulation (BLOB_BACKEND=local).
    "x-ms-blob-type",
]
# Only offered to browsers when AUTH_MODE=dev (local/ci); in Azure the preflight refuses them.
DEV_CORS_HEADERS = ["X-Dev-User", "X-Dev-Platform-Admin"]


def create_app(settings: Settings | None = None, container: Container | None = None) -> FastAPI:
    if container is None:
        if settings is None:
            container = get_container()
        else:
            container = build_container(settings)
            set_container(container)
    settings = container.settings
    configure_logging(settings.log_level, settings.applicationinsights_connection_string)
    docs = not settings.is_production
    app = FastAPI(
        title="CardSnap Golf API",
        version=settings.app_version,
        docs_url=f"{API_PREFIX}/docs" if docs else None,
        redoc_url=None,
        openapi_url=f"{API_PREFIX}/openapi.json" if docs else None,
    )
    app.state.container = container
    errors.install(app)
    for router in (
        health.router,
        me.router,
        team.router,
        uploads.router,
        courses.router,
        templates.router,
        scans.router,
        golfers.router,
        competitions.router,
        billing.router,
        webhooks.router,
        analytics.router,
        admin.router,
        feedback.router,
        platform_dashboard.router,
        admin_competitions.router,
        public.router,
    ):
        app.include_router(router, prefix=API_PREFIX)
    if settings.blob_backend == "local":
        app.include_router(uploads.local_blob_router, prefix=API_PREFIX)
    # Deny by default: refuse to start if any route lacks an authentication dependency (ADR-0025).
    assert_routes_protected(app)
    # Starlette runs the last-added middleware first: SecurityHeaders -> RequestId -> CORS -> BodyLimit -> app, so
    # 413/429 responses still carry the CORS headers the browser needs to read them, and every response (including
    # CORS preflights and errors) gets the security headers. CORS: explicit origin allow-list from configuration,
    # no credentials mode (bearer tokens, no cookies), never "*" (Settings refuses it).
    app.add_middleware(BodyLimitMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=CORS_HEADERS + (DEV_CORS_HEADERS if settings.auth_mode == "dev" else []),
        expose_headers=["X-Request-Id", "Content-Disposition", "Retry-After"],
        max_age=600,
    )
    app.add_middleware(RequestIdMiddleware)
    app.add_middleware(SecurityHeadersMiddleware, docs_prefix=f"{API_PREFIX}/docs")
    return app


__all__ = ["create_app", "get_settings"]
