"""Deny-by-default route policy, verified when the app is built (ADR-0025, docs/SECURITY.md).

Every `APIRoute` must depend (directly or transitively) on `get_identity`, i.e. use `CurrentUserDep`,
`StaffDep`/`AdminDep`/`OwnerDep` (`require_role`) or `PlatformDep`. The only exceptions are the explicit public
allow-list below; each of those authenticates in another way (Stripe signature, invite token, local SAS signature) or
exposes nothing sensitive. Routes under `/admin` or `/platform` must also depend on `require_platform`, except
read-only (GET) routes, which may use `require_platform_staff` (platform admins or read-only support staff, both
server-side flags; app.api.platform_deps).

New routers need no registration: `create_app` calls `assert_routes_protected`, so a route without an auth dependency
fails at startup (and in tests) instead of shipping unauthenticated.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from typing import Any

from fastapi import FastAPI
from fastapi.routing import APIRoute

from app.api import public_routes
from app.api.deps import get_identity, require_platform
from app.api.platform_deps import require_platform_staff

# (method, path) pairs reachable without a bearer token; keep this list short and documented in docs/SECURITY.md.
# Paths are compared without converter suffixes ("{blob_path:path}" -> "{blob_path}").
PUBLIC_ROUTES: frozenset[tuple[str, str]] = frozenset(
    {
        ("GET", "/api/v1/health"),  # liveness: version/commit only
        ("GET", "/api/v1/health/ready"),  # readiness: ok/fail flags only, rate limited per IP
        ("GET", "/api/v1/meta/plans"),  # public price list, rate limited per IP
        ("POST", "/api/v1/billing/webhook"),  # Stripe-Signature verified (tolerance 300 s) + idempotent by event id
        ("GET", "/api/v1/invites/lookup"),  # 256-bit invite token, hashed at rest, rate limited per IP
        ("PUT", "/api/v1/_local-blob/{blob_path}"),  # BLOB_BACKEND=local only (local/ci): HMAC-signed URL
        ("GET", "/api/v1/_local-blob/{blob_path}"),
    }
) | public_routes.PUBLIC_ROUTES | public_routes.LOCAL_BLOB_PUBLIC_ROUTES
READ_ONLY_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
PLATFORM_PREFIXES: tuple[str, ...] = ("/api/v1/admin", "/api/v1/platform")


def _calls(dependant: Any, seen: set[int] | None = None) -> Iterable[Callable[..., Any]]:
    seen = set() if seen is None else seen
    for dep in getattr(dependant, "dependencies", []):
        if id(dep) in seen:
            continue
        seen.add(id(dep))
        if dep.call is not None:
            yield dep.call
        yield from _calls(dep, seen)


def route_dependencies(route: APIRoute) -> set[Callable[..., Any]]:
    return set(_calls(route.dependant))


def is_authenticated(route: APIRoute) -> bool:
    return get_identity in route_dependencies(route)


def requires_platform(route: APIRoute) -> bool:
    """Full platform admin, or (read-only routes only) platform staff incl. support."""
    deps = route_dependencies(route)
    if require_platform in deps:
        return True
    return route.methods <= READ_ONLY_METHODS and require_platform_staff in deps


def normalized_path(path: str) -> str:
    return re.sub(r"\{(\w+):\w+\}", r"{\1}", path)


def route_violations(app: FastAPI, public: frozenset[tuple[str, str]] = PUBLIC_ROUTES) -> list[str]:
    """Human-readable policy violations; empty when every route is protected as described in the module docstring."""
    problems: list[str] = []
    for route in app.routes:
        if not isinstance(route, APIRoute):
            continue
        for method in sorted(route.methods - {"HEAD", "OPTIONS"}):
            key = (method, normalized_path(route.path))
            if key in public:
                if route.path.startswith(PLATFORM_PREFIXES):
                    problems.append(f"{method} {route.path}: platform routes cannot be public")
                continue
            if not is_authenticated(route):
                problems.append(f"{method} {route.path}: no authentication dependency (use CurrentUserDep/StaffDep/...)")
            elif route.path.startswith(PLATFORM_PREFIXES) and not requires_platform(route):
                problems.append(f"{method} {route.path}: platform route without PlatformDep")
    return problems


def assert_routes_protected(app: FastAPI) -> None:
    problems = route_violations(app)
    if problems:
        raise RuntimeError("route security policy violated:\n" + "\n".join(problems))
