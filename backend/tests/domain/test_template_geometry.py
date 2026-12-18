import copy

from app.domain import template_geometry as tg
from app.domain.template_geometry import Box

from tests.domain._helpers import raises

GRID = {
    "id": "g1",
    "orientation": "holes_across",
    "box": {"x": 0.0, "y": 0.0, "w": 1.0, "h": 0.5},
    "row_dividers": [0.0, 0.25, 0.5, 0.75, 1.0],
    "col_dividers": [i / 13 for i in range(13)] + [1.0],
    "lines": ["hole", "par", "score:1", "points:1"],
    "positions": ["label", "h1", "h2", "h3", "h4", "h5", "h6", "h7", "h8", "h9", "out", "hcp", "total"],
}
DEFN = {
    "schema_version": 1,
    "fields": [
        {"id": "f1", "key": "date", "type": "date", "box": {"x": 0.7, "y": 0.6, "w": 0.2, "h": 0.05}},
        {"id": "f2", "key": "marker_signature", "type": "signature", "box": {"x": 0.1, "y": 0.9, "w": 0.3, "h": 0.05}},
        {"id": "f3", "key": "player_signature:1", "type": "signature", "box": {"x": 0.5, "y": 0.9, "w": 0.3, "h": 0.05}},
        {"id": "f4", "key": "custom:tee_time", "type": "text", "box": {"x": 0.1, "y": 0.7, "w": 0.1, "h": 0.05}},
    ],
    "grids": [GRID],
}


def test_box_helpers() -> None:
    a = Box(0, 0, 0.5, 0.5)
    b = Box(0.25, 0.25, 0.5, 0.5)
    assert a.x2 == 0.5 and a.y2 == 0.5 and a.area == 0.25 and a.center == (0.25, 0.25)
    assert tg.intersection_area(a, b) == 0.0625
    assert round(tg.iou(a, b), 4) == round(0.0625 / (0.5 - 0.0625), 4)
    assert tg.overlap(a, b) == 0.25
    assert tg.iou(Box(0, 0, 0, 0), Box(0, 0, 0, 0)) == 0.0
    assert tg.overlap(Box(0, 0, 0, 0), a) == 0.0
    assert tg.intersection_area(a, Box(0.6, 0.6, 0.1, 0.1)) == 0.0
    assert tg.contains_point(a, (0.1, 0.1)) and not tg.contains_point(a, (0.6, 0.1))
    assert tg.union_box([a, b]) == Box(0, 0, 0.75, 0.75)
    bbox = tg.polygon_bbox([(0.1, 0.2), (0.3, 0.2), (0.3, 0.4)])
    assert (round(bbox.x, 6), round(bbox.y, 6), round(bbox.w, 6), round(bbox.h, 6)) == (0.1, 0.2, 0.2, 0.2)
    assert Box.from_mapping({"x": 0.1, "y": 0.2, "w": 0.3, "h": 0.4}).to_dict() == {"x": 0.1, "y": 0.2, "w": 0.3, "h": 0.4}


def test_homography() -> None:
    assert tg.apply_homography(tg.IDENTITY, (0.3, 0.4)) == (0.3, 0.4)
    translate = [[1, 0, 0.1], [0, 1, 0.2], [0, 0, 1]]
    assert tg.apply_homography(translate, (0.0, 0.0)) == (0.1, 0.2)
    perspective = [[1, 0, 0], [0, 1, 0], [0.5, 0, 1]]
    x, y = tg.apply_homography(perspective, (1.0, 1.0))
    assert abs(x - 1 / 1.5) < 1e-9 and abs(y - 1 / 1.5) < 1e-9
    raises(ValueError, tg.apply_homography, [[1, 0, 0], [0, 1, 0], [0, 0, 0]], (0.5, 0.5))
    poly = tg.box_to_polygon(translate, Box(0, 0, 0.1, 0.1))
    assert [tuple(round(v, 6) for v in p) for p in poly] == [(0.1, 0.2), (0.2, 0.2), (0.2, 0.3), (0.1, 0.3)]


def test_split_grid_across_and_down() -> None:
    cells = tg.split_grid(GRID)
    assert len(cells) == 4 * 13
    first = cells[0]
    assert first.line_role == "hole" and first.position_role == "label"
    down = dict(GRID, orientation="holes_down", row_dividers=GRID["col_dividers"], col_dividers=GRID["row_dividers"])
    cells_down = tg.split_grid(down)
    assert len(cells_down) == 52
    assert cells_down[1].line_role == "par" and cells_down[1].position_role == "label"
    short = dict(GRID, lines=["hole"])
    assert len(tg.split_grid(short)) == 13


def test_validate_valid_definition() -> None:
    assert tg.validate_definition(DEFN) == []


def test_validate_errors() -> None:
    bad = copy.deepcopy(DEFN)
    bad["fields"].append({"id": "f5", "key": "date", "type": "date", "box": {"x": 0.75, "y": 0.6, "w": 0.3, "h": 0.05}})
    bad["fields"].append({"id": "f6", "key": "player_name:7", "type": "text", "box": {"x": 0.0, "y": 0.95, "w": 0.05, "h": 0.04}})
    bad["fields"].append({"id": "f7", "key": "weird", "type": "text", "box": {"x": 0.0, "y": 0.8, "w": 0.05, "h": 0.04}})
    bad["fields"].append({"id": "f8", "key": "date", "type": "colour", "box": {"x": 0.0, "y": 0.85, "w": 0.05, "h": 0.04}})
    grid = bad["grids"][0]
    grid["row_dividers"] = [0.0, 0.5, 0.4, 1.0]
    grid["col_dividers"] = [0.1, 1.0]
    grid["lines"] = ["hole", "score:5", "foo", "score:1"]
    grid["positions"] = ["label", "h1", "h1", "zz"]
    grid["box"] = {"x": 0.5, "y": 0.5, "w": 0.6, "h": 0.1}
    codes = {(i.code, i.path) for i in tg.validate_definition(bad)}
    assert ("box_out_of_bounds", "fields[4].box") in codes
    assert ("fields_overlap", "fields[4].box") in codes
    assert ("player_out_of_range", "fields[5].key") in codes
    assert ("role_unknown", "fields[6].key") in codes
    assert ("role_unknown", "fields[7].key") in codes
    assert ("box_out_of_bounds", "grids[0].box") in codes
    assert ("dividers_invalid", "grids[0].row_dividers") in codes
    assert ("dividers_invalid", "grids[0].col_dividers") in codes
    assert ("roles_count_mismatch", "grids[0]") in codes
    assert ("player_out_of_range", "grids[0].lines[1]") in codes
    assert ("role_unknown", "grids[0].lines[2]") in codes
    assert ("role_unknown", "grids[0].positions[3]") in codes
    assert ("too_few_holes", "grids[0].lines[3]") in codes
    assert ("duplicate_hole", "grids[0].positions[2]") in codes
    assert tg.ValidationIssue("x", "y").to_dict() == {"code": "x", "path": "y"}


def test_validate_duplicate_across_grids_and_down() -> None:
    defn = {"fields": [], "grids": [GRID, dict(GRID, id="g2")]}
    codes = [i.code for i in tg.validate_definition(defn)]
    assert codes.count("duplicate_hole") == 18  # 9 score + 9 points holes repeated
    down = dict(GRID, orientation="holes_down", row_dividers=GRID["col_dividers"], col_dividers=GRID["row_dividers"])
    assert tg.validate_definition({"grids": [down]}) == []


def test_cell_specs_and_priorities() -> None:
    defn = copy.deepcopy(DEFN)
    specs = {s.key: s for s in tg.cell_specs(defn)}
    assert "1:score:1:" in specs and "1:score:9:" in specs
    assert "1:out:0:" in specs and "1:total:0:" in specs and "1:hcp:0:" in specs
    assert "1:points:3:" in specs and "1:points_out:0:" in specs and "1:points_total:0:" in specs
    assert "1:name:0:" in specs  # from label position
    assert "0:date:0:date" in specs and "0:marker_signature:0:marker_signature" in specs
    assert "1:player_signature:0:player_signature:1" in specs
    assert "0:text:0:custom:tee_time" in specs
    label_box = specs["1:name:0:"].box
    # a player_name line beats the label position, and a field beats the line
    defn["grids"][0]["lines"] = ["player_name:1", "par", "score:1", "hcp:1"]
    defn["grids"][0]["positions"][-1] = "blank"
    specs2 = {s.key: s for s in tg.cell_specs(defn)}
    assert specs2["1:name:0:"].box != label_box
    assert specs2["1:hcp:0:"].box.w > 0.5
    defn["fields"].append({"id": "f9", "key": "player_name:1", "type": "text", "box": {"x": 0.0, "y": 0.8, "w": 0.05, "h": 0.04}})
    defn["fields"].append({"id": "fa", "key": "competition_name", "type": "text", "box": {"x": 0.3, "y": 0.8, "w": 0.05, "h": 0.04}})
    specs3 = {s.key: s for s in tg.cell_specs(defn)}
    assert specs3["1:name:0:"].box == Box(0.0, 0.8, 0.05, 0.04)
    assert "0:text:0:competition_name" in specs3
    assert tg.players_in(defn) == [1]
    assert tg.cell_key(None, "date", None, "date") == "0:date:0:date"


def test_grid_cell_specs_ignored_positions() -> None:
    grid = dict(GRID, lines=["hole", "score:2", "points:2", "si"], positions=["blank", *GRID["positions"][1:-1], "net"])
    keys = {s.key for s in tg.cell_specs({"grids": [grid]})}
    assert "2:net:0:" in keys
    assert not any(k.startswith("2:name") for k in keys)
    assert "2:points:1:" in keys


def test_summarize() -> None:
    text = tg.summarize(DEFN)
    assert "Grid 1 (holes across): rows = hole numbers, par, player 1 score, player 1 stableford points" in text
    assert "columns = label, holes 1-9, OUT, hcp, TOTAL" in text
    assert "Field date (date)" in text
    down = dict(GRID, orientation="holes_down", lines=["si", "yards:unassigned", "hcp:2", "ignore"], positions=["h1", *["blank"] * 12])
    text_down = tg.summarize({"grids": [down]})
    assert "columns = stroke index, tee lengths, player 2 handicap, ignored; rows = hole 1" in text_down


def test_assign_words() -> None:
    cells = [Box(0, 0, 0.1, 0.1), Box(0.1, 0, 0.1, 0.1)]
    words = [Box(0.02, 0.02, 0.02, 0.02), Box(0.09, 0.0, 0.1, 0.1), Box(0.5, 0.5, 0.1, 0.1), Box(0.19, 0.0, 0.1, 0.1)]
    assigned = tg.assign_words(words, cells)
    assert assigned[0] == [0]
    assert 1 in assigned[1]
    assert all(2 not in v for v in assigned.values())
    shifted = [Box(0.0, -0.051, 0.1, 0.1)]
    assert tg.assign_words(shifted, cells) == {0: [0]}
