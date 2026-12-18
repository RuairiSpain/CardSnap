"""Upload intents and the local SAS emulation (API.md §4)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query, Request, Response
from starlette.concurrency import run_in_threadpool

from app.adapters.blob_local import LocalBlobStore
from app.api.deps import CaptureLimit, ContainerDep, PublicLimit, SessionDep, StaffDep, service
from app.api.schemas.clubs import UploadCreate
from app.core.errors import AppError
from app.domain.enums import UploadPurpose
from app.services.upload_service import UploadService

router = APIRouter(tags=["uploads"])
local_blob_router = APIRouter(tags=["local-blob"], include_in_schema=False)


@router.post("/uploads", status_code=201, dependencies=[CaptureLimit])
def create_upload(body: UploadCreate, ctx: StaffDep, session: SessionDep, container: ContainerDep) -> dict[str, Any]:
    return service(UploadService, session, container, ctx).create(
        UploadPurpose(body.purpose), body.content_type, body.size_bytes, body.course_id
    )


def _local_store(container: Any) -> LocalBlobStore:
    blobs = container.blobs
    if not isinstance(blobs, LocalBlobStore):
        raise AppError("not_found", "Local blob emulation is disabled", {"resource": "route"})
    return blobs


@local_blob_router.put("/_local-blob/{blob_path:path}", status_code=201, dependencies=[PublicLimit])
async def put_local_blob(
    blob_path: str, request: Request, container: ContainerDep, sig: str = Query(""), exp: int = Query(0)
) -> Response:
    store = _local_store(container)
    if not store.verify(blob_path, "w", sig, exp):
        raise AppError("sas_invalid")
    data = await request.body()
    content_type = request.headers.get("content-type", "application/octet-stream")
    await run_in_threadpool(store.put_bytes, blob_path, data, content_type)
    return Response(status_code=201)


@local_blob_router.get("/_local-blob/{blob_path:path}", dependencies=[PublicLimit])
def get_local_blob(blob_path: str, container: ContainerDep, sig: str = Query(""), exp: int = Query(0)) -> Response:
    store = _local_store(container)
    if not store.verify(blob_path, "r", sig, exp):
        raise AppError("sas_invalid")
    found, _ = store.exists(blob_path)
    if not found:
        raise AppError("not_found", "Blob not found", {"resource": "blob"})
    return Response(content=store.get_bytes(blob_path), media_type=store.get_content_type(blob_path))
