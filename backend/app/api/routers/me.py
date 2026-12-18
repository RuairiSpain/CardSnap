"""Me, clubs, current club and dashboard (API.md §2)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from app.api.deps import AdminDep, ClubCreateLimit, ContainerDep, CurrentUser, CurrentUserDep, SessionDep, StaffDep, service
from app.api.platform_deps import platform_role
from app.api.schemas.clubs import ClubCreate, ClubPatch, MePatch
from app.api.schemas.responses import ClubOut, ClubSummaryOut, Items, MeOut, doc
from app.db.repositories.platform import ClubRepository
from app.services.club_service import ClubService, create_club
from app.services.views import club_summary_view, club_view, me_view

router = APIRouter(tags=["me"])


def _role(current: CurrentUser) -> str | None:
    role = platform_role(current.user, current.is_platform_admin)
    return role.value if role else None


@router.get("/me", responses=doc(MeOut))
def get_me(current: CurrentUserDep, session: SessionDep) -> dict[str, Any]:
    return me_view(current.user, ClubRepository(session).memberships_of(current.user.id), current.is_platform_admin, _role(current))


@router.patch("/me", responses=doc(MeOut))
def patch_me(body: MePatch, current: CurrentUserDep, session: SessionDep) -> dict[str, Any]:
    changes = body.changes()
    if changes.get("display_name"):
        current.user.display_name = changes["display_name"]
    if "locale" in changes:
        current.user.locale = changes["locale"]
    session.flush()
    return me_view(current.user, ClubRepository(session).memberships_of(current.user.id), current.is_platform_admin, _role(current))


@router.post("/clubs", status_code=201, dependencies=[ClubCreateLimit], responses=doc(ClubOut, 201))
def post_club(body: ClubCreate, current: CurrentUserDep, session: SessionDep, container: ContainerDep) -> dict[str, Any]:
    club, sub = create_club(session, container, current.user, body.model_dump())
    return club_view(club, sub)


@router.get("/clubs", responses=doc(Items[ClubSummaryOut]))
def list_clubs(current: CurrentUserDep, session: SessionDep) -> dict[str, Any]:
    rows = ClubRepository(session).memberships_of(current.user.id)
    return {"items": [club_summary_view(m, c, s) for m, c, s in rows]}


@router.get("/club", responses=doc(ClubOut))
def get_club(ctx: StaffDep, session: SessionDep, container: ContainerDep) -> dict[str, Any]:
    clubs = service(ClubService, session, container, ctx)
    return club_view(clubs.club(), clubs.subscription())


@router.patch("/club", responses=doc(ClubOut))
def patch_club(body: ClubPatch, ctx: AdminDep, session: SessionDep, container: ContainerDep) -> dict[str, Any]:
    clubs = service(ClubService, session, container, ctx)
    changes = body.changes()
    data = {k: v for k, v in changes.items() if k != "settings" and v is not None}
    if body.settings is not None:
        settings = body.settings.changes()
        nullable = {"monthly_card_cap"}
        data["settings"] = {k: v for k, v in settings.items() if v is not None or k in nullable}
    club = clubs.update(data)
    return club_view(club, clubs.subscription())


@router.get("/dashboard")
def dashboard(ctx: StaffDep, session: SessionDep, container: ContainerDep) -> dict[str, Any]:
    return service(ClubService, session, container, ctx).dashboard()
