"""FastAPI dependencies: container, unit of work, authentication, tenancy and roles (ARCHITECTURE §6-7, ADR-0025).

Security model (docs/SECURITY.md):
- Deny by default: every route depends on `get_identity` through `CurrentUserDep`, `StaffDep`/`AdminDep`/`OwnerDep`
  or `PlatformDep`; `app.api.route_security.assert_routes_protected` enforces it when the app is built.
- Membership and role are re-read from the database on every request (no role caching in tokens or sessions).
- Club-scoped ids in paths/bodies are resolved through `TenantRepository` (club_id filter), so another club's id is a
  404, never a 403 that would confirm its existence.
- Platform admin comes from server-side sources only: the `users.is_platform_admin` flag, the PLATFORM_ADMIN_SUBJECTS
  allow-list or the Entra app-role claim; never from a client header in Azure (the X-Dev-* headers exist only with
  AUTH_MODE=dev, which `Settings` refuses outside local/ci).
- Authorisation failures are written to the audit log after the request transaction rolled back.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import timedelta
from typing import Annotated, TypeVar

import sqlalchemy as sa
from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.core import audit
from app.core.container import Container
from app.core.errors import AppError
from app.core.logging import club_id_var, user_id_var
from app.core.rate_limit import RateLimitExceededError
from app.core.security import AuthContext
from app.db.models import AuditLog, User
from app.db.repositories.platform import ClubRepository, UserRepository
from app.domain.enums import Role
from app.services.base import Actor, Service
from app.services.ports import Identity

S = TypeVar("S", bound=Service)
PLATFORM_AUDIT_WINDOW = timedelta(hours=1)
PENDING_AUDIT_KEY = "pending_security_audit"
DENIAL_CODES = frozenset({"club_access_denied", "forbidden_role", "platform_admin_required"})
logger = logging.getLogger(__name__)


def get_container(request: Request) -> Container:
    container: Container = request.app.state.container
    return container


ContainerDep = Annotated[Container, Depends(get_container)]


def get_session(container: ContainerDep) -> Iterator[Session]:
    """One unit of work per request: commit on success, then run inline jobs (QUEUE_BACKEND=inline)."""
    session = container.session_factory()
    try:
        yield session
        session.commit()
    except BaseException:
        session.rollback()
        _write_pending_security_audit(session)
        raise
    finally:
        session.close()
    container.flush_jobs()


def _write_pending_security_audit(session: Session) -> None:
    """Persist authorisation failures queued by `_deny` after the request's own transaction was rolled back
    (same session, so no second connection can block on the request's locks)."""
    pending = session.info.pop(PENDING_AUDIT_KEY, [])
    if not pending:
        return
    try:
        for entry in pending:
            if entry["user_id"] is not None and session.get(User, entry["user_id"]) is None:
                # A first-time user's just-in-time row was rolled back with the request: keep the id as data.
                entry = {**entry, "user_id": None, "data": {**entry["data"], "user_id": str(entry["user_id"])}}
            audit.record(session, **entry)
        session.commit()
    except Exception:  # noqa: BLE001 - auditing must never mask the original error
        session.rollback()
        logger.exception("could not write the security audit entry")


SessionDep = Annotated[Session, Depends(get_session)]


def get_identity(request: Request, container: ContainerDep) -> Identity:
    """Authenticate the bearer token; every authenticated request also counts against a generous per-IP bucket, and
    failed authentications against a strict one (token stuffing / brute force, API.md §0.6)."""
    ip = _client_ip(request) or "unknown"
    _limit(container, ("api_ip", ip))
    try:
        return container.authenticator.authenticate(request.headers)
    except AppError as exc:
        if exc.status == 401:
            logger.warning("authentication failed: %s", exc.code, extra={"extra_fields": {"security_event": "auth_failed", "code": exc.code}})
            _limit(container, ("auth_fail_ip", ip))
        raise


@dataclass(frozen=True)
class CurrentUser:
    user: User
    is_platform_admin: bool


def get_current_user(
    identity: Annotated[Identity, Depends(get_identity)], session: SessionDep, container: ContainerDep
) -> CurrentUser:
    """Just-in-time provisioning keyed by the token subject (FR-1.1)."""
    users = UserRepository(session)
    user = users.by_subject(identity.subject)
    now = container.clock.now()
    if user is None:
        user = users.add(
            User(
                id=uuid.uuid4(),
                external_subject=identity.subject,
                email=identity.email,
                display_name=identity.name[:120] or identity.email,
                is_platform_admin=False,
            )
        )
    elif user.email != identity.email:
        user.email = identity.email
    user.last_login_at = now
    session.flush()
    user_id_var.set(str(user.id))
    return CurrentUser(user, is_platform_admin(user, identity, container))


def is_platform_admin(user: User, identity: Identity, container: Container) -> bool:
    """Server-side sources only (see module docstring); `identity.platform_admin` is set by the Entra authenticator
    from the app-role claim, or by the dev authenticator (AUTH_MODE=dev, local/ci only)."""
    allow_list = container.settings.platform_admin_subject_set
    return bool(user.is_platform_admin or identity.platform_admin or identity.subject in allow_list)


CurrentUserDep = Annotated[CurrentUser, Depends(get_current_user)]


def _strip_port(address: str) -> str:
    """App Service may append "ip:port" (IPv4) or "[ipv6]:port"."""
    if address.startswith("["):
        return address[1:].split("]", 1)[0]
    if address.count(":") == 1:
        return address.rsplit(":", 1)[0]
    return address


def _client_ip(request: Request) -> str | None:
    """The right-most X-Forwarded-For entry is the one added by the Azure front end; earlier entries are client-supplied."""
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return _strip_port(forwarded.split(",")[-1].strip())[:45] or None
    return request.client.host[:45] if request.client else None


def _route_path(request: Request) -> str:
    route = request.scope.get("route")
    return str(getattr(route, "path", request.url.path))


def _audit_platform_access(session: Session, container: Container, user: User, club_id: uuid.UUID, path: str) -> None:
    """Platform-admin access is audited once per request path per hour (ARCHITECTURE §6)."""
    since = container.clock.now() - PLATFORM_AUDIT_WINDOW
    recent = session.scalars(
        sa.select(AuditLog).where(
            AuditLog.action == "platform_admin_access",
            AuditLog.user_id == user.id,
            AuditLog.club_id == club_id,
            AuditLog.created_at >= since,
        )
    )
    if any((entry.data or {}).get("path") == path for entry in recent):
        return
    audit.record(
        session,
        action="platform_admin_access",
        entity_type="club",
        entity_id=club_id,
        club_id=club_id,
        user_id=user.id,
        data={"path": path},
    )


def _deny(
    request: Request,
    session: Session,
    container: Container,
    code: str,
    user: User,
    club_id: uuid.UUID | None,
    message: str | None = None,
    **data: str,
) -> AppError:
    """Queue an audit entry for an authorisation failure (written by `get_session` after rollback) and return the
    error to raise. Bounded per user so a client hammering a forbidden route cannot flood the audit log."""
    ip = _client_ip(request)
    logger.warning(
        "authorisation denied: %s",
        code,
        extra={"extra_fields": {"security_event": "authz_denied", "code": code, "path": _route_path(request)}},
    )
    try:
        # Keyed by the token subject: a first-time user's id changes on every (rolled back) request.
        container.rate_limiter.hit(("audit_denied_user", user.external_subject))
    except RateLimitExceededError:
        return AppError(code, message)
    entry = {
        "action": "security.access_denied",
        "entity_type": "club" if club_id else "platform",
        "entity_id": club_id,
        "club_id": club_id,
        "user_id": user.id,
        "data": {"code": code, "path": _route_path(request), "method": request.method, **data},
        "ip": ip,
    }
    session.info.setdefault(PENDING_AUDIT_KEY, []).append(entry)
    return AppError(code, message)


# Public name for other dependency modules (e.g. app.api.platform_deps): queue the audit entry and get the error.
deny_access = _deny


def require_role(minimum: Role) -> Callable[..., AuthContext]:
    def dependency(request: Request, current: CurrentUserDep, session: SessionDep, container: ContainerDep) -> AuthContext:
        header = request.headers.get("x-club-id")
        if not header:
            raise AppError("club_header_required")
        try:
            club_id = uuid.UUID(header)
        except ValueError as exc:
            raise AppError("bad_request", "X-Club-Id must be a UUID") from exc
        clubs = ClubRepository(session)
        club = clubs.by_id(club_id)
        if club is None:
            raise AppError("club_not_found")
        # Re-verified on every request: a removed member or a demoted admin loses access immediately.
        membership = clubs.membership(club.id, current.user.id)
        via_platform = False
        if membership is not None:
            role = membership.role
        elif current.is_platform_admin:
            role, via_platform = Role.OWNER, True
            _audit_platform_access(session, container, current.user, club.id, _route_path(request))
        else:
            raise _deny(request, session, container, "club_access_denied", current.user, club.id)
        ctx = AuthContext(current.user, club, role, current.is_platform_admin, via_platform, _client_ip(request))
        if not ctx.has(minimum):
            raise _deny(
                request,
                session,
                container,
                "forbidden_role",
                current.user,
                club.id,
                f"Requires role {minimum.value}",
                role=role.value,
                required=minimum.value,
            )
        club_id_var.set(str(club.id))
        return ctx

    return dependency


StaffDep = Annotated[AuthContext, Depends(require_role(Role.STAFF))]
AdminDep = Annotated[AuthContext, Depends(require_role(Role.ADMIN))]
OwnerDep = Annotated[AuthContext, Depends(require_role(Role.OWNER))]


def require_platform(request: Request, current: CurrentUserDep, session: SessionDep, container: ContainerDep) -> CurrentUser:
    """Platform routes: server-side platform-admin check, then a per-admin rate limit (data-export abuse guard)."""
    if not current.is_platform_admin:
        raise _deny(request, session, container, "platform_admin_required", current.user, None)
    _limit(container, ("admin_user", str(current.user.id)))
    return current


PlatformDep = Annotated[CurrentUser, Depends(require_platform)]


# --- rate limiting (API.md §0.6; in-process, per instance) -----------------------------------


def _limit(container: Container, *checks: tuple[str, str]) -> None:
    try:
        container.rate_limiter.hit(*checks)
    except RateLimitExceededError as exc:
        raise AppError(
            "rate_limited",
            "Too many requests",
            {"retry_after": exc.retry_after, "policy": exc.policy},
            headers={"Retry-After": str(exc.retry_after)},
        ) from exc


# Public name for other dependency modules (e.g. app.api.platform_deps): raise 429 when a bucket is empty.
def rate_limit(container: Container, *checks: tuple[str, str]) -> None:
    _limit(container, *checks)


def limit_capture(request: Request, ctx: StaffDep, container: ContainerDep) -> None:
    """POST /uploads and POST /scans: per user, per (validated) club and per client IP. Same StaffDep as the routes, so
    FastAPI resolves the membership once per request and non-members never touch a club's bucket."""
    _limit(
        container,
        ("capture_user", str(ctx.user_id)),
        ("capture_club", str(ctx.club_id)),
        ("capture_ip", _client_ip(request) or "unknown"),
    )


def limit_heavy(current: CurrentUserDep, container: ContainerDep) -> None:
    """Expensive actions (reprocess, auto-layout, template de-skew, imports, test deliveries): per user."""
    _limit(container, ("heavy_user", str(current.user.id)))


def limit_invites(ctx: AdminDep, container: ContainerDep) -> None:
    """Invite e-mails: per inviting admin and per club, counted only for admins of that club."""
    _limit(container, ("invite_user", str(ctx.user_id)), ("invite_club", str(ctx.club_id)))


def limit_feedback(ctx: StaffDep, container: ContainerDep) -> None:
    """Feedback / satisfaction submissions: per user and per club (spam and storage abuse)."""
    _limit(container, ("feedback_user", str(ctx.user_id)), ("feedback_club", str(ctx.club_id)))


def limit_export(current: CurrentUserDep, container: ContainerDep) -> None:
    """CSV/JSON exports and other bulk reads: per user (data exfiltration speed bump)."""
    _limit(container, ("export_user", str(current.user.id)))


def limit_club_create(current: CurrentUserDep, container: ContainerDep) -> None:
    """POST /clubs: every club starts a free trial, so creation is limited per user."""
    _limit(container, ("club_create_user", str(current.user.id)))


def limit_public(request: Request, container: ContainerDep) -> None:
    _limit(container, ("public_ip", _client_ip(request) or "unknown"))


def limit_token(request: Request, container: ContainerDep) -> None:
    _limit(container, ("token_ip", _client_ip(request) or "unknown"))


def limit_stripe(request: Request, container: ContainerDep) -> None:
    _limit(container, ("webhook_ip", _client_ip(request) or "unknown"))


CaptureLimit = Depends(limit_capture)
HeavyLimit = Depends(limit_heavy)
InviteLimit = Depends(limit_invites)
FeedbackLimit = Depends(limit_feedback)
ExportLimit = Depends(limit_export)
ClubCreateLimit = Depends(limit_club_create)
PublicLimit = Depends(limit_public)
TokenLimit = Depends(limit_token)
StripeLimit = Depends(limit_stripe)


def actor(ctx: AuthContext) -> Actor:
    return Actor(club_id=ctx.club.id, user_id=ctx.user.id, role=ctx.role, ip=ctx.ip)


def service(cls: type[S], session: Session, container: Container, ctx: AuthContext) -> S:
    return cls(session, container, actor(ctx))
