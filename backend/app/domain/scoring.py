"""Written totals reconciliation (SPEC §4.3)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from app.domain.enums import GROSS_TOTAL_KINDS, POINTS_TOTAL_KINDS, CellKind, ReconciliationIssue
from app.domain.values import is_pickup, parse_int

ISSUES: dict[CellKind, ReconciliationIssue] = {
    CellKind.OUT: ReconciliationIssue.OUT_MISMATCH,
    CellKind.IN: ReconciliationIssue.IN_MISMATCH,
    CellKind.TOTAL: ReconciliationIssue.TOTAL_MISMATCH,
    CellKind.POINTS_OUT: ReconciliationIssue.POINTS_OUT_MISMATCH,
    CellKind.POINTS_IN: ReconciliationIssue.POINTS_IN_MISMATCH,
    CellKind.POINTS_TOTAL: ReconciliationIssue.POINTS_TOTAL_MISMATCH,
}
_FIRST_NINE = frozenset(range(1, 10))
_SECOND_NINE = frozenset(range(10, 19))


def segment_holes(kind: CellKind, played: Sequence[int]) -> list[int]:
    if kind in (CellKind.OUT, CellKind.POINTS_OUT):
        return [h for h in played if h in _FIRST_NINE]
    if kind in (CellKind.IN, CellKind.POINTS_IN):
        return [h for h in played if h in _SECOND_NINE]
    return list(played)


def segment_sum(values: Mapping[int, int | None], holes: Sequence[int]) -> int | None:
    """Sum over the holes; None (n/a) when the segment is empty or contains a pickup."""
    if not holes:
        return None
    total = 0
    for hole in holes:
        value = values.get(hole)
        if value is None:
            return None
        total += value
    return total


@dataclass(frozen=True)
class TotalCheck:
    kind: CellKind
    present: bool
    written: int | None
    computed: int | None
    match: bool | None


def written_total(raw: str | None) -> int | None:
    if raw is None or is_pickup(raw):
        return None
    return parse_int(raw)


def check_totals(
    written: Mapping[CellKind, str],
    values: Mapping[int, int | None],
    played: Sequence[int],
    kinds: tuple[CellKind, CellKind, CellKind],
) -> dict[CellKind, TotalCheck]:
    """Compare written totals (out/in/total family given by `kinds`) with computed segment sums."""
    checks: dict[CellKind, TotalCheck] = {}
    for kind in kinds:
        present = kind in written
        w = written_total(written.get(kind))
        c = segment_sum(values, segment_holes(kind, played))
        match = (w == c) if w is not None and c is not None else None
        checks[kind] = TotalCheck(kind, present, w, c, match)
    first, second, total = (checks[k] for k in kinds)
    if first.written is not None and second.written is not None and total.written is not None:
        if first.written + second.written != total.written:
            checks[total.kind] = TotalCheck(total.kind, True, total.written, total.computed, False)
    return checks


def gross_checks(written: Mapping[CellKind, str], values: Mapping[int, int | None], played: Sequence[int]) -> dict[CellKind, TotalCheck]:
    return check_totals(written, values, played, (CellKind.OUT, CellKind.IN, CellKind.TOTAL))


def points_checks(written: Mapping[CellKind, str], values: Mapping[int, int | None], played: Sequence[int]) -> dict[CellKind, TotalCheck]:
    return check_totals(written, values, played, (CellKind.POINTS_OUT, CellKind.POINTS_IN, CellKind.POINTS_TOTAL))


def issues_of(checks: Mapping[CellKind, TotalCheck]) -> list[ReconciliationIssue]:
    order = (*GROSS_TOTAL_KINDS, *POINTS_TOTAL_KINDS)
    return [ISSUES[k] for k in order if k in checks and checks[k].match is False]


def hole_reconciliation(hole: int, checks: Mapping[CellKind, TotalCheck], played: Sequence[int]) -> float:
    """1 if all written segments containing the hole reconcile, 0 if one mismatches, 0.5 if none covers it."""
    results = [c.match for c in checks.values() if c.match is not None and hole in segment_holes(c.kind, played)]
    if not results:
        return 0.5
    return 0.0 if False in results else 1.0


def total_reconciliation(check: TotalCheck | None) -> float:
    if check is None or check.match is None:
        return 0.5
    return 1.0 if check.match else 0.0
