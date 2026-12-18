"""Shared request-model base: unknown fields are rejected (API.md §0.3)."""

from __future__ import annotations

from decimal import Decimal
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field

EMAIL_PATTERN = r"^[^@\s]{1,64}@[^@\s]{1,255}\.[^@\s]{2,}$"
HandicapIndex = Annotated[Decimal, Field(ge=Decimal("-10.0"), le=Decimal("54.0"), decimal_places=1)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    def changes(self) -> dict[str, Any]:
        """PATCH semantics: only fields present in the request (null included)."""
        return self.model_dump(exclude_unset=True)
