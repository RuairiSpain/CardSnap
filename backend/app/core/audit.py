"""Audit log writer with the closed list of actions (DATA_MODEL §7).

Append-only (ADR-0025): `install_append_only_guard` makes the ORM refuse to update or delete `AuditLog` rows, and the
runtime database user is denied DELETE on `audit_log` (infra/scripts/sql-grant-mi.sql). The single sanctioned
change is the GDPR redaction of a golfer's entries (`GolferService.erase`, a bulk UPDATE of `data` only).
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import event
from sqlalchemy.orm import Session, sessionmaker

from app.db.models import AuditLog

AUDIT_ACTIONS: frozenset[str] = frozenset(
    {
        "club.created",
        "club.updated",
        "member.role_changed",
        "member.removed",
        "invite.created",
        "invite.revoked",
        "invite.accepted",
        "course.created",
        "course.updated",
        "tee.created",
        "tee.updated",
        "tee.deleted",
        "template.created",
        "template.updated",
        "template.activated",
        "template.deleted",
        "scan.registered",
        "scan.auto_approved",
        "scan.approved",
        "scan.rejected",
        "scan.reopened",
        "scan.reprocessed",
        "scan.deleted",
        "scan.cells_edited",
        "scan.player_updated",
        "golfer.created",
        "golfer.updated",
        "golfer.erased",
        "golfer.exported",
        "golfer.imported",
        "competition.created",
        "competition.updated",
        "competition.closed",
        "competition.published",
        "competition.deleted",
        "subscription.changed",
        "webhook.created",
        "webhook.updated",
        "webhook.deleted",
        "platform_admin_access",
        "trial.extended",
        "cards.granted",
        # Feedback and leaderboard sharing (ADR-0027..0029).
        "feedback.created",
        "feedback.triaged",
        "leaderboard_share.created",
        "leaderboard_share.revoked",
        # Security events (ADR-0025): authorisation failures (club access, role, platform admin).
        "security.access_denied",
    }
)
_SECRET_MARKERS = ("secret", "token", "password", "key", "authorization", "signature")


class AuditLogImmutableError(RuntimeError):
    """Raised when code tries to modify or delete an audit entry through the ORM."""


def _guard(session: Session, flush_context: Any, instances: Any) -> None:
    for obj in list(session.dirty) + list(session.deleted):
        if isinstance(obj, AuditLog) and (obj in session.deleted or session.is_modified(obj)):
            raise AuditLogImmutableError("audit_log is append-only")


def install_append_only_guard(factory: sessionmaker[Session]) -> None:
    if not event.contains(factory, "before_flush", _guard):
        event.listen(factory, "before_flush", _guard)


def _scrub(data: dict[str, Any]) -> dict[str, Any]:
    clean: dict[str, Any] = {}
    for key, value in data.items():
        if any(marker in key.lower() for marker in _SECRET_MARKERS):
            continue
        clean[key] = _scrub(value) if isinstance(value, dict) else value
    return clean


def record(
    session: Session,
    *,
    action: str,
    entity_type: str,
    entity_id: uuid.UUID | None,
    club_id: uuid.UUID | None,
    user_id: uuid.UUID | None,
    data: dict[str, Any] | None = None,
    ip: str | None = None,
) -> AuditLog:
    if action not in AUDIT_ACTIONS:
        raise ValueError(f"unknown audit action: {action}")
    entry = AuditLog(
        club_id=club_id,
        user_id=user_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        data=_scrub(data or {}),
        ip=ip,
    )
    session.add(entry)
    return entry
