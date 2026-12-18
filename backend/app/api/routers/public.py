"""Unauthenticated, read-only routes under /public (API.md §17). Each one is listed in app.api.public_routes."""

from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Path, Response

from app.api.deps import ContainerDep, PublicLimit, SessionDep
from app.domain.enums import LeaderboardType
from app.services import share_service

router = APIRouter(prefix="/public", tags=["public"])
Token = Annotated[str, Path(min_length=20, max_length=128, pattern=r"^[A-Za-z0-9_-]+$")]


@router.get("/leaderboards/{token}", dependencies=[PublicLimit])
def public_leaderboard(
    token: Token,
    response: Response,
    session: SessionDep,
    container: ContainerDep,
    type: LeaderboardType | None = None,  # noqa: A002 - public query parameter name
    division_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Robots-Tag"] = "noindex, nofollow"
    response.headers["Referrer-Policy"] = "no-referrer"
    return share_service.public_leaderboard(session, container, token, type, division_id)
