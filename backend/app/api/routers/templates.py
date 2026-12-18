"""Template versions (API.md §8.3)."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Response

from app.api.deps import AdminDep, ContainerDep, SessionDep, StaffDep, service
from app.api.schemas.courses import TemplatePut
from app.services.template_service import TemplateService

router = APIRouter(tags=["templates"])


@router.get("/templates/{template_id}")
def get_template(template_id: uuid.UUID, ctx: StaffDep, session: SessionDep, container: ContainerDep) -> dict[str, Any]:
    templates = service(TemplateService, session, container, ctx)
    return templates.view(templates.get(template_id))


@router.put("/templates/{template_id}")
def put_template(template_id: uuid.UUID, body: TemplatePut, ctx: AdminDep, session: SessionDep, container: ContainerDep) -> dict[str, Any]:
    templates = service(TemplateService, session, container, ctx)
    return templates.view(templates.update(template_id, body.definition.as_dict()))


@router.post("/templates/{template_id}/activate")
def activate(template_id: uuid.UUID, ctx: AdminDep, session: SessionDep, container: ContainerDep) -> dict[str, Any]:
    templates = service(TemplateService, session, container, ctx)
    return templates.view(templates.activate(template_id))


@router.post("/templates/{template_id}/clone", status_code=201)
def clone(template_id: uuid.UUID, ctx: AdminDep, session: SessionDep, container: ContainerDep) -> dict[str, Any]:
    templates = service(TemplateService, session, container, ctx)
    return templates.view(templates.clone(template_id))


@router.delete("/templates/{template_id}", status_code=204)
def delete_template(template_id: uuid.UUID, ctx: AdminDep, session: SessionDep, container: ContainerDep) -> Response:
    service(TemplateService, session, container, ctx).delete(template_id)
    return Response(status_code=204)
