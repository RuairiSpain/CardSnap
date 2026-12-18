"""Competitions and leaderboards (API.md §9)."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Query, Response

from app.api.deps import AdminDep, ContainerDep, ExportLimit, HeavyLimit, SessionDep, StaffDep, service
from app.api.schemas.platform import ShareCreate
from app.api.schemas.responses import CompetitionOut, Page, doc
from app.api.schemas.scans import CompetitionCreate, CompetitionPatch
from app.core.errors import AppError
from app.domain.enums import CompetitionPhase, CompetitionStatus, LeaderboardType
from app.services.competition_service import CompetitionService
from app.services.share_service import ShareService

router = APIRouter(tags=["competitions"])
Limit = Annotated[int, Query(ge=1, le=200)]
StatusFilter = Annotated[
    str | None,
    Query(description="open|closed|published (stored status) or current|upcoming|past (phase, club-local today)"),
]
Year = Annotated[int | None, Query(ge=2000, le=2100)]
Search = Annotated[str | None, Query(max_length=120)]


def parse_status_filter(value: str | None) -> tuple[CompetitionStatus | None, CompetitionPhase | None]:
    if not value:
        return None, None
    if value in {s.value for s in CompetitionStatus}:
        return CompetitionStatus(value), None
    if value in {p.value for p in CompetitionPhase}:
        return None, CompetitionPhase(value)
    raise AppError("validation_error", details={"errors": [{"loc": ["query", "status"], "type": "enum", "input": value}]})


def _dump_divisions(data: dict[str, Any]) -> dict[str, Any]:
    if data.get("divisions") is not None:
        data["divisions"] = [dict(d) for d in data["divisions"]]
    return data


@router.get("/competitions", responses=doc(Page[CompetitionOut]))
def list_competitions(
    ctx: StaffDep,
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
    page = service(CompetitionService, session, container, ctx).list(
        stored, date_from, date_to, limit, cursor, phase=phase, year=year, q=q
    )
    return {"items": page.items, "next_cursor": page.next_cursor}


@router.post("/competitions", status_code=201, responses=doc(CompetitionOut, 201))
def create_competition(body: CompetitionCreate, ctx: AdminDep, session: SessionDep, container: ContainerDep) -> dict[str, Any]:
    comps = service(CompetitionService, session, container, ctx)
    return comps.view(comps.create(_dump_divisions(body.model_dump())))


@router.get("/competitions/{competition_id}", responses=doc(CompetitionOut))
def get_competition(competition_id: uuid.UUID, ctx: StaffDep, session: SessionDep, container: ContainerDep) -> dict[str, Any]:
    comps = service(CompetitionService, session, container, ctx)
    return comps.view(comps.get(competition_id))


@router.patch("/competitions/{competition_id}", responses=doc(CompetitionOut))
def patch_competition(
    competition_id: uuid.UUID, body: CompetitionPatch, ctx: AdminDep, session: SessionDep, container: ContainerDep
) -> dict[str, Any]:
    comps = service(CompetitionService, session, container, ctx)
    return comps.view(comps.update(competition_id, _dump_divisions(body.changes())))


@router.delete("/competitions/{competition_id}", status_code=204)
def delete_competition(competition_id: uuid.UUID, ctx: AdminDep, session: SessionDep, container: ContainerDep) -> Response:
    service(CompetitionService, session, container, ctx).delete(competition_id)
    return Response(status_code=204)


@router.post("/competitions/{competition_id}/close")
def close_competition(competition_id: uuid.UUID, ctx: AdminDep, session: SessionDep, container: ContainerDep) -> dict[str, Any]:
    comps = service(CompetitionService, session, container, ctx)
    return comps.view(comps.close(competition_id))


@router.post("/competitions/{competition_id}/reopen")
def reopen_competition(competition_id: uuid.UUID, ctx: AdminDep, session: SessionDep, container: ContainerDep) -> dict[str, Any]:
    comps = service(CompetitionService, session, container, ctx)
    return comps.view(comps.reopen(competition_id))


@router.post("/competitions/{competition_id}/publish")
def publish_competition(competition_id: uuid.UUID, ctx: AdminDep, session: SessionDep, container: ContainerDep) -> dict[str, Any]:
    comps = service(CompetitionService, session, container, ctx)
    return comps.view(comps.publish(competition_id))


@router.get("/competitions/{competition_id}/leaderboard")
def leaderboard(
    competition_id: uuid.UUID,
    ctx: StaffDep,
    session: SessionDep,
    container: ContainerDep,
    division_id: uuid.UUID | None = None,
    type: LeaderboardType | None = None,  # noqa: A002 - public query parameter name (API.md §9.9)
) -> dict[str, Any]:
    return service(CompetitionService, session, container, ctx).leaderboard(competition_id, division_id, type)


@router.get("/competitions/{competition_id}/entries/{round_id}/scorecard")
def scorecard(competition_id: uuid.UUID, round_id: uuid.UUID, ctx: StaffDep, session: SessionDep, container: ContainerDep) -> dict[str, Any]:
    return service(CompetitionService, session, container, ctx).scorecard(competition_id, round_id)


@router.get("/competitions/{competition_id}/shares")
def list_shares(competition_id: uuid.UUID, ctx: AdminDep, session: SessionDep, container: ContainerDep) -> dict[str, Any]:
    return {"items": service(ShareService, session, container, ctx).list(competition_id)}


@router.post("/competitions/{competition_id}/shares", status_code=201, dependencies=[HeavyLimit])
def create_share(
    competition_id: uuid.UUID, body: ShareCreate, ctx: AdminDep, session: SessionDep, container: ContainerDep
) -> dict[str, Any]:
    return service(ShareService, session, container, ctx).create(competition_id, body.expires_at)


@router.delete("/competitions/{competition_id}/shares/{share_id}")
def revoke_share(
    competition_id: uuid.UUID, share_id: uuid.UUID, ctx: AdminDep, session: SessionDep, container: ContainerDep
) -> dict[str, Any]:
    return service(ShareService, session, container, ctx).revoke(competition_id, share_id)


@router.get("/competitions/{competition_id}/results.csv", dependencies=[ExportLimit])
def results_csv(
    competition_id: uuid.UUID,
    ctx: StaffDep,
    session: SessionDep,
    container: ContainerDep,
    division_id: uuid.UUID | None = None,
    type: LeaderboardType | None = None,  # noqa: A002 - public query parameter name
) -> Response:
    content = service(CompetitionService, session, container, ctx).results_csv(competition_id, division_id, type)
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="results-{competition_id}.csv"'},
    )
