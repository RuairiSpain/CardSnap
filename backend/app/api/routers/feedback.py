"""Club feedback (API.md §16) and the platform feedback inbox (API.md §16.3-16.4)."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Query, Request

from app.api.deps import ContainerDep, FeedbackLimit, PlatformDep, SessionDep, StaffDep, service
from app.api.platform_deps import PlatformStaffDep, audit_platform_read, route_path
from app.api.schemas.platform import FeedbackCreate, FeedbackPatch
from app.core.errors import AppError
from app.domain import regions
from app.domain.enums import FeedbackCategory, FeedbackStatus
from app.services import feedback_service
from app.services.feedback_service import FeedbackService

router = APIRouter(tags=["feedback"])
Limit = Annotated[int, Query(ge=1, le=200)]


@router.post("/feedback", status_code=201, dependencies=[FeedbackLimit])
def create_feedback(body: FeedbackCreate, ctx: StaffDep, session: SessionDep, container: ContainerDep) -> dict[str, Any]:
    return service(FeedbackService, session, container, ctx).create(body.model_dump())


@router.get("/feedback")
def list_feedback(
    ctx: StaffDep, session: SessionDep, container: ContainerDep, limit: Limit = 50, cursor: str | None = None
) -> dict[str, Any]:
    return service(FeedbackService, session, container, ctx).list(limit, cursor)


@router.get("/admin/feedback", tags=["platform"])
def admin_feedback(
    request: Request,
    staff: PlatformStaffDep,
    session: SessionDep,
    container: ContainerDep,
    region: str | None = None,
    country: Annotated[str | None, Query(min_length=2, max_length=2)] = None,
    club_id: uuid.UUID | None = None,
    rating: Annotated[int | None, Query(ge=1, le=5)] = None,
    category: FeedbackCategory | None = None,
    status: FeedbackStatus | None = None,
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
    limit: Limit = 50,
    cursor: str | None = None,
) -> dict[str, Any]:
    parsed = regions.parse_region(region) if region else None
    if region and parsed is None:
        raise AppError("validation_error", details={"errors": [{"loc": ["query", "region"], "type": "enum", "input": region}]})
    # Cross-tenant read of club users' comments: audited like the other platform reads (once per path and hour). The
    # entry is platform-level: an unknown club_id filter must not become a dangling audit foreign key.
    audit_platform_read(session, container, staff, None, route_path(request))
    page = feedback_service.admin_list(
        session,
        region=parsed,
        country=country,
        club_id=club_id,
        rating=rating,
        category=category,
        status=status,
        date_from=date_from,
        date_to=date_to,
        limit=limit,
        cursor=cursor,
    )
    return {"items": page.items, "next_cursor": page.next_cursor}


@router.patch("/admin/feedback/{feedback_id}", tags=["platform"])
def triage_feedback(feedback_id: uuid.UUID, body: FeedbackPatch, admin: PlatformDep, session: SessionDep) -> dict[str, Any]:
    return feedback_service.admin_patch(session, admin.user.id, feedback_id, body.changes())
