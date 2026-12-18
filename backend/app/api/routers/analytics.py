"""Accuracy analytics and the audit log (API.md §10.8-10.9)."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Query

from app.api.deps import AdminDep, ContainerDep, SessionDep, service
from app.services import analytics_service
from app.services.admin_service import AuditQueryService

router = APIRouter(tags=["analytics"])


@router.get("/analytics/accuracy")
def accuracy(
    ctx: AdminDep,
    session: SessionDep,
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
) -> dict[str, Any]:
    return analytics_service.accuracy(session, ctx.club.id, date_from, date_to)


@router.get("/audit-log")
def audit_log(
    ctx: AdminDep,
    session: SessionDep,
    container: ContainerDep,
    entity_type: Annotated[str | None, Query(max_length=40)] = None,
    entity_id: uuid.UUID | None = None,
    user_id: uuid.UUID | None = None,
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    cursor: str | None = None,
) -> dict[str, Any]:
    page = service(AuditQueryService, session, container, ctx).list(
        entity_type=entity_type,
        entity_id=entity_id,
        user_id=user_id,
        date_from=date_from,
        date_to=date_to,
        limit=limit,
        cursor=cursor,
    )
    return {"items": page.items, "next_cursor": page.next_cursor}
