from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any, Literal

from pydantic import Field

from app.api.schemas.common import Strict
from app.domain.enums import GridOrientation, TeeGender, Units


class HoleWrite(Strict):
    number: int = Field(ge=1, le=18)
    par: int
    stroke_index: int


class CourseCreate(Strict):
    name: str = Field(min_length=1, max_length=120)
    holes_count: Literal[9, 18]
    holes: list[HoleWrite] | None = None


class CoursePatch(Strict):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    archived: bool | None = None


class HolesPut(Strict):
    holes: list[HoleWrite] = Field(min_length=9, max_length=18)


class TeeHoleWrite(Strict):
    number: int = Field(ge=1, le=18)
    length: int = Field(default=0, ge=0, le=999)
    par_override: int | None = Field(default=None, ge=3, le=6)
    stroke_index_override: int | None = Field(default=None, ge=1, le=18)


class TeeWrite(Strict):
    name: str = Field(min_length=1, max_length=60)
    colour: str = Field(pattern=r"^#[0-9A-Fa-f]{6}$")
    gender: TeeGender
    course_rating: Decimal = Field(ge=Decimal("20.0"), le=Decimal("90.0"), decimal_places=1)
    slope_rating: int = Field(ge=55, le=155)
    front9_course_rating: Decimal | None = Field(default=None, ge=Decimal("10.0"), le=Decimal("45.0"), decimal_places=1)
    front9_slope_rating: int | None = Field(default=None, ge=55, le=155)
    back9_course_rating: Decimal | None = Field(default=None, ge=Decimal("10.0"), le=Decimal("45.0"), decimal_places=1)
    back9_slope_rating: int | None = Field(default=None, ge=55, le=155)
    length_unit: Units | None = None
    sort_order: int = Field(default=0, ge=0, le=100)
    holes: list[TeeHoleWrite] | None = None


class TeePatch(Strict):
    name: str | None = Field(default=None, min_length=1, max_length=60)
    colour: str | None = Field(default=None, pattern=r"^#[0-9A-Fa-f]{6}$")
    gender: TeeGender | None = None
    course_rating: Decimal | None = Field(default=None, ge=Decimal("20.0"), le=Decimal("90.0"), decimal_places=1)
    slope_rating: int | None = Field(default=None, ge=55, le=155)
    front9_course_rating: Decimal | None = Field(default=None, ge=Decimal("10.0"), le=Decimal("45.0"), decimal_places=1)
    front9_slope_rating: int | None = Field(default=None, ge=55, le=155)
    back9_course_rating: Decimal | None = Field(default=None, ge=Decimal("10.0"), le=Decimal("45.0"), decimal_places=1)
    back9_slope_rating: int | None = Field(default=None, ge=55, le=155)
    length_unit: Units | None = None
    sort_order: int | None = Field(default=None, ge=0, le=100)
    holes: list[TeeHoleWrite] | None = None

    def tee_changes(self) -> dict[str, Any]:
        """Required columns ignore explicit nulls; nullable 9-hole ratings accept null to clear."""
        nullable = {"front9_course_rating", "front9_slope_rating", "back9_course_rating", "back9_slope_rating"}
        return {k: v for k, v in self.changes().items() if v is not None or k in nullable}


class BoxModel(Strict):
    x: float
    y: float
    w: float
    h: float


class FieldModel(Strict):
    id: str = Field(min_length=1, max_length=40)
    key: str = Field(min_length=1, max_length=60)
    type: str = Field(min_length=1, max_length=20)
    box: BoxModel


class GridModel(Strict):
    id: str = Field(min_length=1, max_length=40)
    orientation: GridOrientation = GridOrientation.HOLES_ACROSS
    box: BoxModel
    row_dividers: list[float] = Field(min_length=2, max_length=60)
    col_dividers: list[float] = Field(min_length=2, max_length=60)
    lines: list[str] = Field(max_length=60)
    positions: list[str] = Field(max_length=60)


class TemplateDefinitionModel(Strict):
    schema_version: Literal[1]
    fields: list[FieldModel] = Field(default_factory=list, max_length=30)
    grids: list[GridModel] = Field(default_factory=list, max_length=6)

    def as_dict(self) -> dict[str, Any]:
        return self.model_dump(mode="json")


class TemplateCreate(Strict):
    upload_id: uuid.UUID
    definition: TemplateDefinitionModel | None = None


class AutoLayoutCreate(Strict):
    upload_id: uuid.UUID


class TemplatePut(Strict):
    definition: TemplateDefinitionModel
