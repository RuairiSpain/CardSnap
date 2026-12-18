"""Parsing of test/local sidecar JSON files (`.ocr.json`, `.layout.json`, `.truth.json`) shared by fakes and the
Azure OpenAI adapter (same vision schema)."""

from __future__ import annotations

from typing import Any

from app.core.llm_guard import MAX_META, MAX_NAME, MAX_VALUE, bounded_int, clean_optional, clean_text
from app.domain.layout_inference import LayoutCell, LayoutTable
from app.domain.template_geometry import Box
from app.services.ports import LayoutResult, OcrResult, OcrWord, VisionHole, VisionPlayer, VisionResult


MAX_PLAYERS = 4
MAX_HOLES = 18


def _opt_str(value: Any) -> str | None:
    return clean_optional(value, MAX_VALUE)


def _opt_bool(value: Any) -> bool | None:
    return None if value is None else bool(value)


def _holes(raw: Any) -> tuple[VisionHole, ...]:
    """Holes 1..18 only, first occurrence wins, at most 18 entries (model output is untrusted, app.core.llm_guard)."""
    holes: dict[int, VisionHole] = {}
    for h in raw if isinstance(raw, list) else []:
        number = int(h["hole"])
        if 1 <= number <= MAX_HOLES and number not in holes:
            holes[number] = VisionHole(number, _opt_str(h.get("score")), _opt_str(h.get("points")))
    return tuple(holes.values())


def vision_from_dict(data: dict[str, Any], model: str = "", logprobs: dict[str, float] | None = None) -> VisionResult:
    """Build a VisionResult from the §5.3 schema; raises KeyError/TypeError/ValueError on schema violations.

    Every value is validated and clipped (positions 1..4, holes 1..18, short strings without control characters).
    """
    if not isinstance(data["players"], list):
        raise TypeError("players must be a list")
    players = []
    seen: set[int] = set()
    for raw in data["players"][:MAX_PLAYERS]:
        position = bounded_int(raw["position"], 1, MAX_PLAYERS)
        if position in seen:
            raise ValueError(f"duplicate player position {position}")
        seen.add(position)
        holes = _holes(raw.get("holes", []))
        players.append(
            VisionPlayer(
                position=position,
                name=clean_text(raw.get("name") or "", MAX_NAME),
                handicap=_opt_str(raw.get("handicap")),
                holes=holes,
                out=_opt_str(raw.get("out")),
                in_=_opt_str(raw.get("in")),
                total=_opt_str(raw.get("total")),
                points_out=_opt_str(raw.get("points_out")),
                points_in=_opt_str(raw.get("points_in")),
                points_total=_opt_str(raw.get("points_total")),
                signature_present=_opt_bool(raw.get("signature_present")),
            )
        )
    return VisionResult(
        players=tuple(players),
        marker_signature_present=_opt_bool(data.get("marker_signature_present")),
        date=clean_optional(data.get("date"), 32),
        competition_name=clean_optional(data.get("competition_name"), MAX_META),
        model=model,
        logprobs=logprobs or {},
    )


def ocr_from_dict(data: dict[str, Any], model: str = "fake") -> OcrResult:
    words = tuple(
        OcrWord(str(w["text"]), tuple((float(p[0]), float(p[1])) for p in w["polygon"]), float(w.get("confidence", 1.0)))
        for w in data.get("words", [])
    )
    return OcrResult(words=words, model=model)


def layout_from_dict(data: dict[str, Any], model: str = "fake") -> LayoutResult:
    tables = []
    for t in data.get("tables", []):
        cells = tuple(
            LayoutCell(int(c["row"]), int(c["col"]), str(c.get("text", "")), Box.from_mapping(c["box"])) for c in t["cells"]
        )
        tables.append(LayoutTable(int(t["row_count"]), int(t["column_count"]), cells))
    return LayoutResult(tables=tuple(tables), model=model)
