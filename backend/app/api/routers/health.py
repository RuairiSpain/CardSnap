"""Health and meta (API.md §1)."""

from __future__ import annotations

from typing import Any

import sqlalchemy as sa
from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.api.deps import ContainerDep, PublicLimit
from app.api.schemas.responses import Items, PlanOut, doc
from app.domain.pricing import PLANS

router = APIRouter(tags=["health"])


@router.get("/health")
def health(container: ContainerDep) -> dict[str, str]:
    s = container.settings
    return {"status": "ok", "version": s.app_version, "commit": s.app_commit}


@router.get("/health/ready", dependencies=[PublicLimit])
def ready(container: ContainerDep) -> JSONResponse:
    checks = {"database": "ok", "storage": "ok"}
    try:
        with container.engine.connect() as conn:
            conn.execute(sa.text("SELECT 1"))
    except Exception:  # noqa: BLE001 - any failure means not ready
        checks["database"] = "fail"
    try:
        container.blobs.exists(f"{container.settings.blob_container_scans}/.ready-probe")
    except Exception:  # noqa: BLE001
        checks["storage"] = "fail"
    ok = all(v == "ok" for v in checks.values())
    return JSONResponse(status_code=200 if ok else 503, content={"status": "ok" if ok else "fail", "checks": checks})


@router.get("/meta/plans", dependencies=[PublicLimit], responses=doc(Items[PlanOut]))
def plans() -> dict[str, Any]:
    return {"items": [plan.to_dict() for plan in PLANS.values()]}
