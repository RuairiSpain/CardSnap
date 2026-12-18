"""Read-only competition drill-down for platform staff (API.md §15.7): Club -> Competitions -> Leaderboard -> Scorecard.

Every request is audited (`platform_admin_access`, once per path, club and hour). The club is addressed in the path,
never via X-Club-Id, and services run as a STAFF-level actor of that club so no write path is reachable.
"""

from __future__ import annotations

import uuid
from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Query, Request
from sqlalchemy.orm import Session

from app.api.deps import ContainerDep, SessionDep
from app.api.platform_deps import PlatformStaff, PlatformStaffDep, audit_platform_read, route_path
from app.api.routers.competitions import Limit, Search, StatusFilter, Year, parse_status_filter
from app.core.container import Container
from app.core.errors import AppError
from app.db.repositories.platform import ClubRepository
from app.domain.enums import LeaderboardType, Role
from app.services.base import Actor
from app.services.competition_service import CompetitionService

router = APIRouter(prefix="/admin/clubs/{club_id}/competitions", tags=["platform"])


def _competitions(
    session: Session, container: Container, staff: PlatformStaff, club_id: uuid.UUID, request: Request
) -> CompetitionService:
    if ClubRepository(session).by_id(club_id) is None:
        raise AppError("club_not_found")
    audit_platform_read(session, container, staff, club_id, route_path(request))
    return CompetitionService(session, container, Actor(club_id=club_id, user_id=staff.user.id, role=Role.STAFF))


@router.get("")
def list_competitions(
    club_id: uuid.UUID,
    request: Request,
    staff: PlatformStaffDep,
    session: SessionDep,
    container: ContainerDep,
    status: StatusFilter = None,
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
    year: Year = None,
    q: Search = None,
    limit: Limit = 50,
    cursor: str | None = None,
) -> dict[str, Any]:
    stored, phase = parse_status_filter(status)
    comps = _competitions(session, container, staff, club_id, request)
    page = comps.list(stored, date_from, date_to, limit, cursor, phase=phase, year=year, q=q)
    return {"items": page.items, "next_cursor": page.next_cursor}


@router.get("/{competition_id}")
def get_competition(
    club_id: uuid.UUID, competition_id: uuid.UUID, request: Request, staff: PlatformStaffDep, session: SessionDep, container: ContainerDep
) -> dict[str, Any]:
    comps = _competitions(session, container, staff, club_id, request)
    return comps.view(comps.get(competition_id))


@router.get("/{competition_id}/leaderboard")
def leaderboard(
    club_id: uuid.UUID,
    competition_id: uuid.UUID,
    request: Request,
    staff: PlatformStaffDep,
    session: SessionDep,
    container: ContainerDep,
    division_id: uuid.UUID | None = None,
    type: LeaderboardType | None = None,  # noqa: A002 - public query parameter name
) -> dict[str, Any]:
    return _competitions(session, container, staff, club_id, request).leaderboard(competition_id, division_id, type)


@router.get("/{competition_id}/entries/{round_id}/scorecard")
def scorecard(
    club_id: uuid.UUID,
    competition_id: uuid.UUID,
    round_id: uuid.UUID,
    request: Request,
    staff: PlatformStaffDep,
    session: SessionDep,
    container: ContainerDep,
) -> dict[str, Any]:
    return _competitions(session, container, staff, club_id, request).scorecard(competition_id, round_id)
