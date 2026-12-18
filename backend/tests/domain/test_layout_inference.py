from app.domain import layout_inference as li
from app.domain.layout_inference import LayoutCell, LayoutTable, TeeHint
from app.domain.template_geometry import Box, validate_definition

from tests.domain._helpers import raises


def make_table(rows: list[list[str]], x0: float = 0.05, y0: float = 0.2) -> LayoutTable:
    cells = []
    for r, row in enumerate(rows):
        for c, text in enumerate(row):
            cells.append(LayoutCell(r, c, text, Box(x0 + c * 0.07, y0 + r * 0.05, 0.07, 0.05)))
    return LayoutTable(len(rows), len(rows[0]), tuple(cells))


WHITE = "3f0c2a8e-1b7d-4c55-9a1e-6d2f8b9c0a11"
FRONT_ROWS = [
    ["Hole", *[str(i) for i in range(1, 10)], "Out", "Hcp", "Notes"],
    ["White", "402", "380", "150", "510", "390", "360", "170", "410", "520", "3292", "", ""],
    ["Par", "4", "4", "3", "5", "4", "4", "3", "4", "5", "36", "", ""],
    ["SI", "7", "11", "15", "1", "3", "17", "13", "5", "9", "", "", ""],
    ["Yellow", "380", "360", "140", "490", "370", "340", "160", "390", "500", "3130", "", ""],
    ["", "", "", "", "", "", "", "", "", "", "", "", ""],
    ["", "5", "", "", "", "", "", "", "", "", "", "", ""],
    ["Notes", "a", "b", "c", "d", "e", "f", "g", "h", "i", "", "", ""],
    ["", "", "", "", "", "", "", "", "", "", "", "", ""],
    ["", "", "", "", "", "", "", "", "", "", "", "", ""],
    ["", "", "", "", "", "", "", "", "", "", "", "", ""],
]


def test_infer_front_nine_table() -> None:
    table = make_table(FRONT_ROWS)
    defn = li.infer_definition([table], [TeeHint(WHITE, "White"), TeeHint("tee-red", "Ladies", "red")])
    grid = defn["grids"][0]
    assert grid["lines"][:5] == ["hole", f"yards:{WHITE}", "par", "si", "yards:unassigned"]
    assert grid["lines"][5:] == ["score:1", "score:2", "ignore", "score:3", "score:4", "ignore"]
    assert grid["positions"] == ["label", *[f"h{i}" for i in range(1, 10)], "out", "hcp", "blank"]
    assert grid["row_dividers"][0] == 0.0 and grid["row_dividers"][-1] == 1.0
    assert validate_definition(defn) == []


def test_infer_full_card_and_second_table() -> None:
    header = ["Hole", *[str(i) for i in range(1, 10)], "OUT", *[str(i) for i in range(10, 19)], "In", "Tot", "Net"]
    pars = ["Par", *["4"] * 9, "36", *["4"] * 9, "36", "72", ""]
    rows = [header, pars, [""] * len(header), [""] * len(header)]
    table = make_table(rows, x0=0.0)
    other = make_table([["Hole", *[str(i) for i in range(1, 10)]]], y0=0.7)
    tiny = LayoutTable(1, 1, ())
    defn = li.infer_definition([other, table, tiny])
    assert len(defn["grids"]) == 1
    positions = defn["grids"][0]["positions"]
    assert positions[10] == "out" and positions[11] == "h10" and positions[-3:] == ["in", "total", "net"]
    assert defn["grids"][0]["lines"] == ["hole", "par", "score:1", "score:2"]


def test_infer_two_disjoint_tables() -> None:
    front = make_table([["Hole", *[str(i) for i in range(1, 10)]], ["", *[""] * 9]])
    back = make_table([["Hole", *[str(i) for i in range(10, 19)]], ["", *[""] * 9]], y0=0.6)
    defn = li.infer_definition([front, back])
    assert [g["id"] for g in defn["grids"]] == ["g1", "g2"]


def test_infer_errors() -> None:
    raises(li.LayoutInferenceError, li.infer_definition, [])
    no_holes = make_table([["a", "b"], ["1", "2"]])
    raises(li.LayoutInferenceError, li.infer_definition, [no_holes])
    rows = [["Hole", *[str(i) for i in range(1, 10)]], ["x", *["1"] * 9]]
    table = make_table(rows)
    squashed = LayoutTable(table.row_count, table.column_count, tuple(LayoutCell(c.row, c.col, c.text, Box(0.1, 0.1, 0.05, 0.05)) for c in table.cells))
    raises(li.LayoutInferenceError, li.infer_definition, [squashed])


def test_helpers() -> None:
    assert li._hole_run(["1", "2", "3"]) == {}
    assert li._hole_run(["x", *[str(i) for i in range(10, 19)], "19"]) == {i: i + 9 for i in range(1, 10)}
    assert li._tee_for("", [TeeHint("t", "White")]) is None
    assert li._tee_for("RED", [TeeHint("t", "Ladies", "red")]) == "t"
    assert li._tee_for("White tees", [TeeHint("t", "White")]) == "t"
    assert li._tee_for("Blue", [TeeHint("t", "White")]) is None
    assert not li._is_par_row(["Par", "4", "9"], {1: 1, 2: 2})
    assert not li._is_si_row(["SI", "1", "x"], {1: 1, 2: 2})
    assert not li._is_si_row(["SI", "1", "1"], {1: 1, 2: 2})
    outside = LayoutTable(1, 2, (LayoutCell(0, 0, "a", Box(0, 0, 0.1, 0.1)), LayoutCell(5, 5, "b", Box(0, 0, 0.1, 0.1))))
    assert li._matrix(outside) == [["a", ""]]
