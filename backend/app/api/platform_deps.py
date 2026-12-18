"""Platform staff roles, layered on app.api.deps without changing it (ADR-0027/0028).

- `PlatformStaffDep`: platform admins *or* read-only platform support staff (`users.is_platform_support`). Both flags
  are server-side only (database / identity provider); nothing a client sends can grant them.
- `PlatformDep` (from deps) stays the dependency for every platform *write*.
- `audit_platform_read`: cross-tenant reads by platform staff are audited (`platform_admin_access`, with the staff role)
  once per path, club and hour.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import timedelta
from typing import Annotated

import sqlalchemy as sa
from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.api.deps import ContainerDep, CurrentUserDep, SessionDep, deny_access, rate_limit
from app.core import audit
from app.core.container import Container
from app.db.models import AuditLog, User
from app.domain.enums import PlatformRole

READ_AUDIT_WINDOW = timedelta(hours=1)


@dataclass(frozen=True)
class PlatformStaff:
    user: User
    role: PlatformRole

    @property
    def can_write(self) -> bool:
        return self.role is PlatformRole.ADMIN


def platform_role(user: User, is_platform_admin: bool) -> PlatformRole | None:
    if is_platform_admin:
        return PlatformRole.ADMIN
    if getattr(user, "is_platform_support", False):
        return PlatformRole.SUPPORT
    return None


def require_platform_staff(request: Request, current: CurrentUserDep, session: SessionDep, container: ContainerDep) -> PlatformStaff:
    """GET-only platform routes (route_security accepts this dependency for read-only routes). Shares the per-user
    platform bucket with `require_platform`, so cross-tenant reads (dashboard, inbox, mirrors) are rate limited too."""
    role = platform_role(current.user, current.is_platform_admin)
    if role is None:
        raise deny_access(request, session, container, "platform_admin_required", current.user, None)
    rate_limit(container, ("admin_user", str(current.user.id)))
    return PlatformStaff(current.user, role)


PlatformStaffDep = Annotated[PlatformStaff, Depends(require_platform_staff)]


def route_path(request: Request) -> str:
    route = request.scope.get("route")
    return str(getattr(route, "path", request.url.path))


def audit_platform_read(
    session: Session, container: Container, staff: PlatformStaff, club_id: uuid.UUID | None, path: str
) -> None:
    since = container.clock.now() - READ_AUDIT_WINDOW
    criteria = [
        AuditLog.action == "platform_admin_access",
        AuditLog.user_id == staff.user.id,
        AuditLog.created_at >= since,
        AuditLog.club_id == club_id if club_id is not None else AuditLog.club_id.is_(None),
    ]
    if any((entry.data or {}).get("path") == path for entry in session.scalars(sa.select(AuditLog).where(*criteria))):
        return
    audit.record(
        session,
        action="platform_admin_access",
        entity_type="club" if club_id is not None else "platform",
        entity_id=club_id,
        club_id=club_id,
        user_id=staff.user.id,
        data={"path": path, "role": staff.role.value},
    )
