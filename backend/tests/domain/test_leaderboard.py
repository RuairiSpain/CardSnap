from decimal import Decimal
from fractions import Fraction

from app.domain import leaderboard as lb
from app.domain.enums import CompetitionFormat, Nine, PlayerStatus, ScoringBasis
from app.domain.leaderboard import Division, Entry, HoleScore
from app.domain.stableford import par_bogey, points

PAR = 4


def entry(rid: str, grosses: list[int | None], ph: int = 0, status: PlayerStatus = PlayerStatus.OK, start: int = 1) -> Entry:
    holes = []
    n = len(grosses)
    for i, g in enumerate(grosses):
        strokes = 1 if i < ph % n or ph >= n else 0
        holes.append(HoleScore(start + i, PAR, g, strokes, points(PAR, strokes, g), par_bogey(PAR, strokes, g)))
    gross_total = None if any(g is None for g in grosses) else sum(g or 0 for g in grosses)
    return Entry(rid, rid.upper(), status, ph, tuple(holes), gross_total, gross_total - ph if gross_total is not None else None)


def test_countback_segments() -> None:
    assert lb.countback_segments(18, None)[0] == ("last9", tuple(range(10, 19)))
    front = dict(lb.countback_segments(9, Nine.FRONT))
    assert front["last9"] == () and front["last6"] == (4, 5, 6, 7, 8, 9) and front["last1"] == (9,)
    back = dict(lb.countback_segments(9, Nine.BACK))
    assert back["last3"] == (16, 17, 18)


def test_stroke_gross_countback_decides() -> None:
    a = entry("a", [4] * 9 + [5] * 9)  # 81, back nine 45
    b = entry("b", [5] * 9 + [4] * 9)  # 81, back nine 36 -> wins
    c = entry("c", [4] * 18)
    rows = lb.rank([a, b, c], CompetitionFormat.STROKE, ScoringBasis.GROSS, 18, None)
    assert [r.entry.round_id for r in rows] == ["c", "b", "a"]
    assert [r.position_label for r in rows] == ["1", "2", "3"]
    assert rows[1].countback_decided and not rows[0].countback_decided and not rows[2].countback_decided
    assert rows[1].countback["last9"] == 36 and rows[1].par_bogey is None


def test_stroke_net_fractional_countback_and_ties() -> None:
    a = entry("a", [5] * 18, ph=9)
    b = entry("b", [5] * 18, ph=9)
    c = entry("c", [5] * 17 + [None], ph=9)
    d = entry("d", [4] * 18, ph=0, status=PlayerStatus.DISQUALIFIED)
    rows = lb.rank([a, b, c, d], CompetitionFormat.STROKE, ScoringBasis.NET, 18, None)
    assert [r.position_label for r in rows] == ["T1", "T1", "NR", "DQ"]
    assert rows[0].tied and rows[0].position == 1 and rows[1].position == 1
    assert rows[0].countback["last9"] == Fraction(45) - Fraction(9 * 9, 18)
    assert lb.format_countback(rows[0].countback["last9"]) == "40.5"
    assert rows[2].position is None and rows[2].countback["last9"] is None


def test_stroke_entry_without_total_is_not_ranked_first() -> None:
    complete = entry("a", [5] * 18, ph=9)
    no_net = Entry("x", "X", PlayerStatus.OK, None, complete.holes, 90, None)
    rows = lb.rank([no_net, complete], CompetitionFormat.STROKE, ScoringBasis.NET, 18, None)
    assert [(r.entry.round_id, r.position_label) for r in rows] == [("a", "1"), ("x", "NR")]
    gross_rows = lb.rank([no_net, complete], CompetitionFormat.STROKE, ScoringBasis.GROSS, 18, None)
    assert [r.position_label for r in gross_rows] == ["T1", "T1"]


def test_stableford_and_par_bogey_bases() -> None:
    a = entry("a", [4] * 18, ph=18)  # 3 points per hole net
    b = entry("b", [3] * 9 + [5] * 9, ph=0)
    rows = lb.rank([a, b], CompetitionFormat.STABLEFORD, ScoringBasis.NET, 18, None)
    assert rows[0].entry.round_id == "a" and rows[0].points == 54
    gross_rows = lb.rank([a, b], CompetitionFormat.STABLEFORD, ScoringBasis.GROSS, 18, None)
    assert gross_rows[0].entry.round_id == "a" and gross_rows[0].points == 36
    pb = lb.rank([a, b], CompetitionFormat.PAR_BOGEY, ScoringBasis.NET, 18, None)
    assert pb[0].entry.round_id == "a" and pb[0].par_bogey == 18
    pb_gross = lb.rank([a, b], CompetitionFormat.PAR_BOGEY, ScoringBasis.GROSS, 18, None)
    assert pb_gross[0].par_bogey == 0 and pb_gross[1].par_bogey == 0
    assert pb_gross[0].tied is False and pb_gross[0].countback_decided


def test_stableford_pickup_still_ranked_and_nine_holes() -> None:
    a = entry("a", [4, 4, 4, 4, 4, 4, 4, 4, None], start=10)
    b = entry("b", [4] * 9, start=10)
    rows = lb.rank([a, b], CompetitionFormat.STABLEFORD, ScoringBasis.NET, 9, Nine.BACK)
    assert [r.entry.round_id for r in rows] == ["b", "a"]
    assert rows[0].countback["last9"] is None and rows[0].countback["last1"] == 2


def test_format_countback() -> None:
    assert lb.format_countback(None) is None
    assert lb.format_countback(7) == 7
    assert lb.format_countback(Fraction(70, 2)) == 35
    assert lb.format_countback(Fraction(107, 3)) == "35.67"


def test_assign_division() -> None:
    divs = [Division("d2", Decimal("12.1"), Decimal("54"), 1), Division("d1", Decimal("-10"), Decimal("12.0"), 0)]
    assert lb.assign_division(Decimal("12.0"), divs) == "d1"
    assert lb.assign_division(Decimal("18.2"), divs) == "d2"
    assert lb.assign_division(None, divs) is None
    assert lb.assign_division(Decimal("60"), divs) is None
