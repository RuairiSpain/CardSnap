"""Scans (API.md §6). `/scans/counts` is registered before `/scans/{scan_id}`."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Header, Path, Query, Response
from fastapi.responses import JSONResponse

from app.api.deps import AdminDep, CaptureLimit, ContainerDep, HeavyLimit, SessionDep, StaffDep, service
from app.api.schemas.responses import Page, ScanSummaryOut, doc
from app.api.schemas.scans import ApproveRequest, CellsPatch, PlayerPatch, RejectRequest, ScanCreate, ScanPatch
from app.core.errors import AppError
from app.domain.enums import RejectReason, ScanStatus
from app.services.golfer_service import GolferService
from app.services.scan_service import ScanService

router = APIRouter(tags=["scans"])
Limit = Annotated[int, Query(ge=1, le=200)]


@router.post("/scans", status_code=201, dependencies=[CaptureLimit], responses=doc(ScanSummaryOut, 201))
def register_scan(
    body: ScanCreate,
    ctx: StaffDep,
    session: SessionDep,
    container: ContainerDep,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> JSONResponse:
    data = body.model_dump()
    if data.get("client_capture_id") is None and idempotency_key:
        try:
            data["client_capture_id"] = uuid.UUID(idempotency_key)
        except ValueError as exc:
            raise AppError("validation_error", details={"errors": [{"loc": ["header", "Idempotency-Key"], "type": "uuid_parsing"}]}) from exc
    scans = service(ScanService, session, container, ctx)
    scan, created = scans.register(data)
    return JSONResponse(status_code=201 if created else 200, content=scans.summary(scan))


@router.get("/scans", responses=doc(Page[ScanSummaryOut]))
def list_scans(
    ctx: StaffDep,
    session: SessionDep,
    container: ContainerDep,
    status: Annotated[list[ScanStatus] | None, Query()] = None,
    competition_id: uuid.UUID | None = None,
    course_id: uuid.UUID | None = None,
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
    q: Annotated[str | None, Query(max_length=120)] = None,
    limit: Limit = 50,
    cursor: str | None = None,
) -> dict[str, Any]:
    page = service(ScanService, session, container, ctx).list(
        statuses=status or [],
        competition_id=competition_id,
        course_id=course_id,
        date_from=date_from,
        date_to=date_to,
        q=q,
        limit=limit,
        cursor=cursor,
    )
    return {"items": page.items, "next_cursor": page.next_cursor}


@router.get("/scans/counts")
def scan_counts(ctx: StaffDep, session: SessionDep, container: ContainerDep) -> dict[str, int]:
    return service(ScanService, session, container, ctx).counts()


@router.get("/scans/{scan_id}")
def get_scan(scan_id: uuid.UUID, ctx: StaffDep, session: SessionDep, container: ContainerDep) -> dict[str, Any]:
    scans = service(ScanService, session, container, ctx)
    return scans.detail(scans.get(scan_id))


@router.patch("/scans/{scan_id}")
def patch_scan(scan_id: uuid.UUID, body: ScanPatch, ctx: StaffDep, session: SessionDep, container: ContainerDep) -> JSONResponse:
    scans = service(ScanService, session, container, ctx)
    scan, reprocessing = scans.update_meta(scan_id, body.changes())
    if reprocessing:
        return JSONResponse(status_code=202, content=scans.summary(scan))
    return JSONResponse(status_code=200, content=scans.detail(scan))


@router.delete("/scans/{scan_id}", status_code=204)
def delete_scan(scan_id: uuid.UUID, ctx: AdminDep, session: SessionDep, container: ContainerDep) -> Response:
    service(ScanService, session, container, ctx).delete(scan_id)
    return Response(status_code=204)


@router.patch("/scans/{scan_id}/cells")
def patch_cells(scan_id: uuid.UUID, body: CellsPatch, ctx: StaffDep, session: SessionDep, container: ContainerDep) -> dict[str, Any]:
    scans = service(ScanService, session, container, ctx)
    return scans.detail(scans.edit_cells(scan_id, [e.model_dump() for e in body.edits]))


@router.patch("/scans/{scan_id}/players/{position}")
def patch_player(
    scan_id: uuid.UUID,
    position: Annotated[int, Path(ge=1, le=4)],
    body: PlayerPatch,
    ctx: StaffDep,
    session: SessionDep,
    container: ContainerDep,
) -> dict[str, Any]:
    scans = service(ScanService, session, container, ctx)
    return scans.detail(scans.update_player(scan_id, position, body.changes()))


@router.post("/scans/{scan_id}/approve")
def approve(scan_id: uuid.UUID, body: ApproveRequest, ctx: StaffDep, session: SessionDep, container: ContainerDep) -> dict[str, Any]:
    scans = service(ScanService, session, container, ctx)
    scan, rounds = scans.approve(scan_id, {o.position: o.reason for o in body.overrides})
    golfers = service(GolferService, session, container, ctx)
    return {"scan": scans.detail(scan), "rounds": golfers.round_views(rounds)}


@router.post("/scans/{scan_id}/reject")
def reject(scan_id: uuid.UUID, body: RejectRequest, ctx: StaffDep, session: SessionDep, container: ContainerDep) -> dict[str, Any]:
    scans = service(ScanService, session, container, ctx)
    return scans.summary(scans.reject(scan_id, RejectReason(body.reason), body.note))


@router.post("/scans/{scan_id}/reprocess", status_code=202, dependencies=[HeavyLimit])
def reprocess(scan_id: uuid.UUID, ctx: StaffDep, session: SessionDep, container: ContainerDep) -> dict[str, Any]:
    scans = service(ScanService, session, container, ctx)
    return scans.summary(scans.reprocess(scan_id))


@router.post("/scans/{scan_id}/reopen")
def reopen(scan_id: uuid.UUID, ctx: StaffDep, session: SessionDep, container: ContainerDep) -> dict[str, Any]:
    scans = service(ScanService, session, container, ctx)
    return scans.detail(scans.reopen(scan_id))
