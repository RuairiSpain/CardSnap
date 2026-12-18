"""Platform owner dashboard (API.md §15): read-only for platform admins and platform support staff."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Query, Request

from app.api.deps import ContainerDep, SessionDep
from app.api.platform_deps import PlatformStaffDep, audit_platform_read, route_path
from app.core.errors import AppError
from app.domain import regions
from app.domain.enums import Granularity
from app.domain.regions import Region
from app.services.platform_dashboard_service import PlatformDashboard, Scope

router = APIRouter(prefix="/admin/dashboard", tags=["platform"])
From = Annotated[date | None, Query(alias="from")]
To = Annotated[date | None, Query(alias="to")]
Country = Annotated[str | None, Query(min_length=2, max_length=2)]


def _region(value: str | None) -> Region | None:
    if value is None:
        return None
    parsed = regions.parse_region(value)
    if parsed is None:
        raise AppError("not_found", "Region not found", {"resource": "region"})
    return parsed


@router.get("/summary")
def summary(
    _staff: PlatformStaffDep,
    session: SessionDep,
    container: ContainerDep,
    date_from: From = None,
    date_to: To = None,
    region: str | None = None,
    country: Country = None,
) -> dict[str, Any]:
    return PlatformDashboard(session, container).summary(Scope(region=_region(region), country=country), date_from, date_to)


@router.get("/timeseries")
def timeseries(
    _staff: PlatformStaffDep,
    session: SessionDep,
    container: ContainerDep,
    date_from: From = None,
    date_to: To = None,
    granularity: Granularity = Granularity.DAY,
    region: str | None = None,
    country: Country = None,
    club_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    scope = Scope(region=_region(region), country=country, club_id=club_id)
    return PlatformDashboard(session, container).timeseries(scope, date_from, date_to, granularity)


@router.get("/regions")
def region_list(
    _staff: PlatformStaffDep, session: SessionDep, container: ContainerDep, date_from: From = None, date_to: To = None
) -> dict[str, Any]:
    return PlatformDashboard(session, container).regions(date_from, date_to)


@router.get("/regions/{region}")
def region_detail(
    region: str, _staff: PlatformStaffDep, session: SessionDep, container: ContainerDep, date_from: From = None, date_to: To = None
) -> dict[str, Any]:
    return PlatformDashboard(session, container).region(_region(region) or Region.OTHER, date_from, date_to)


@router.get("/countries/{country}")
def country_detail(
    country: str, _staff: PlatformStaffDep, session: SessionDep, container: ContainerDep, date_from: From = None, date_to: To = None
) -> dict[str, Any]:
    return PlatformDashboard(session, container).country(country, date_from, date_to)


@router.get("/clubs/{club_id}")
def club_detail(
    club_id: uuid.UUID,
    request: Request,
    staff: PlatformStaffDep,
    session: SessionDep,
    container: ContainerDep,
    date_from: From = None,
    date_to: To = None,
    granularity: Granularity = Granularity.DAY,
) -> dict[str, Any]:
    data = PlatformDashboard(session, container).club(club_id, date_from, date_to, granularity)
    audit_platform_read(session, container, staff, club_id, route_path(request))
    return data
