from decimal import Decimal

from app.domain.enums import CellKind
from app.domain.values import (
    format_hcp,
    is_pickup,
    is_valid_edit,
    normalize_hcp,
    normalize_value,
    parse_hcp,
    parse_int,
)


def test_normalize_numeric() -> None:
    cases = {
        " 5 ": "5",
        "O": "O",  # letters alone are not mapped
        "1O": "10",
        "l2": "12",
        "S": "S",
        "4S": "45",
        "4.": "4",
        "05": "5",
        "nr": "NR",
        "x": "X",
        "\u2014": "-",
        "\u2013": "-",
        "_": "-",
        "": "",
        "A3": "A3",
    }
    for raw, expected in cases.items():
        assert normalize_value(raw, CellKind.SCORE) == expected, (raw, expected)
    assert normalize_value(None, CellKind.SCORE) is None


def test_normalize_text_and_hcp_kinds() -> None:
    assert normalize_value("  John   Smith ", CellKind.NAME) == "John Smith"
    assert normalize_value("+2.3", CellKind.HCP) == "+2.3"


def test_normalize_hcp() -> None:
    cases = {
        "+2.3": "+2.3",
        "-2.3": "+2.3",
        "12": "12",
        "12.0": "12",
        "12,4": "12.4",
        "1O": "10",
        "+0": "0",
        "NR": "",
        "": "",
        "abc": "ABC",
        " 08.5 ": "8.5",
    }
    for raw, expected in cases.items():
        assert normalize_hcp(raw) == expected, (raw, expected)


def test_pickup_and_parse() -> None:
    for token in ["", " ", "NR", "nr", "-", "x", "X"]:
        assert is_pickup(token)
    assert not is_pickup("5")
    assert not is_pickup(None)
    assert parse_int("12") == 12
    assert parse_int(" 7 ") == 7
    assert parse_int("NR") is None
    assert parse_int(None) is None


def test_parse_and_format_hcp() -> None:
    assert parse_hcp("+2.3") == Decimal("-2.3")
    assert parse_hcp("12") == Decimal("12.0")
    assert parse_hcp("12.4") == Decimal("12.4")
    assert parse_hcp("bad") is None
    assert parse_hcp(None) is None
    assert format_hcp(Decimal("-2.3")) == "+2.3"
    assert format_hcp(Decimal("12.0")) == "12"
    assert format_hcp(Decimal("12.4")) == "12.4"


def test_edit_validation() -> None:
    assert is_valid_edit(CellKind.SCORE, "5")
    assert is_valid_edit(CellKind.SCORE, "")
    assert is_valid_edit(CellKind.POINTS, "NR")
    assert not is_valid_edit(CellKind.SCORE, "1234")
    assert not is_valid_edit(CellKind.TOTAL, "a")
    assert is_valid_edit(CellKind.HCP, "+2.3")
    assert is_valid_edit(CellKind.HCP, "")
    assert not is_valid_edit(CellKind.HCP, "-2")
    assert is_valid_edit(CellKind.NAME, "Ana López")
    assert not is_valid_edit(CellKind.DATE, "x" * 81)
