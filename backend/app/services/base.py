"""Shared service plumbing: the acting user, tenant repositories, audit and clock."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, TypeVar

from sqlalchemy.orm import Session

from app.core import audit
from app.core.container import Container
from app.db.base import Base
from app.db.repositories.base import TenantRepository
from app.domain.enums import Role
from app.services import outbox
from app.services.ports import ScanJob, WebhookJob

M = TypeVar("M", bound=Base)
S = TypeVar("S", bound="Service")


@dataclass(frozen=True)
class Actor:
    """Who performs an action in which club; `user_id` is None for system actions (worker, timers)."""

    club_id: uuid.UUID
    user_id: uuid.UUID | None
    role: Role = Role.OWNER
    ip: str | None = None

    @classmethod
    def system(cls, club_id: uuid.UUID) -> Actor:
        return cls(club_id=club_id, user_id=None, role=Role.OWNER)


class Service:
    def __init__(self, session: Session, container: Container, actor: Actor) -> None:
        self.session = session
        self.container = container
        self.actor = actor
        self.settings = container.settings

    @property
    def club_id(self) -> uuid.UUID:
        return self.actor.club_id

    def now(self) -> datetime:
        return self.container.clock.now()

    def repo(self, model: type[M]) -> TenantRepository[M]:
        return TenantRepository(self.session, self.actor.club_id, model)

    def audit(self, action: str, entity_type: str, entity_id: uuid.UUID | None, data: dict[str, Any] | None = None) -> None:
        audit.record(
            self.session,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            club_id=self.actor.club_id,
            user_id=self.actor.user_id,
            data=data,
            ip=self.actor.ip,
        )

    def enqueue_scan(self, scan_id: uuid.UUID, reason: str) -> None:
        now = self.now()
        outbox.add_scan_job(self.session, ScanJob.make(scan_id, self.club_id, reason, now), now)

    def enqueue_webhook(self, delivery_id: uuid.UUID, delay: timedelta | None = None) -> None:
        outbox.add_webhook_job(
            self.session,
            WebhookJob(str(delivery_id), str(self.club_id)),
            delay,
            self.now(),
        )

    def other(self, cls: type[S]) -> S:
        """Another service sharing this unit of work and actor."""
        return cls(self.session, self.container, self.actor)

