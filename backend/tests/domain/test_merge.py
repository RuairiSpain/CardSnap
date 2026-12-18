from app.domain import merge
from app.domain.enums import CellKind
from app.domain.merge import RawCell

ALL = list(range(1, 10))


def _plaus(v: str) -> float:
    return 0.0 if v == "99" else 1.0


def _recon(v: str) -> float:
    return 1.0 if v == "5" else 0.5


def test_merge_value_rules() -> None:
    assert merge.merge_value(RawCell(None, None), _plaus, _recon) == ""
    assert merge.merge_value(RawCell("4", None), _plaus, _recon) == "4"
    assert merge.merge_value(RawCell(None, "4"), _plaus, _recon) == "4"
    assert merge.merge_value(RawCell("4", "4"), _plaus, _recon) == "4"
    assert merge.merge_value(RawCell("99", "4"), _plaus, _recon) == "4"  # plausibility
    assert merge.merge_value(RawCell("4", "99"), _plaus, _recon) == "4"
    assert merge.merge_value(RawCell("5", "6"), _plaus, _recon) == "5"  # reconciliation
    assert merge.merge_value(RawCell("6", "7", 0.95), _plaus, _recon) == "6"  # strong OCR
    assert merge.merge_value(RawCell("6", "7", 0.5), _plaus, _recon) == "7"  # vision wins remaining ties
    assert merge.merge_value(RawCell("6", "7"), _plaus, _recon) == "7"
    assert merge.merge_value(RawCell("", "44"), _plaus, _recon) == "44"  # blank OCR loses to a read value
    assert merge.merge_value(RawCell("5", ""), _plaus, _recon) == "5"
    assert merge.merge_value(RawCell("99", ""), _plaus, _recon) == ""  # ...unless that value is implausible


def test_merge_player_row_uses_totals() -> None:
    pars = dict.fromkeys(ALL, 4)
    cells: dict[tuple[CellKind, int | None], RawCell] = {(CellKind.SCORE, h): RawCell("4", "4") for h in ALL}
    cells[(CellKind.SCORE, 3)] = RawCell("5", "6")  # written OUT 37 -> 5 reconciles
    cells[(CellKind.OUT, None)] = RawCell("37", "37")
    cells[(CellKind.POINTS, 1)] = RawCell("2", "9")
    cells[(CellKind.POINTS_TOTAL, None)] = RawCell("2", "3")
    cells[(CellKind.NAME, None)] = RawCell("Ann", "Anne")
    cells[(CellKind.HCP, None)] = RawCell("12", None)
    merged = merge.merge_player_row(cells, pars, ALL)
    assert merged[(CellKind.SCORE, 3)] == "5"
    assert merged[(CellKind.POINTS, 1)] == "2"
    assert merged[(CellKind.POINTS_TOTAL, None)] == "3"  # no reconciliation possible -> vision
    assert merged[(CellKind.NAME, None)] == "Anne"
    assert merged[(CellKind.HCP, None)] == "12"


def test_row_reconciliation_variants() -> None:
    row = {(CellKind.SCORE, h): "4" for h in ALL}
    row[(CellKind.TOTAL, None)] = "36"
    assert merge.row_reconciliation(row, (CellKind.SCORE, 2), "4", ALL) == 1.0
    assert merge.row_reconciliation(row, (CellKind.SCORE, 2), "5", ALL) == 0.0
    assert merge.row_reconciliation(row, (CellKind.TOTAL, None), "36", ALL) == 1.0
    assert merge.row_reconciliation(row, (CellKind.TOTAL, None), "37", ALL) == 0.0
    assert merge.row_reconciliation(row, (CellKind.HCP, None), "12", ALL) == 0.5
    assert merge.row_reconciliation(row, (CellKind.NET, None), "30", ALL) == 0.5
