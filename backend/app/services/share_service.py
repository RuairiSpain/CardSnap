"""Public read-only share links for published leaderboards (SPEC §3.14, API.md §17, ADR-0029).

The link carries a 256-bit random token; only its SHA-256 is stored, so a database leak does not reveal live links
and a token can be shown exactly once (at creation). Links are revocable, may expire, and stop working as soon as the
competition is no longer published or the club is deleted. The public payload has names and scores only: no golfer
ids, membership numbers, handicap indexes or scan references.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid
from datetime import datetime, timedelta
from typing import Any

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.core.clock import ensure_utc, iso
from app.core.container import Container
from app.core.errors import AppError, not_found
from app.db.models import Club, Competition, LeaderboardShare
from app.domain.enums import CompetitionStatus, LeaderboardType
from app.services.base import Actor, Service
from app.services.competition_service import CompetitionService

TOKEN_BYTES = 32
# Links may expire; an expiry further out than this is refused (use "no expiry" + revoke instead).
MAX_EXPIRY = timedelta(days=366)
PUBLIC_ROW_FIELDS = (
    "position",
    "position_label",
    "tied",
    "display_name",
    "division_id",
    "status",
    "gross",
    "net",
    "points",
    "par_bogey",
    "thru",
    "to_par",
    "in_progress",
)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def share_view(share: LeaderboardShare, now: datetime) -> dict[str, Any]:
    return {
        "id": str(share.id),
        "competition_id": str(share.competition_id),
        "created_at": iso(share.created_at),
        "expires_at": iso(share.expires_at),
        "revoked_at": iso(share.revoked_at),
        "last_viewed_at": iso(share.last_viewed_at),
        "view_count": share.view_count,
        "active": _active(share, now),
    }


def _active(share: LeaderboardShare, now: datetime) -> bool:
    if share.revoked_at is not None:
        return False
    return share.expires_at is None or ensure_utc(share.expires_at) > now


class ShareService(Service):
    def _competition(self, competition_id: uuid.UUID) -> Competition:
        return self.repo(Competition).require(competition_id, "competition")

    def create(self, competition_id: uuid.UUID, expires_at: datetime | None) -> dict[str, Any]:
        comp = self._competition(competition_id)
        if comp.status is not CompetitionStatus.PUBLISHED:
            raise AppError("conflict", "Only published leaderboards can be shared", {"status": comp.status.value})
        if expires_at is not None and not self.now() < ensure_utc(expires_at) <= self.now() + MAX_EXPIRY:
            raise AppError(
                "validation_error",
                f"expires_at must be in the future and at most {MAX_EXPIRY.days} days ahead",
                {"errors": [{"loc": ["body", "expires_at"], "type": "value_error"}]},
            )
        token = secrets.token_urlsafe(TOKEN_BYTES)
        share = self.repo(LeaderboardShare).add(
            LeaderboardShare(
                id=uuid.uuid4(),
                competition_id=comp.id,
                token_hash=hash_token(token),
                created_by_user_id=self.actor.user_id,
                expires_at=ensure_utc(expires_at) if expires_at else None,
                view_count=0,
            )
        )
        self.session.flush()
        self.audit("leaderboard_share.created", "leaderboard_share", share.id, {"competition_id": str(comp.id)})
        # The token is returned once; afterwards only its hash exists.
        return {**share_view(share, self.now()), "token": token, "url": f"{self.settings.app_base_url}/p/leaderboards/{token}"}

    def list(self, competition_id: uuid.UUID) -> list[dict[str, Any]]:
        comp = self._competition(competition_id)
        shares = self.repo(LeaderboardShare).list(
            LeaderboardShare.competition_id == comp.id, order_by=[LeaderboardShare.created_at.desc(), LeaderboardShare.id]
        )
        return [share_view(s, self.now()) for s in shares]

    def revoke(self, competition_id: uuid.UUID, share_id: uuid.UUID) -> dict[str, Any]:
        comp = self._competition(competition_id)
        share = self.repo(LeaderboardShare).first(LeaderboardShare.id == share_id, LeaderboardShare.competition_id == comp.id)
        if share is None:
            raise not_found("share")
        if share.revoked_at is None:
            share.revoked_at = self.now()
            self.session.flush()
            self.audit("leaderboard_share.revoked", "leaderboard_share", share.id, {"competition_id": str(comp.id)})
        return share_view(share, self.now())


def public_leaderboard(
    session: Session, container: Container, token: str, kind: LeaderboardType | None, division_id: uuid.UUID | None
) -> dict[str, Any]:
    """Resolve a share token; every failure is the same 404 so tokens cannot be probed."""
    now = container.clock.now()
    digest = hash_token(token)
    stmt = sa.select(LeaderboardShare).where(LeaderboardShare.token_hash == digest)
    share = session.scalars(stmt).first() if token else None
    # The indexed lookup is on a SHA-256 of a 256-bit secret (nothing to learn from its timing); the constant-time
    # re-check guards against a collation-insensitive database comparison.
    if share is None or not hmac.compare_digest(share.token_hash, digest) or not _active(share, now):
        raise not_found("leaderboard")
    club = session.get(Club, share.club_id)
    comp = session.get(Competition, share.competition_id)
    if club is None or club.deleted_at is not None or comp is None or comp.status is not CompetitionStatus.PUBLISHED:
        raise not_found("leaderboard")
    competitions = CompetitionService(session, container, Actor.system(club.id))
    board = competitions.leaderboard(comp.id, division_id, kind)
    # Atomic increment: concurrent viewers must not lose counts (no read-modify-write on the ORM object).
    session.execute(
        sa.update(LeaderboardShare)
        .where(LeaderboardShare.id == share.id)
        .values(view_count=LeaderboardShare.view_count + 1, last_viewed_at=now)
        .execution_options(synchronize_session=False)
    )
    return {
        "club": {"name": club.name},
        "competition": {
            "name": comp.name,
            "played_on": comp.played_on.isoformat(),
            "format": comp.format.value,
            "holes": comp.holes,
            "default_type": board["default_type"],
        },
        "divisions": [{"id": str(d.id), "name": d.name} for d in competitions.divisions(comp)],
        "type": board["type"],
        "division_id": board["division_id"],
        "generated_at": board["generated_at"],
        "rows": [{k: row[k] for k in PUBLIC_ROW_FIELDS} for row in board["rows"]],
    }
