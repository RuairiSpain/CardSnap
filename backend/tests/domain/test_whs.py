from decimal import Decimal
from fractions import Fraction

from app.domain import whs


def test_round_half_up_away_from_zero() -> None:
    cases = [
        (Decimal("2.5"), 3),
        (Decimal("-2.5"), -3),
        (Decimal("2.4999"), 2),
        (Decimal("-2.4"), -2),
        (Fraction(7, 2), 4),
        (Fraction(-7, 2), -4),
        (0, 0),
        (Decimal("0.5"), 1),
        (Decimal("-0.5"), -1),
    ]
    for value, expected in cases:
        assert whs.round_half_up(value) == expected, (value, expected)


def test_round_half_up_1dp() -> None:
    assert whs.round_half_up_1dp(Fraction(1, 20)) == Decimal("0.1")
    assert whs.round_half_up_1dp(Fraction(-1, 20)) == Decimal("-0.1")
    assert whs.round_half_up_1dp(Decimal("36.05")) == Decimal("36.1")
    assert whs.round_half_up_1dp(Decimal("11.127")) == Decimal("11.1")


def test_course_handicap_vectors() -> None:
    # (HI, slope, CR, par) -> CH ; formula round_half_up(HI*Slope/113 + (CR-Par))
    vectors = [
        (Decimal("12.4"), 131, Decimal("72.1"), 72, 14),  # 14.475 -> 14
        (Decimal("18.2"), 125, Decimal("70.5"), 72, 19),  # 20.13 - 1.5 = 18.63 -> 19
        (Decimal("0.0"), 113, Decimal("72.0"), 72, 0),
        (Decimal("54.0"), 155, Decimal("74.0"), 72, 76),  # 74.07 + 2 = 76.07
        (Decimal("-2.5"), 125, Decimal("71.0"), 72, -4),  # plus handicap: -2.765 - 1 = -3.765 -> -4
        (Decimal("-0.4"), 113, Decimal("72.0"), 72, 0),  # -0.4 -> 0
        (Decimal("-1.5"), 113, Decimal("72.0"), 72, -2),  # -1.5 -> -2 (away from zero)
    ]
    for hi, slope, cr, par, expected in vectors:
        assert whs.course_handicap(hi, slope, cr, par) == expected, (hi, expected)


def test_nine_hole_ratings_and_course_handicap() -> None:
    assert whs.nine_hole_ratings(Decimal("72.1"), 131, None, None) == (Decimal("36.1"), 131)  # 36.05 -> 36.1
    assert whs.nine_hole_ratings(Decimal("72.1"), 131, Decimal("35.9"), 127) == (Decimal("35.9"), 127)
    # CH9 = round((HI/2) * Slope9/113 + (CR9 - Par9)) = 6.2*127/113 + (35.9 - 36) = 6.968 - 0.1 = 6.868 -> 7
    assert whs.course_handicap_nine(Decimal("12.4"), 127, Decimal("35.9"), 36) == 7


def test_playing_handicap() -> None:
    assert whs.playing_handicap(15, 95) == 14  # 14.25
    assert whs.playing_handicap(10, 95) == 10  # 9.5 -> 10
    assert whs.playing_handicap(-3, 95) == -3  # -2.85
    assert whs.playing_handicap(-10, 85) == -9  # -8.5 -> -9 (away from zero)
    assert whs.playing_handicap(40, 100) == 40


def test_si_ranks_for_nine_holes() -> None:
    assert whs.si_ranks([7, 1, 13]) == [2, 1, 3]
    assert whs.si_ranks([2, 4, 6, 8, 10, 12, 14, 16, 18]) == [1, 2, 3, 4, 5, 6, 7, 8, 9]
    assert whs.si_ranks([3, 3, 1]) == [2, 3, 1]


def test_strokes_received_positive() -> None:
    sis = list(range(1, 19))
    alloc = whs.allocate_strokes(20, sis)
    assert alloc[0] == 2 and alloc[1] == 2 and alloc[2] == 1 and alloc[17] == 1
    assert sum(alloc) == 20


def test_strokes_received_more_than_36() -> None:
    sis = list(range(1, 19))
    alloc = whs.allocate_strokes(40, sis)
    assert alloc[:4] == [3, 3, 3, 3] and alloc[4] == 2
    assert sum(alloc) == 40
    assert sum(whs.allocate_strokes(54, sis)) == 54


def test_strokes_received_plus_handicap() -> None:
    sis = list(range(1, 19))
    alloc = whs.allocate_strokes(-2, sis)
    assert alloc[16] == -1 and alloc[17] == -1 and alloc[15] == 0
    assert sum(alloc) == -2
    alloc20 = whs.allocate_strokes(-20, sis)
    assert sum(alloc20) == -20 and alloc20[17] == -2 and alloc20[0] == -1


def test_strokes_received_nine_holes() -> None:
    back_nine_sis = [2, 4, 6, 8, 10, 12, 14, 16, 18]
    alloc = whs.allocate_strokes(5, back_nine_sis)
    assert alloc == [1, 1, 1, 1, 1, 0, 0, 0, 0]
    assert whs.allocate_strokes(-1, back_nine_sis) == [0, 0, 0, 0, 0, 0, 0, 0, -1]
    assert sum(whs.allocate_strokes(11, back_nine_sis)) == 11


def test_net_double_bogey_and_ags() -> None:
    assert whs.net_double_bogey(4, 1) == 7
    assert whs.net_double_bogey(3, -1) == 4
    holes = [(4, 1, 9), (4, 0, None), (3, 0, 3), (5, 2, 7)]
    # min(9, 7) + NDB 6 + 3 + min(7, 9)
    assert whs.adjusted_gross_score(holes) == 7 + 6 + 3 + 7


def test_score_differential() -> None:
    # (113/131) x (85 - 72.1 - 0) = 11.127 -> 11.1
    assert whs.score_differential(85, Decimal("72.1"), 131, 0) == Decimal("11.1")
    # PCC applies; negative differentials are rounded away from zero
    assert whs.score_differential(70, Decimal("72.1"), 131, 1) == Decimal("-2.7")
    # 9-hole: (113/129) x (42 - 36.0 - 0.5) = 4.818 -> 4.8
    assert whs.score_differential(42, Decimal("36.0"), 129, 1, nine_holes=True) == Decimal("4.8")
