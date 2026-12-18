"""Auto-layout heuristics: turn Document Intelligence Layout tables into a draft template (SPEC FR-3.4)."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from app.domain.template_geometry import Box, union_box

_INT = re.compile(r"^\d{1,3}$")
_POSITION_WORDS = {"out": "out", "in": "in", "total": "total", "tot": "total", "net": "net", "hcp": "hcp", "h'cap": "hcp"}
MAX_SCORE_LINES = 4


class LayoutInferenceError(ValueError):
    """No usable scorecard table was found."""


@dataclass(frozen=True)
class LayoutCell:
    row: int
    col: int
    text: str
    box: Box


@dataclass(frozen=True)
class LayoutTable:
    row_count: int
    column_count: int
    cells: tuple[LayoutCell, ...]


@dataclass(frozen=True)
class TeeHint:
    tee_id: str
    name: str
    colour_name: str | None = None


def _as_int(text: str) -> int | None:
    t = text.strip()
    return int(t) if _INT.match(t) else None


def _matrix(table: LayoutTable) -> list[list[str]]:
    grid = [[""] * table.column_count for _ in range(table.row_count)]
    for cell in table.cells:
        if cell.row < table.row_count and cell.col < table.column_count:
            grid[cell.row][cell.col] = cell.text.strip()
    return grid


def _hole_run(row: Sequence[str]) -> dict[int, int]:
    """Columns holding runs of >= 9 consecutive hole numbers starting at 1 or 10 (column -> hole)."""
    found: dict[int, int] = {}
    current: dict[int, int] = {}
    last = 0
    for col, text in enumerate([*row, ""]):
        value = _as_int(text)
        if current and value is not None and value == last + 1 and value <= 18:
            current[col] = value
        else:
            if len(current) >= 9:
                found.update(current)
            current = {col: value} if value is not None and value in (1, 10) else {}
        last = value or 0
    return found


def _values(row: Sequence[str], cols: Sequence[int]) -> list[int | None]:
    return [_as_int(row[c]) for c in cols]


def _is_par_row(row: Sequence[str], hole_cols: dict[int, int]) -> bool:
    values = _values(row, list(hole_cols))
    by_nine: dict[bool, int] = {}
    for hole, value in zip(hole_cols.values(), values, strict=True):
        if value is None or not 3 <= value <= 6:
            return False
        by_nine[hole <= 9] = by_nine.get(hole <= 9, 0) + value
    return all(27 <= total <= 37 for total in by_nine.values())


def _is_si_row(row: Sequence[str], hole_cols: dict[int, int]) -> bool:
    values = _values(row, list(hole_cols))
    if any(v is None or not 1 <= v <= 18 for v in values):
        return False
    return len(set(values)) == len(values)


def _tee_for(label: str, tees: Sequence[TeeHint]) -> str | None:
    low = label.strip().lower()
    if not low:
        return None
    for tee in tees:
        if low in (tee.name.lower(), (tee.colour_name or "").lower()) or tee.name.lower() in low:
            return tee.tee_id
    return None


def _is_lengths_row(row: Sequence[str], hole_cols: dict[int, int]) -> bool:
    values = [v for v in _values(row, list(hole_cols)) if v is not None]
    return len(values) >= len(hole_cols) // 2 and all(v >= 50 for v in values)


def _mostly_empty(row: Sequence[str], hole_cols: dict[int, int]) -> bool:
    empty = sum(1 for c in hole_cols if not row[c].strip())
    return empty * 2 >= len(hole_cols)


def _positions(header: Sequence[str], hole_cols: dict[int, int]) -> list[str]:
    roles: list[str] = []
    for col, text in enumerate(header):
        if col in hole_cols:
            roles.append(f"h{hole_cols[col]}")
        elif text.strip().lower() in _POSITION_WORDS:
            roles.append(_POSITION_WORDS[text.strip().lower()])
        elif col == 0:
            roles.append("label")
        else:
            roles.append("blank")
    return roles


def _lines(grid: list[list[str]], hole_row: int, hole_cols: dict[int, int], tees: Sequence[TeeHint]) -> list[str]:
    lines: list[str] = []
    players = 0
    for r, row in enumerate(grid):
        label = row[0] if row else ""
        if r == hole_row:
            lines.append("hole")
        elif "par" not in lines and _is_par_row(row, hole_cols):
            lines.append("par")
        elif "si" not in lines and _is_si_row(row, hole_cols):
            lines.append("si")
        elif (tee_id := _tee_for(label, tees)) is not None and _is_lengths_row(row, hole_cols):
            lines.append(f"yards:{tee_id}")
        elif _is_lengths_row(row, hole_cols):
            lines.append("yards:unassigned")
        elif r > hole_row and players < MAX_SCORE_LINES and _mostly_empty(row, hole_cols):
            players += 1
            lines.append(f"score:{players}")
        else:
            lines.append("ignore")
    return lines


def _dividers(starts: Sequence[float], origin: float, size: float) -> list[float]:
    rel = [round((s - origin) / size, 4) for s in starts]
    dividers = [0.0, *rel[1:], 1.0]
    if any(b <= a for a, b in zip(dividers, dividers[1:], strict=False)):
        raise LayoutInferenceError("dividers_not_increasing")
    return dividers


def _grid(table: LayoutTable, grid_id: str, tees: Sequence[TeeHint]) -> tuple[dict[str, Any], set[int]] | None:
    matrix = _matrix(table)
    for hole_row, row in enumerate(matrix):
        hole_cols = _hole_run(row)
        if not hole_cols:
            continue
        box = union_box([c.box for c in table.cells])
        row_tops = [min((c.box.y for c in table.cells if c.row == r), default=box.y) for r in range(table.row_count)]
        col_lefts = [min((c.box.x for c in table.cells if c.col == k), default=box.x) for k in range(table.column_count)]
        grid = {
            "id": grid_id,
            "orientation": "holes_across",
            "box": {"x": round(box.x, 4), "y": round(box.y, 4), "w": round(box.w, 4), "h": round(box.h, 4)},
            "row_dividers": _dividers(row_tops, box.y, box.h),
            "col_dividers": _dividers(col_lefts, box.x, box.w),
            "lines": _lines(matrix, hole_row, hole_cols, tees),
            "positions": _positions(row, hole_cols),
        }
        return grid, set(hole_cols.values())
    return None


def infer_definition(tables: Sequence[LayoutTable], tees: Sequence[TeeHint] = ()) -> dict[str, Any]:
    """Largest table first; further tables are added when they cover holes not seen yet."""
    grids: list[dict[str, Any]] = []
    covered: set[int] = set()
    for table in sorted(tables, key=lambda t: t.row_count * t.column_count, reverse=True):
        if not table.cells:
            continue
        found = _grid(table, f"g{len(grids) + 1}", tees)
        if found is None or found[1] & covered:
            continue
        grids.append(found[0])
        covered |= found[1]
    if not grids:
        raise LayoutInferenceError("no_hole_line")
    return {"schema_version": 1, "fields": [], "grids": grids}
