"""Platform administration (API.md §11)."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse

from app.api.deps import ContainerDep, PlatformDep, SessionDep
from app.api.schemas.scans import ExtendTrial, GrantCards
from app.services import admin_service, analytics_service

router = APIRouter(prefix="/admin", tags=["platform"])


@router.get("/clubs")
def clubs(
    _admin: PlatformDep,
    session: SessionDep,
    container: ContainerDep,
    q: Annotated[str | None, Query(max_length=120)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    cursor: str | None = None,
) -> dict[str, Any]:
    page = admin_service.admin_clubs(session, container, q, limit, cursor)
    return {"items": page.items, "next_cursor": page.next_cursor}


@router.get("/clubs/{club_id}")
def club(club_id: uuid.UUID, _admin: PlatformDep, session: SessionDep, container: ContainerDep) -> dict[str, Any]:
    return admin_service.admin_club(session, container, club_id)


@router.post("/clubs/{club_id}/extend-trial")
def extend_trial(club_id: uuid.UUID, body: ExtendTrial, admin: PlatformDep, session: SessionDep, container: ContainerDep) -> dict[str, Any]:
    return admin_service.extend_trial(session, container, admin.user, club_id, body.days)


@router.post("/clubs/{club_id}/grant-cards")
def grant_cards(club_id: uuid.UUID, body: GrantCards, admin: PlatformDep, session: SessionDep, container: ContainerDep) -> dict[str, Any]:
    return admin_service.grant_cards(session, container, admin.user, club_id, body.cards, body.reason)


@router.get("/accuracy")
def accuracy(
    _admin: PlatformDep,
    session: SessionDep,
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
) -> dict[str, Any]:
    return analytics_service.accuracy(session, None, date_from, date_to)


@router.get("/evaluation-dataset")
def evaluation_dataset(
    _admin: PlatformDep,
    session: SessionDep,
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
) -> StreamingResponse:
    lines = list(analytics_service.evaluation_dataset(session, date_from, date_to))
    return StreamingResponse(iter(lines), media_type="application/x-ndjson")
