"""OCR + vision value merge per cell (SPEC §3.5 step 8)."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from app.domain import confidence, scoring
from app.domain.enums import GROSS_TOTAL_KINDS, POINTS_TOTAL_KINDS, CellKind
from app.domain.values import parse_int

OCR_TIEBREAK_CONFIDENCE = 0.9
CellKey = tuple[CellKind, int | None]


@dataclass(frozen=True)
class RawCell:
    ocr: str | None
    vision: str | None
    ocr_confidence: float | None = None


def merge_value(
    raw: RawCell,
    plausibility: Callable[[str], float],
    reconciliation: Callable[[str], float],
) -> str:
    """Equal values win; a blank loses to a plausible value; otherwise max plausibility, then row reconciliation,
    then strong OCR confidence; remaining ties go to the vision value."""
    if raw.ocr is None and raw.vision is None:
        return ""
    if raw.ocr is None or raw.vision is None:
        return raw.vision if raw.vision is not None else str(raw.ocr)
    if raw.ocr == raw.vision:
        return raw.ocr
    if raw.ocr == "" or raw.vision == "":
        # One reader saw nothing: trust the one that read something unless it is implausible.
        seen = raw.vision if raw.ocr == "" else raw.ocr
        return seen if plausibility(seen) > 0 else ""
    ocr_key = (plausibility(raw.ocr), reconciliation(raw.ocr))
    vision_key = (plausibility(raw.vision), reconciliation(raw.vision))
    if ocr_key != vision_key:
        return raw.ocr if ocr_key > vision_key else raw.vision
    if raw.ocr_confidence is not None and raw.ocr_confidence >= OCR_TIEBREAK_CONFIDENCE:
        return raw.ocr
    return raw.vision


def _tentative(raw: RawCell) -> str:
    if raw.vision is not None:
        return raw.vision
    return raw.ocr or ""


def _values(row: Mapping[CellKey, str], kind: CellKind) -> dict[int, int | None]:
    return {hole: parse_int(v) for (k, hole), v in row.items() if k is kind and hole is not None}


def merge_player_row(cells: Mapping[CellKey, RawCell], pars: Mapping[int, int], played: list[int]) -> dict[CellKey, str]:
    """Merge one player's cells, using the tentative row to evaluate reconciliation of candidates."""
    tentative = {key: _tentative(raw) for key, raw in cells.items()}
    merged: dict[CellKey, str] = {}
    for key, raw in cells.items():
        kind, hole = key

        def plausibility(value: str, kind: CellKind = kind, hole: int | None = hole) -> float:
            if kind is CellKind.SCORE and hole is not None:
                return confidence.gross_plausibility(value, pars.get(hole, 4))
            if kind is CellKind.POINTS:
                return confidence.points_plausibility(value)
            return 1.0

        def reconciliation(value: str, key: CellKey = key) -> float:
            return row_reconciliation(tentative, key, value, played)

        merged[key] = merge_value(raw, plausibility, reconciliation)
    return merged


def row_reconciliation(row: Mapping[CellKey, str], key: CellKey, candidate: str, played: list[int]) -> float:
    """Reconciliation signal of the row when `key` takes the candidate value."""
    kind, hole = key
    trial = dict(row)
    trial[key] = candidate
    if kind in (CellKind.SCORE, *GROSS_TOTAL_KINDS):
        family, hole_kind = GROSS_TOTAL_KINDS, CellKind.SCORE
    elif kind in (CellKind.POINTS, *POINTS_TOTAL_KINDS):
        family, hole_kind = POINTS_TOTAL_KINDS, CellKind.POINTS
    else:
        return 0.5
    written = {k: v for (k, _), v in trial.items() if k in family}
    checks = scoring.check_totals(written, _values(trial, hole_kind), played, family)
    if hole is not None:
        return scoring.hole_reconciliation(hole, checks, played)
    return scoring.total_reconciliation(checks.get(kind))
