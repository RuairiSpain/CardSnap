"""Golfers (API.md §7). `/golfers/match` and `/golfers/import` are registered before `/golfers/{golfer_id}`."""

from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, File, Query, Response, UploadFile
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from app.api.deps import AdminDep, ContainerDep, HeavyLimit, SessionDep, StaffDep, service
from app.api.schemas.responses import GolferOut, Page, RoundOut, doc
from app.api.schemas.scans import AliasCreate, EraseRequest, GolferCreate, GolferPatch, HistoryCreate
from app.services.golfer_service import IMPORT_MAX_BYTES, GolferService
from app.services.views import alias_view, golfer_view, history_view

router = APIRouter(tags=["golfers"])
Limit = Annotated[int, Query(ge=1, le=200)]


@router.get("/golfers", responses=doc(Page[GolferOut]))
def list_golfers(
    ctx: StaffDep,
    session: SessionDep,
    container: ContainerDep,
    q: Annotated[str | None, Query(max_length=120)] = None,
    active: bool | None = True,
    limit: Limit = 50,
    cursor: str | None = None,
) -> dict[str, Any]:
    page = service(GolferService, session, container, ctx).list(q, active, limit, cursor)
    return {"items": [golfer_view(g) for g in page.items], "next_cursor": page.next_cursor}


@router.post("/golfers", status_code=201, responses=doc(GolferOut, 201))
def create_golfer(body: GolferCreate, ctx: StaffDep, session: SessionDep, container: ContainerDep) -> dict[str, Any]:
    golfers = service(GolferService, session, container, ctx)
    return golfers.view(golfers.create(body.model_dump()))


@router.get("/golfers/match")
def match_golfers(
    ctx: StaffDep,
    session: SessionDep,
    container: ContainerDep,
    name: Annotated[str, Query(min_length=1, max_length=120)],
    limit: Annotated[int, Query(ge=1, le=20)] = 5,
) -> dict[str, Any]:
    return {"items": service(GolferService, session, container, ctx).match(name, limit)}


@router.post("/golfers/import", dependencies=[HeavyLimit])
async def import_golfers(ctx: AdminDep, session: SessionDep, container: ContainerDep, file: UploadFile = File(...)) -> dict[str, Any]:
    content = await file.read(IMPORT_MAX_BYTES + 1)
    golfers = service(GolferService, session, container, ctx)
    result: dict[str, Any] = await run_in_threadpool(golfers.import_csv, content)
    return result


@router.get("/golfers/{golfer_id}", responses=doc(GolferOut))
def get_golfer(golfer_id: uuid.UUID, ctx: StaffDep, session: SessionDep, container: ContainerDep) -> dict[str, Any]:
    golfers = service(GolferService, session, container, ctx)
    return golfers.view(golfers.get(golfer_id))


@router.patch("/golfers/{golfer_id}", responses=doc(GolferOut))
def patch_golfer(golfer_id: uuid.UUID, body: GolferPatch, ctx: AdminDep, session: SessionDep, container: ContainerDep) -> dict[str, Any]:
    golfers = service(GolferService, session, container, ctx)
    return golfers.view(golfers.update(golfer_id, body.changes()))


@router.post("/golfers/{golfer_id}/aliases", status_code=201)
def add_alias(golfer_id: uuid.UUID, body: AliasCreate, ctx: StaffDep, session: SessionDep, container: ContainerDep) -> dict[str, Any]:
    return alias_view(service(GolferService, session, container, ctx).add_alias(golfer_id, body.alias))


@router.delete("/golfers/{golfer_id}/aliases/{alias_id}", status_code=204)
def delete_alias(golfer_id: uuid.UUID, alias_id: uuid.UUID, ctx: AdminDep, session: SessionDep, container: ContainerDep) -> Response:
    service(GolferService, session, container, ctx).delete_alias(golfer_id, alias_id)
    return Response(status_code=204)


@router.get("/golfers/{golfer_id}/handicap-history")
def get_history(golfer_id: uuid.UUID, ctx: StaffDep, session: SessionDep, container: ContainerDep) -> dict[str, Any]:
    return {"items": service(GolferService, session, container, ctx).history(golfer_id)}


@router.post("/golfers/{golfer_id}/handicap-history", status_code=201)
def add_history(golfer_id: uuid.UUID, body: HistoryCreate, ctx: AdminDep, session: SessionDep, container: ContainerDep) -> dict[str, Any]:
    golfers = service(GolferService, session, container, ctx)
    golfer = golfers.get(golfer_id)
    entry = golfers.add_history(golfer, body.handicap_index, body.effective_date, body.note)
    golfers.audit("golfer.updated", "golfer", golfer.id, {"handicap_index": str(body.handicap_index)})
    return history_view(entry)


@router.get("/golfers/{golfer_id}/rounds", responses=doc(Page[RoundOut]))
def golfer_rounds(
    golfer_id: uuid.UUID, ctx: StaffDep, session: SessionDep, container: ContainerDep, limit: Limit = 50, cursor: str | None = None
) -> dict[str, Any]:
    page = service(GolferService, session, container, ctx).rounds(golfer_id, limit, cursor)
    return {"items": page.items, "next_cursor": page.next_cursor}


@router.get("/golfers/{golfer_id}/export")
def export_golfer(golfer_id: uuid.UUID, ctx: AdminDep, session: SessionDep, container: ContainerDep) -> JSONResponse:
    data = service(GolferService, session, container, ctx).export(golfer_id)
    return JSONResponse(content=data, headers={"Content-Disposition": f'attachment; filename="golfer-{golfer_id}.json"'})


@router.post("/golfers/{golfer_id}/erase", responses=doc(GolferOut))
def erase_golfer(golfer_id: uuid.UUID, body: EraseRequest, ctx: AdminDep, session: SessionDep, container: ContainerDep) -> dict[str, Any]:
    golfers = service(GolferService, session, container, ctx)
    return golfers.view(golfers.erase(golfer_id))
