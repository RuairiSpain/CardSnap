"""Template geometry: boxes, grid splitting, homography mapping, validation and cell specs (SPEC §4.8)."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from app.domain.enums import CellKind, GridOrientation

Point = tuple[float, float]
Matrix = Sequence[Sequence[float]]
Definition = Mapping[str, Any]

MAX_PLAYERS = 4
MIN_HOLES_PER_SCORE_LINE = 9
_EPS = 1e-9
_LINE_ROLE = re.compile(r"^(hole|par|si|ignore|yards:[0-9a-fA-F-]{1,36}|yards:unassigned|(player_name|hcp|score|points):(\d+))$")
_POSITION_ROLE = re.compile(r"^(h([1-9]|1[0-8])|out|in|total|label|hcp|net|blank)$")
_FIELD_KEY = re.compile(
    r"^(date|competition_name|marker_name|marker_signature|(player_signature|player_name|hcp):(\d+)|custom:[a-z0-9_-]{1,40})$"
)
_FIELD_TYPES = frozenset({"text", "int", "signature", "date"})


@dataclass(frozen=True)
class Box:
    x: float
    y: float
    w: float
    h: float

    @property
    def x2(self) -> float:
        return self.x + self.w

    @property
    def y2(self) -> float:
        return self.y + self.h

    @property
    def area(self) -> float:
        return max(self.w, 0.0) * max(self.h, 0.0)

    @property
    def center(self) -> Point:
        return (self.x + self.w / 2, self.y + self.h / 2)

    @classmethod
    def from_mapping(cls, data: Mapping[str, Any]) -> Box:
        return cls(float(data["x"]), float(data["y"]), float(data["w"]), float(data["h"]))

    def to_dict(self) -> dict[str, float]:
        return {"x": self.x, "y": self.y, "w": self.w, "h": self.h}


def intersection_area(a: Box, b: Box) -> float:
    w = min(a.x2, b.x2) - max(a.x, b.x)
    h = min(a.y2, b.y2) - max(a.y, b.y)
    return w * h if w > 0 and h > 0 else 0.0


def iou(a: Box, b: Box) -> float:
    inter = intersection_area(a, b)
    union = a.area + b.area - inter
    return inter / union if union > 0 else 0.0


def overlap(a: Box, b: Box) -> float:
    """Intersection over the smaller area."""
    smaller = min(a.area, b.area)
    return intersection_area(a, b) / smaller if smaller > 0 else 0.0


def contains_point(box: Box, point: Point) -> bool:
    x, y = point
    return box.x <= x <= box.x2 and box.y <= y <= box.y2


def union_box(boxes: Sequence[Box]) -> Box:
    x1 = min(b.x for b in boxes)
    y1 = min(b.y for b in boxes)
    x2 = max(b.x2 for b in boxes)
    y2 = max(b.y2 for b in boxes)
    return Box(x1, y1, x2 - x1, y2 - y1)


def polygon_bbox(points: Sequence[Point]) -> Box:
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return Box(min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys))


def apply_homography(matrix: Matrix, point: Point) -> Point:
    x, y = point
    (a, b, c), (d, e, f), (g, h, i) = matrix
    w = g * x + h * y + i
    if abs(w) < _EPS:
        raise ValueError("degenerate homography")
    return ((a * x + b * y + c) / w, (d * x + e * y + f) / w)


def box_to_polygon(matrix: Matrix, box: Box) -> list[Point]:
    """Four photo points in the order TL, TR, BR, BL."""
    corners = [(box.x, box.y), (box.x2, box.y), (box.x2, box.y2), (box.x, box.y2)]
    return [apply_homography(matrix, corner) for corner in corners]


IDENTITY: tuple[tuple[float, float, float], ...] = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))


@dataclass(frozen=True)
class GridCell:
    line_role: str
    position_role: str
    box: Box
    line_index: int
    position_index: int


def split_grid(grid: Mapping[str, Any]) -> list[GridCell]:
    """Split a grid into cells; in holes_across lines are rows, in holes_down lines are columns."""
    box = Box.from_mapping(grid["box"])
    rows: list[float] = list(grid["row_dividers"])
    cols: list[float] = list(grid["col_dividers"])
    across = grid.get("orientation", GridOrientation.HOLES_ACROSS) == GridOrientation.HOLES_ACROSS
    cells: list[GridCell] = []
    for r in range(len(rows) - 1):
        for c in range(len(cols) - 1):
            line_index, position_index = (r, c) if across else (c, r)
            lines: list[str] = grid["lines"]
            positions: list[str] = grid["positions"]
            if line_index >= len(lines) or position_index >= len(positions):
                continue
            cell_box = Box(
                box.x + cols[c] * box.w,
                box.y + rows[r] * box.h,
                (cols[c + 1] - cols[c]) * box.w,
                (rows[r + 1] - rows[r]) * box.h,
            )
            cells.append(GridCell(lines[line_index], positions[position_index], cell_box, line_index, position_index))
    return cells


@dataclass(frozen=True)
class ValidationIssue:
    code: str
    path: str

    def to_dict(self) -> dict[str, str]:
        return {"code": self.code, "path": self.path}


def _box_in_bounds(data: Mapping[str, Any]) -> bool:
    b = Box.from_mapping(data)
    return b.x >= 0 and b.y >= 0 and b.w > 0 and b.h > 0 and b.x2 <= 1 + _EPS and b.y2 <= 1 + _EPS


def _dividers_ok(dividers: Sequence[float]) -> bool:
    if len(dividers) < 2 or abs(dividers[0]) > _EPS or abs(dividers[-1] - 1) > _EPS:
        return False
    return all(b > a for a, b in zip(dividers, dividers[1:], strict=False))


def _player_of(role: str) -> int | None:
    _, _, suffix = role.partition(":")
    return int(suffix) if suffix.isdigit() else None


_HOLE_ROLE = re.compile(r"^h(\d{1,2})$")


def hole_of(position_role: str) -> int | None:
    match = _HOLE_ROLE.match(position_role)
    return int(match.group(1)) if match else None


def _validate_grid(index: int, grid: Mapping[str, Any], seen_holes: dict[tuple[str, int], set[int]]) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    path = f"grids[{index}]"
    if not _box_in_bounds(grid["box"]):
        issues.append(ValidationIssue("box_out_of_bounds", f"{path}.box"))
    rows, cols = grid["row_dividers"], grid["col_dividers"]
    if not _dividers_ok(rows):
        issues.append(ValidationIssue("dividers_invalid", f"{path}.row_dividers"))
    if not _dividers_ok(cols):
        issues.append(ValidationIssue("dividers_invalid", f"{path}.col_dividers"))
    lines: list[str] = list(grid["lines"])
    positions: list[str] = list(grid["positions"])
    across = grid.get("orientation", GridOrientation.HOLES_ACROSS) == GridOrientation.HOLES_ACROSS
    line_divs, pos_divs = (rows, cols) if across else (cols, rows)
    if len(lines) != len(line_divs) - 1 or len(positions) != len(pos_divs) - 1:
        issues.append(ValidationIssue("roles_count_mismatch", path))
    holes_in_grid = 0
    for p_idx, role in enumerate(positions):
        if not _POSITION_ROLE.match(role):
            issues.append(ValidationIssue("role_unknown", f"{path}.positions[{p_idx}]"))
        elif hole_of(role) is not None:
            holes_in_grid += 1
    for l_idx, role in enumerate(lines):
        match = _LINE_ROLE.match(role)
        if not match:
            issues.append(ValidationIssue("role_unknown", f"{path}.lines[{l_idx}]"))
            continue
        player = _player_of(role) if match.group(2) else None
        if player is not None and not 1 <= player <= MAX_PLAYERS:
            issues.append(ValidationIssue("player_out_of_range", f"{path}.lines[{l_idx}]"))
            continue
        kind = match.group(2)
        if kind not in ("score", "points") or player is None:
            continue
        if kind == "score" and holes_in_grid < MIN_HOLES_PER_SCORE_LINE:
            issues.append(ValidationIssue("too_few_holes", f"{path}.lines[{l_idx}]"))
        seen = seen_holes.setdefault((kind, player), set())
        for p_idx, pos_role in enumerate(positions):
            hole = hole_of(pos_role) if _POSITION_ROLE.match(pos_role) else None
            if hole is None:
                continue
            if hole in seen:
                issues.append(ValidationIssue("duplicate_hole", f"{path}.positions[{p_idx}]"))
            seen.add(hole)
    return issues


def validate_definition(defn: Definition) -> list[ValidationIssue]:
    """Return validation issues; an empty list means the definition is valid."""
    issues: list[ValidationIssue] = []
    fields: list[Mapping[str, Any]] = list(defn.get("fields", []))
    for idx, fld in enumerate(fields):
        path = f"fields[{idx}]"
        if not _box_in_bounds(fld["box"]):
            issues.append(ValidationIssue("box_out_of_bounds", f"{path}.box"))
        match = _FIELD_KEY.match(fld["key"])
        if not match or fld.get("type") not in _FIELD_TYPES:
            issues.append(ValidationIssue("role_unknown", f"{path}.key"))
        elif match.group(3) is not None and not 1 <= int(match.group(3)) <= MAX_PLAYERS:
            issues.append(ValidationIssue("player_out_of_range", f"{path}.key"))
    for i, a in enumerate(fields):
        for j in range(i + 1, len(fields)):
            if intersection_area(Box.from_mapping(a["box"]), Box.from_mapping(fields[j]["box"])) > _EPS:
                issues.append(ValidationIssue("fields_overlap", f"fields[{j}].box"))
    seen_holes: dict[tuple[str, int], set[int]] = {}
    for g_idx, grid in enumerate(defn.get("grids", [])):
        issues.extend(_validate_grid(g_idx, grid, seen_holes))
    return issues


@dataclass(frozen=True)
class CellSpec:
    player_position: int | None
    kind: CellKind
    hole_number: int | None
    field_key: str | None
    box: Box

    @property
    def key(self) -> str:
        return cell_key(self.player_position, self.kind, self.hole_number, self.field_key)


def cell_key(player_position: int | None, kind: str, hole_number: int | None, field_key: str | None) -> str:
    return f"{player_position or 0}:{kind}:{hole_number or 0}:{field_key or ''}"


_SCORE_POSITIONS = {"out": CellKind.OUT, "in": CellKind.IN, "total": CellKind.TOTAL, "net": CellKind.NET}
_POINTS_POSITIONS = {"out": CellKind.POINTS_OUT, "in": CellKind.POINTS_IN, "total": CellKind.POINTS_TOTAL}
_FIELD_KINDS = {
    "date": CellKind.DATE,
    "marker_signature": CellKind.MARKER_SIGNATURE,
    "player_signature": CellKind.PLAYER_SIGNATURE,
    "player_name": CellKind.NAME,
    "hcp": CellKind.HCP,
}


def _grid_cell_specs(cell: GridCell) -> tuple[CellSpec, int] | None:
    """Map one grid cell to a spec plus a priority (used for name/hcp resolution)."""
    prefix, _, suffix = cell.line_role.partition(":")
    if not suffix.isdigit():
        return None
    player = int(suffix)
    hole = hole_of(cell.position_role)
    if prefix == "score":
        if hole is not None:
            return CellSpec(player, CellKind.SCORE, hole, None, cell.box), 0
        if cell.position_role in _SCORE_POSITIONS:
            return CellSpec(player, _SCORE_POSITIONS[cell.position_role], None, None, cell.box), 0
        if cell.position_role == "label":
            return CellSpec(player, CellKind.NAME, None, None, cell.box), 1
        if cell.position_role == "hcp":
            return CellSpec(player, CellKind.HCP, None, None, cell.box), 1
        return None
    if prefix == "points":
        if hole is not None:
            return CellSpec(player, CellKind.POINTS, hole, None, cell.box), 0
        if cell.position_role in _POINTS_POSITIONS:
            return CellSpec(player, _POINTS_POSITIONS[cell.position_role], None, None, cell.box), 0
    return None


def _line_spans(grid: Mapping[str, Any]) -> list[CellSpec]:
    """Whole-line name/hcp cells for `player_name:<n>` and `hcp:<n>` lines (priority 2)."""
    by_line: dict[int, list[GridCell]] = {}
    for cell in split_grid(grid):
        prefix, _, suffix = cell.line_role.partition(":")
        if prefix in ("player_name", "hcp") and suffix.isdigit() and cell.position_role != "blank":
            by_line.setdefault(cell.line_index, []).append(cell)
    specs: list[CellSpec] = []
    for cells in by_line.values():
        prefix, _, suffix = cells[0].line_role.partition(":")
        kind = CellKind.NAME if prefix == "player_name" else CellKind.HCP
        specs.append(CellSpec(int(suffix), kind, None, None, union_box([c.box for c in cells])))
    return specs


def cell_specs(defn: Definition) -> list[CellSpec]:
    """All extractable cells of a definition; name/hcp resolved field > line > position."""
    chosen: dict[str, tuple[CellSpec, int]] = {}

    def offer(spec: CellSpec, priority: int) -> None:
        current = chosen.get(spec.key)
        if current is None or priority > current[1]:
            chosen[spec.key] = (spec, priority)

    for grid in defn.get("grids", []):
        for cell in split_grid(grid):
            mapped = _grid_cell_specs(cell)
            if mapped is not None:
                offer(*mapped)
        for spec in _line_spans(grid):
            offer(spec, 2)
    for fld in defn.get("fields", []):
        prefix, _, suffix = str(fld["key"]).partition(":")
        box = Box.from_mapping(fld["box"])
        kind = _FIELD_KINDS.get(prefix, CellKind.TEXT)
        player = int(suffix) if suffix.isdigit() and prefix != "custom" else None
        field_key = None if kind in (CellKind.NAME, CellKind.HCP) else str(fld["key"])
        offer(CellSpec(player, kind, None, field_key, box), 3)
    return [spec for spec, _ in chosen.values()]


def players_in(defn: Definition) -> list[int]:
    return sorted({s.player_position for s in cell_specs(defn) if s.player_position is not None})


_LINE_LABELS = {"hole": "hole numbers", "par": "par", "si": "stroke index", "ignore": "ignored"}
_PREFIX_LABELS = {
    "yards": "tee lengths",
    "player_name": "player {n} name",
    "hcp": "player {n} handicap",
    "score": "player {n} score",
    "points": "player {n} stableford points",
}


def _describe_line(role: str) -> str:
    if role in _LINE_LABELS:
        return _LINE_LABELS[role]
    prefix, _, suffix = role.partition(":")
    return _PREFIX_LABELS.get(prefix, role).format(n=suffix)


def _describe_positions(positions: Sequence[str]) -> str:
    parts: list[str] = []
    holes = [h for h in (hole_of(p) for p in positions) if h is not None]
    for role in positions:
        if hole_of(role) is not None:
            if role == f"h{holes[0]}":
                parts.append(f"holes {holes[0]}-{holes[-1]}" if len(holes) > 1 else f"hole {holes[0]}")
            continue
        if role != "blank":
            parts.append(role.upper() if role in ("out", "in", "total", "net") else role)
    return ", ".join(parts)


def summarize(defn: Definition) -> str:
    """Plain-text template summary sent to the vision model."""
    lines_out: list[str] = []
    for idx, grid in enumerate(defn.get("grids", []), start=1):
        across = grid.get("orientation", GridOrientation.HOLES_ACROSS) == GridOrientation.HOLES_ACROSS
        line_word, pos_word = ("rows", "columns") if across else ("columns", "rows")
        label = "holes across" if across else "holes down"
        described = ", ".join(_describe_line(r) for r in grid["lines"])
        lines_out.append(f"Grid {idx} ({label}): {line_word} = {described}; {pos_word} = {_describe_positions(grid['positions'])}")
    for fld in defn.get("fields", []):
        lines_out.append(f"Field {fld['key']} ({fld['type']})")
    return "\n".join(lines_out)


def assign_words(word_boxes: Sequence[Box], cell_boxes: Sequence[Box], min_iou: float = 0.3) -> dict[int, list[int]]:
    """Assign each word to one cell: centre-in-box (best IoU among those), else IoU >= min_iou."""
    assigned: dict[int, list[int]] = {}
    for w_idx, word in enumerate(word_boxes):
        centre = word.center
        containing = [c for c, box in enumerate(cell_boxes) if contains_point(box, centre)]
        candidates = containing or [c for c, box in enumerate(cell_boxes) if iou(word, box) >= min_iou]
        if not candidates:
            continue
        best = max(candidates, key=lambda c: iou(word, cell_boxes[c]))
        assigned.setdefault(best, []).append(w_idx)
    return assigned
