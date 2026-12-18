"""Platform administration (API.md §11) and the audit-log query (§10.9)."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.core import audit
from app.core.clock import ensure_utc, iso
from app.core.container import Container
from app.core.errors import AppError
from app.db.models import AuditLog, Club, User
from app.db.repositories.platform import ClubRepository, UserRepository
from app.domain.enums import PlanCode, SubscriptionStatus
from app.services.base import Actor, Service
from app.services.pagination import Page, decode_cursor, encode_cursor
from app.services.usage_service import UsageService
from app.services.views import audit_view, club_view


def _usage(session: Session, container: Container, club_id: uuid.UUID) -> UsageService:
    return UsageService(session, container, Actor.system(club_id))


def admin_clubs(session: Session, container: Container, q: str | None, limit: int, cursor: str | None) -> Page[dict[str, Any]]:
    clubs = ClubRepository(session)
    offset = decode_cursor(cursor)
    rows = clubs.search(q, offset, limit + 1)
    items = []
    for club in rows[:limit]:
        sub = clubs.subscription_of(club.id)
        items.append(
            {
                "id": str(club.id),
                "name": club.name,
                "country": club.country,
                # Same fallback as club_view: every club gets a trial subscription at creation.
                "plan_code": sub.plan_code.value if sub else "trial",
                "subscription_status": sub.status.value if sub else "trialing",
                "created_at": iso(club.created_at),
                "usage": _usage(session, container, club.id).summary().to_dict(),
                "members_count": clubs.members_count(club.id),
            }
        )
    return Page(items, encode_cursor(offset + limit) if len(rows) > limit else None)


def _club_or_404(session: Session, club_id: uuid.UUID) -> Club:
    club = ClubRepository(session).by_id(club_id)
    if club is None:
        raise AppError("club_not_found")
    return club


def admin_club(session: Session, container: Container, club_id: uuid.UUID) -> dict[str, Any]:
    club = _club_or_404(session, club_id)
    sub = ClubRepository(session).subscription_of(club.id)
    view = club_view(club, sub)
    view["usage"] = _usage(session, container, club.id).summary().to_dict()
    view["subscription"] = {
        "plan_code": sub.plan_code.value if sub else None,
        "interval": sub.interval.value if sub and sub.interval else None,
        "status": sub.status.value if sub else None,
        "trial_ends_at": ensure_utc(sub.trial_ends_at).isoformat().replace("+00:00", "Z") if sub and sub.trial_ends_at else None,
        "stripe_customer_id": sub.stripe_customer_id if sub else None,
        "stripe_subscription_id": sub.stripe_subscription_id if sub else None,
        "cancel_at_period_end": sub.cancel_at_period_end if sub else False,
    }
    return view


def extend_trial(session: Session, container: Container, admin: User, club_id: uuid.UUID, days: int) -> dict[str, Any]:
    club = _club_or_404(session, club_id)
    sub = ClubRepository(session).subscription_of(club.id)
    if sub is None or sub.plan_code is not PlanCode.TRIAL:
        raise AppError("not_on_trial")
    now = container.clock.now()
    base = max(ensure_utc(sub.trial_ends_at), now) if sub.trial_ends_at else now
    sub.trial_ends_at = base + timedelta(days=days)
    sub.status = SubscriptionStatus.TRIALING
    audit.record(
        session, action="trial.extended", entity_type="subscription", entity_id=sub.id, club_id=club.id, user_id=admin.id,
        data={"days": days},
    )
    session.flush()
    return club_view(club, sub)


def grant_cards(session: Session, container: Container, admin: User, club_id: uuid.UUID, cards: int, reason: str) -> dict[str, Any]:
    _club_or_404(session, club_id)
    service = UsageService(session, container, Actor(club_id=club_id, user_id=admin.id))
    return service.grant(cards, reason).to_dict()


class AuditQueryService(Service):
    def list(
        self,
        *,
        entity_type: str | None,
        entity_id: uuid.UUID | None,
        user_id: uuid.UUID | None,
        date_from: date | None,
        date_to: date | None,
        limit: int,
        cursor: str | None,
    ) -> Page[dict[str, Any]]:
        stmt = sa.select(AuditLog).where(AuditLog.club_id == self.club_id)
        if entity_type:
            stmt = stmt.where(AuditLog.entity_type == entity_type)
        if entity_id:
            stmt = stmt.where(AuditLog.entity_id == entity_id)
        if user_id:
            stmt = stmt.where(AuditLog.user_id == user_id)
        if date_from:
            stmt = stmt.where(AuditLog.created_at >= datetime.combine(date_from, time.min, UTC))
        if date_to:
            stmt = stmt.where(AuditLog.created_at < datetime.combine(date_to + timedelta(days=1), time.min, UTC))
        offset = decode_cursor(cursor)
        rows = list(self.session.scalars(stmt.order_by(AuditLog.created_at.desc(), AuditLog.id).offset(offset).limit(limit + 1)))
        users = UserRepository(self.session).by_ids([r.user_id for r in rows if r.user_id])
        items = [audit_view(r, users[r.user_id].email if r.user_id in users else None) for r in rows[:limit]]
        return Page(items, encode_cursor(offset + limit) if len(rows) > limit else None)
