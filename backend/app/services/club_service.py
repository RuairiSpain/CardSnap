"""Clubs, the current user and the dashboard (API.md §2)."""

from __future__ import annotations

import re
import unicodedata
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from app.core import audit
from app.core.container import Container
from app.db.models import Club, Competition, Membership, Scan, Subscription, User
from app.db.repositories.platform import ClubRepository
from app.domain import pricing
from app.domain.enums import (
    CompetitionStatus,
    Locale,
    PlanCode,
    Role,
    ScanStatus,
    SubscriptionStatus,
    Units,
)
from app.services.base import Service
from app.services.usage_service import UsageService

_ALL_TIME = (ScanStatus.NEEDS_REVIEW, ScanStatus.PROCESSING, ScanStatus.UPLOADED, ScanStatus.FAILED)


def slugify(name: str) -> str:
    folded = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", folded.lower()).strip("-")
    return slug[:70] or "club"


def unique_slug(clubs: ClubRepository, name: str) -> str:
    base = slugify(name)
    slug = base
    n = 2
    while clubs.slug_exists(slug):
        slug = f"{base}-{n}"
        n += 1
    return slug


def create_club(session: Session, container: Container, user: User, data: dict[str, Any]) -> tuple[Club, Subscription]:
    """POST /clubs: the creator becomes owner; the club starts on the trial plan."""
    now = container.clock.now()
    clubs = ClubRepository(session)
    club = Club(
        id=uuid.uuid4(),
        name=data["name"],
        slug=unique_slug(clubs, data["name"]),
        country=data["country"].upper(),
        timezone=data["timezone"],
        default_locale=Locale(data.get("default_locale") or Locale.EN),
        units=Units(data.get("units") or Units.YARDS),
    )
    session.add(club)
    session.flush()
    session.add(Membership(club_id=club.id, user_id=user.id, role=Role.OWNER))
    trial = pricing.PLANS[PlanCode.TRIAL]
    sub = Subscription(
        club_id=club.id,
        plan_code=PlanCode.TRIAL,
        status=SubscriptionStatus.TRIALING,
        trial_started_at=now,
        trial_ends_at=pricing.trial_end(now, trial),
        cancel_at_period_end=False,
    )
    session.add(sub)
    audit.record(
        session,
        action="club.created",
        entity_type="club",
        entity_id=club.id,
        club_id=club.id,
        user_id=user.id,
        data={"name": club.name},
    )
    session.flush()
    return club, sub


class ClubService(Service):
    def club(self) -> Club:
        return self.other(UsageService).club()

    def subscription(self) -> Subscription:
        return self.other(UsageService).subscription()

    def update(self, data: dict[str, Any]) -> Club:
        club = self.club()
        changes: dict[str, Any] = {}
        for key in ("name", "country", "timezone"):
            if key in data:
                value = data[key].upper() if key == "country" else data[key]
                changes[key] = value
                setattr(club, key, value)
        for key, value in (data.get("settings") or {}).items():
            changes[key] = value
            setattr(club, key, value)
        self.audit("club.updated", "club", club.id, {k: getattr(v, "value", v) for k, v in changes.items()})
        self.session.flush()
        return club

    def dashboard(self) -> dict[str, Any]:
        from app.services.competition_service import CompetitionService
        from app.services.scan_service import ScanService

        now = self.now()
        month_start = datetime(now.year, now.month, 1, tzinfo=UTC)
        scans = self.repo(Scan)
        monthly = scans.group_count(Scan.status, Scan.created_at >= month_start)
        all_time = scans.group_count(Scan.status, Scan.status.in_(_ALL_TIME))
        counts = {s.value: (all_time if s in _ALL_TIME else monthly).get(s, 0) for s in ScanStatus}
        scan_service = self.other(ScanService)
        recent = scans.list(order_by=[Scan.created_at.desc(), Scan.id.desc()])[:10]
        open_comps = self.repo(Competition).list(
            Competition.status == CompetitionStatus.OPEN, order_by=[Competition.played_on.desc(), Competition.id]
        )
        competitions = self.other(CompetitionService)
        return {
            "usage": self.other(UsageService).summary().to_dict(),
            "scan_counts": counts,
            "recent_scans": scan_service.summaries(recent),
            "open_competitions": [competitions.summary_view(c) for c in open_comps],
        }
