from app.domain import scoring
from app.domain.enums import CellKind, ReconciliationIssue

FRONT = list(range(1, 10))
ALL = list(range(1, 19))


def _values(value: int = 4) -> dict[int, int | None]:
    return dict.fromkeys(ALL, value)


def test_segments() -> None:
    assert scoring.segment_holes(CellKind.OUT, ALL) == FRONT
    assert scoring.segment_holes(CellKind.POINTS_IN, ALL) == list(range(10, 19))
    assert scoring.segment_holes(CellKind.TOTAL, FRONT) == FRONT
    assert scoring.segment_sum(_values(), FRONT) == 36
    assert scoring.segment_sum(_values(), []) is None
    assert scoring.segment_sum({**_values(), 3: None}, FRONT) is None


def test_written_total() -> None:
    assert scoring.written_total(None) is None
    assert scoring.written_total("NR") is None
    assert scoring.written_total("36") == 36
    assert scoring.written_total("3a") is None


def test_gross_checks_match_and_mismatch() -> None:
    checks = scoring.gross_checks({CellKind.OUT: "36", CellKind.IN: "37", CellKind.TOTAL: "72"}, _values(), ALL)
    assert checks[CellKind.OUT].match is True
    assert checks[CellKind.IN].match is False
    assert checks[CellKind.TOTAL].match is False  # 36 + 37 != 72
    assert scoring.issues_of(checks) == [ReconciliationIssue.IN_MISMATCH, ReconciliationIssue.TOTAL_MISMATCH]


def test_cross_check_out_plus_in() -> None:
    values = {**_values(), 10: None}  # in segment n/a because of a pickup
    checks = scoring.gross_checks({CellKind.OUT: "36", CellKind.IN: "37", CellKind.TOTAL: "72"}, values, ALL)
    assert checks[CellKind.IN].match is None
    assert checks[CellKind.TOTAL].match is False  # 36 + 37 != 72
    assert scoring.issues_of(checks) == [ReconciliationIssue.TOTAL_MISMATCH]
    ok = scoring.gross_checks({CellKind.OUT: "36", CellKind.IN: "36", CellKind.TOTAL: "72"}, values, ALL)
    assert ok[CellKind.TOTAL].match is None and scoring.issues_of(ok) == []


def test_points_checks() -> None:
    checks = scoring.points_checks({CellKind.POINTS_TOTAL: "35"}, dict.fromkeys(ALL, 2), ALL)
    assert checks[CellKind.POINTS_TOTAL].match is False
    assert checks[CellKind.POINTS_OUT].present is False
    assert scoring.issues_of(checks) == [ReconciliationIssue.POINTS_TOTAL_MISMATCH]


def test_reconciliation_signals() -> None:
    checks = scoring.gross_checks({CellKind.OUT: "36", CellKind.IN: "40"}, _values(), ALL)
    assert scoring.hole_reconciliation(3, checks, ALL) == 1.0
    assert scoring.hole_reconciliation(12, checks, ALL) == 0.0
    none = scoring.gross_checks({}, _values(), ALL)
    assert scoring.hole_reconciliation(3, none, ALL) == 0.5
    assert scoring.total_reconciliation(None) == 0.5
    assert scoring.total_reconciliation(checks[CellKind.TOTAL]) == 0.5
    assert scoring.total_reconciliation(checks[CellKind.OUT]) == 1.0
    assert scoring.total_reconciliation(checks[CellKind.IN]) == 0.0
