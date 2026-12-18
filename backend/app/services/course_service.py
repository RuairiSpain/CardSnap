"""Courses, holes and tees (API.md §5, SPEC FR-2)."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from decimal import Decimal
from typing import Any

from app.core.errors import AppError, not_found
from app.db.models import (
    CompetitionTee,
    Course,
    CourseHole,
    Round,
    Scan,
    ScanPlayer,
    Tee,
    TeeHole,
    Template,
)
from app.domain import pricing
from app.domain.card import HoleDef, Ratings
from app.domain.enums import TemplateStatus, Units
from app.services.base import Service
from app.services.usage_service import UsageService
from app.services.views import course_view, tee_view


def default_holes(count: int) -> list[dict[str, int]]:
    return [{"number": n, "par": 4, "stroke_index": n} for n in range(1, count + 1)]


def validate_holes(holes: Sequence[dict[str, Any]], count: int) -> None:
    numbers = sorted(h["number"] for h in holes)
    sis = sorted(h["stroke_index"] for h in holes)
    pars_ok = all(3 <= h["par"] <= 6 for h in holes)
    if numbers != list(range(1, count + 1)) or sis != list(range(1, count + 1)) or not pars_ok:
        raise AppError("hole_definition_invalid", details={"holes_count": count})


class CourseService(Service):
    # --- loading --------------------------------------------------------------------------------

    def get(self, course_id: uuid.UUID | None) -> Course:
        return self.repo(Course).require(course_id, "course")

    def holes(self, course_id: uuid.UUID) -> list[CourseHole]:
        return self.repo(CourseHole).list(CourseHole.course_id == course_id, order_by=[CourseHole.number])

    def tees(self, course_id: uuid.UUID) -> list[Tee]:
        return self.repo(Tee).list(Tee.course_id == course_id, order_by=[Tee.sort_order, Tee.name, Tee.id])

    def tee_holes(self, tee_id: uuid.UUID) -> list[TeeHole]:
        return self.repo(TeeHole).list(TeeHole.tee_id == tee_id, order_by=[TeeHole.number])

    def get_tee(self, course_id: uuid.UUID, tee_id: uuid.UUID | None) -> Tee:
        tee = self.repo(Tee).get(tee_id)
        if tee is None or tee.course_id != course_id:
            raise not_found("tee")
        return tee

    def active_template(self, course_id: uuid.UUID) -> Template | None:
        return self.repo(Template).first(Template.course_id == course_id, Template.status == TemplateStatus.ACTIVE)

    def view(self, course: Course) -> dict[str, Any]:
        tees = [(t, self.tee_holes(t.id)) for t in self.tees(course.id)]
        active = self.active_template(course.id)
        return course_view(course, self.holes(course.id), tees, active.id if active else None)

    def tee_view(self, tee: Tee) -> dict[str, Any]:
        return tee_view(tee, self.tee_holes(tee.id), self.holes(tee.course_id))

    def effective_holes(self, course_id: uuid.UUID, tee_id: uuid.UUID | None) -> tuple[HoleDef, ...]:
        overrides = {th.number: th for th in self.tee_holes(tee_id)} if tee_id else {}
        result: list[HoleDef] = []
        for hole in self.holes(course_id):
            th = overrides.get(hole.number)
            par = th.par_override if th and th.par_override is not None else hole.par
            si = th.stroke_index_override if th and th.stroke_index_override is not None else hole.stroke_index
            result.append(HoleDef(hole.number, par, si))
        return tuple(result)

    @staticmethod
    def ratings(tee: Tee | None) -> Ratings | None:
        if tee is None:
            return None
        return Ratings(
            Decimal(tee.course_rating),
            tee.slope_rating,
            tee.front9_course_rating,
            tee.front9_slope_rating,
            tee.back9_course_rating,
            tee.back9_slope_rating,
        )

    # --- courses --------------------------------------------------------------------------------

    def list(self, include_archived: bool) -> list[dict[str, Any]]:
        criteria = [] if include_archived else [Course.archived_at.is_(None)]
        return [self.view(c) for c in self.repo(Course).list(*criteria, order_by=[Course.name, Course.id])]

    def create(self, name: str, holes_count: int, holes: list[dict[str, Any]] | None) -> Course:
        plan = pricing.PLANS[self.other(UsageService).subscription().plan_code]
        active = self.repo(Course).count(Course.archived_at.is_(None))
        if plan.max_courses is not None and active >= plan.max_courses:
            raise AppError("plan_limit_courses", details={"plan_code": plan.code.value, "max_courses": plan.max_courses})
        hole_defs = holes if holes is not None else default_holes(holes_count)
        validate_holes(hole_defs, holes_count)
        course = self.repo(Course).add(Course(id=uuid.uuid4(), name=name, holes_count=holes_count))
        self.session.flush()
        self._write_holes(course, hole_defs)
        self.audit("course.created", "course", course.id, {"name": name, "holes_count": holes_count})
        self.session.flush()
        return course

    def _write_holes(self, course: Course, holes: Sequence[dict[str, Any]]) -> None:
        self.repo(CourseHole).delete_where(CourseHole.course_id == course.id)
        for h in holes:
            self.repo(CourseHole).add(CourseHole(course_id=course.id, number=h["number"], par=h["par"], stroke_index=h["stroke_index"]))

    def update(self, course_id: uuid.UUID, data: dict[str, Any]) -> Course:
        course = self.get(course_id)
        if "name" in data and data["name"] is not None:
            course.name = data["name"]
        if "archived" in data and data["archived"] is not None:
            course.archived_at = (course.archived_at or self.now()) if data["archived"] else None
        self.audit("course.updated", "course", course.id, {k: v for k, v in data.items() if v is not None})
        self.session.flush()
        return course

    def replace_holes(self, course_id: uuid.UUID, holes: list[dict[str, Any]]) -> Course:
        course = self.get(course_id)
        validate_holes(holes, course.holes_count)
        self._write_holes(course, holes)
        for tee in self.tees(course.id):
            self._check_tee_si(course, self.tee_holes(tee.id))
        self.audit("course.updated", "course", course.id, {"holes": len(holes)})
        self.session.flush()
        return course

    # --- tees -----------------------------------------------------------------------------------

    def _check_tee_si(self, course: Course, tee_holes: Sequence[TeeHole]) -> None:
        overrides = {th.number: th.stroke_index_override for th in tee_holes if th.stroke_index_override is not None}
        sis = sorted(overrides.get(h.number, h.stroke_index) for h in self.holes(course.id))
        if sis != list(range(1, course.holes_count + 1)):
            raise AppError("hole_definition_invalid", details={"reason": "stroke_index_not_permutation"})

    def _apply_tee(self, course: Course, tee: Tee, data: dict[str, Any]) -> None:
        for key in (
            "name",
            "colour",
            "gender",
            "course_rating",
            "slope_rating",
            "front9_course_rating",
            "front9_slope_rating",
            "back9_course_rating",
            "back9_slope_rating",
            "length_unit",
            "sort_order",
        ):
            if key in data:
                setattr(tee, key, data[key])
        if "holes" in data and data["holes"] is not None:
            holes = data["holes"]
            numbers = [h["number"] for h in holes]
            if len(set(numbers)) != len(numbers) or not all(1 <= n <= course.holes_count for n in numbers):
                raise AppError("hole_definition_invalid", details={"reason": "tee_hole_numbers"})
            self.repo(TeeHole).delete_where(TeeHole.tee_id == tee.id)
            self.session.flush()
            for h in holes:
                self.repo(TeeHole).add(
                    TeeHole(
                        tee_id=tee.id,
                        number=h["number"],
                        length=h.get("length") or 0,
                        par_override=h.get("par_override"),
                        stroke_index_override=h.get("stroke_index_override"),
                    )
                )
            self.session.flush()
        self._check_tee_si(course, self.tee_holes(tee.id))

    def create_tee(self, course_id: uuid.UUID, data: dict[str, Any]) -> Tee:
        course = self.get(course_id)
        club_units = self.other(UsageService).club().units
        tee = self.repo(Tee).add(
            Tee(
                id=uuid.uuid4(),
                course_id=course.id,
                name=data["name"],
                colour=data["colour"],
                gender=data["gender"],
                course_rating=data["course_rating"],
                slope_rating=data["slope_rating"],
                length_unit=data.get("length_unit") or Units(club_units),
                sort_order=data.get("sort_order") or 0,
            )
        )
        self.session.flush()
        self._apply_tee(course, tee, {k: v for k, v in data.items() if k != "length_unit" or v is not None})
        self.audit("tee.created", "tee", tee.id, {"name": tee.name})
        self.session.flush()
        return tee

    def update_tee(self, course_id: uuid.UUID, tee_id: uuid.UUID, data: dict[str, Any]) -> Tee:
        course = self.get(course_id)
        tee = self.get_tee(course.id, tee_id)
        self._apply_tee(course, tee, data)
        self.audit("tee.updated", "tee", tee.id, {k: str(v) for k, v in data.items() if k != "holes"})
        self.session.flush()
        return tee

    def delete_tee(self, course_id: uuid.UUID, tee_id: uuid.UUID) -> None:
        course = self.get(course_id)
        tee = self.get_tee(course.id, tee_id)
        in_use = (
            self.repo(Round).count(Round.tee_id == tee.id)
            + self.repo(Scan).count(Scan.tee_id == tee.id)
            + self.repo(ScanPlayer).count(ScanPlayer.tee_id == tee.id)
            + self.repo(CompetitionTee).count(CompetitionTee.tee_id == tee.id)
        )
        if in_use:
            raise AppError("tee_in_use")
        self.repo(TeeHole).delete_where(TeeHole.tee_id == tee.id)
        self.audit("tee.deleted", "tee", tee.id, {"name": tee.name})
        self.repo(Tee).delete(tee)
        self.session.flush()
