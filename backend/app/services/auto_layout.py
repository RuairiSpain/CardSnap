"""Auto-layout: Document Intelligence Layout tables -> draft template definition (SPEC FR-3.4)."""

from __future__ import annotations

import uuid
from typing import Any

from app.core.errors import AppError
from app.db.models import Tee
from app.domain.layout_inference import LayoutInferenceError, TeeHint, infer_definition
from app.domain.template_geometry import validate_definition
from app.services.base import Service

_COLOUR_NAMES = {
    "#FFFFFF": "white",
    "#FFFF00": "yellow",
    "#FF0000": "red",
    "#0000FF": "blue",
    "#000000": "black",
    "#008000": "green",
    "#FFD700": "gold",
}


class AutoLayoutService(Service):
    def infer(self, image: bytes, course_id: uuid.UUID, source_path: str | None = None) -> dict[str, Any]:
        """Run DI Layout on a (de-skewed) card image; raises AppError(auto_layout_failed)."""
        layout = self.container.ocr.layout(image, source_path=source_path)
        tees = self.repo(Tee).list(Tee.course_id == course_id)
        hints = [TeeHint(str(t.id), t.name, _COLOUR_NAMES.get(t.colour.upper())) for t in tees]
        try:
            definition = infer_definition(layout.tables, hints)
        except LayoutInferenceError as exc:
            raise AppError("auto_layout_failed", details={"reason": str(exc)}) from exc
        issues = validate_definition(definition)
        if issues:
            raise AppError("auto_layout_failed", details={"errors": [i.to_dict() for i in issues]})
        return definition
