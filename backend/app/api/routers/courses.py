"""Courses, tees and course templates (API.md §5, §8.3)."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Response

from app.api.deps import AdminDep, ContainerDep, HeavyLimit, SessionDep, StaffDep, service
from app.api.schemas.courses import AutoLayoutCreate, CourseCreate, CoursePatch, HolesPut, TeePatch, TeeWrite, TemplateCreate
from app.api.schemas.responses import CourseOut, Items, TeeOut, doc
from app.services.course_service import CourseService
from app.services.template_service import TemplateService

router = APIRouter(tags=["courses"])


@router.get("/courses", responses=doc(Items[CourseOut]))
def list_courses(ctx: StaffDep, session: SessionDep, container: ContainerDep, include_archived: bool = False) -> dict[str, Any]:
    return {"items": service(CourseService, session, container, ctx).list(include_archived)}


@router.post("/courses", status_code=201, responses=doc(CourseOut, 201))
def create_course(body: CourseCreate, ctx: AdminDep, session: SessionDep, container: ContainerDep) -> dict[str, Any]:
    courses = service(CourseService, session, container, ctx)
    holes = [h.model_dump() for h in body.holes] if body.holes is not None else None
    return courses.view(courses.create(body.name, body.holes_count, holes))


@router.get("/courses/{course_id}", responses=doc(CourseOut))
def get_course(course_id: uuid.UUID, ctx: StaffDep, session: SessionDep, container: ContainerDep) -> dict[str, Any]:
    courses = service(CourseService, session, container, ctx)
    return courses.view(courses.get(course_id))


@router.patch("/courses/{course_id}", responses=doc(CourseOut))
def patch_course(course_id: uuid.UUID, body: CoursePatch, ctx: AdminDep, session: SessionDep, container: ContainerDep) -> dict[str, Any]:
    courses = service(CourseService, session, container, ctx)
    return courses.view(courses.update(course_id, body.changes()))


@router.put("/courses/{course_id}/holes", responses=doc(CourseOut))
def put_holes(course_id: uuid.UUID, body: HolesPut, ctx: AdminDep, session: SessionDep, container: ContainerDep) -> dict[str, Any]:
    courses = service(CourseService, session, container, ctx)
    return courses.view(courses.replace_holes(course_id, [h.model_dump() for h in body.holes]))


@router.post("/courses/{course_id}/tees", status_code=201, responses=doc(TeeOut, 201))
def create_tee(course_id: uuid.UUID, body: TeeWrite, ctx: AdminDep, session: SessionDep, container: ContainerDep) -> dict[str, Any]:
    courses = service(CourseService, session, container, ctx)
    return courses.tee_view(courses.create_tee(course_id, body.model_dump()))


@router.patch("/courses/{course_id}/tees/{tee_id}", responses=doc(TeeOut))
def patch_tee(
    course_id: uuid.UUID, tee_id: uuid.UUID, body: TeePatch, ctx: AdminDep, session: SessionDep, container: ContainerDep
) -> dict[str, Any]:
    courses = service(CourseService, session, container, ctx)
    return courses.tee_view(courses.update_tee(course_id, tee_id, body.tee_changes()))


@router.delete("/courses/{course_id}/tees/{tee_id}", status_code=204)
def delete_tee(course_id: uuid.UUID, tee_id: uuid.UUID, ctx: AdminDep, session: SessionDep, container: ContainerDep) -> Response:
    service(CourseService, session, container, ctx).delete_tee(course_id, tee_id)
    return Response(status_code=204)


@router.get("/courses/{course_id}/templates")
def list_templates(course_id: uuid.UUID, ctx: StaffDep, session: SessionDep, container: ContainerDep) -> dict[str, Any]:
    return {"items": service(TemplateService, session, container, ctx).list(course_id)}


@router.post("/courses/{course_id}/templates", status_code=201, dependencies=[HeavyLimit])
def create_template(
    course_id: uuid.UUID, body: TemplateCreate, ctx: AdminDep, session: SessionDep, container: ContainerDep
) -> dict[str, Any]:
    templates = service(TemplateService, session, container, ctx)
    definition = body.definition.as_dict() if body.definition is not None else None
    return templates.view(templates.create(course_id, body.upload_id, definition))


@router.post("/courses/{course_id}/templates/auto-layout", status_code=201, dependencies=[HeavyLimit])
def auto_layout(
    course_id: uuid.UUID, body: AutoLayoutCreate, ctx: AdminDep, session: SessionDep, container: ContainerDep
) -> dict[str, Any]:
    templates = service(TemplateService, session, container, ctx)
    return templates.view(templates.auto_layout(course_id, body.upload_id))
