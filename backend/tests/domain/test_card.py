from decimal import Decimal

from app.domain import card
from app.domain.card import CardContext, HoleDef, PlayerInput, Ratings
from app.domain.enums import (
    CardHandicapMeaning,
    CellKind,
    HandicapSource,
    Nine,
    ReconciliationIssue,
    ScoreMode,
    WarningCode,
)

PARS = [4, 4, 3, 5, 4, 4, 3, 4, 5, 4, 4, 3, 5, 4, 4, 3, 4, 5]
SIS = [7, 11, 15, 1, 3, 17, 13, 5, 9, 8, 12, 16, 2, 4, 18, 14, 6, 10]
HOLES = tuple(HoleDef(n, p, s) for n, p, s in zip(range(1, 19), PARS, SIS, strict=True))
RATINGS = Ratings(Decimal("72.1"), 131, Decimal("36.0"), 129, Decimal("36.1"), 133)


def ctx(**kw: object) -> CardContext:
    base: dict[str, object] = {
        "holes": HOLES,
        "course_holes_count": 18,
        "holes_played": 18,
        "nine": None,
        "score_mode": ScoreMode.GROSS,
        "ratings": RATINGS,
        "allowance_pct": 95,
        "pcc": 0,
        "card_handicap_meaning": CardHandicapMeaning.PLAYING_HANDICAP,
    }
    base.update(kw)
    return CardContext(**base)  # type: ignore[arg-type]


def par_scores() -> dict[int, str]:
    return {n: str(p) for n, p in zip(range(1, 19), PARS, strict=True)}


def test_gross_round_with_golfer_record() -> None:
    totals = {CellKind.OUT: "36", CellKind.IN: "36", CellKind.TOTAL: "72"}
    res = card.compute_player(ctx(), PlayerInput(scores=par_scores(), totals=totals, golfer_hi=Decimal("12.4"), card_hcp="13"))
    assert res.handicap.source is HandicapSource.GOLFER_RECORD
    assert (res.handicap.course_handicap, res.handicap.playing_handicap) == (14, 13)
    assert res.gross_total == 72 and res.net_total == 59
    assert sum(h.strokes_received for h in res.holes) == 13
    assert res.points_total == 13 * 3 + 5 * 2
    assert res.par_bogey_total == 13
    assert res.adjusted_gross_score == 72
    assert res.score_differential == Decimal("-0.1")
    assert res.reconciles and res.issues == () and res.warnings == ()
    assert res.cell_signals[(CellKind.SCORE, 1)]["reconciliation"] == 1.0
    assert res.cell_signals[(CellKind.TOTAL, None)]["reconciliation"] == 1.0
    assert res.cell_signals[(CellKind.HCP, None)]["plausibility"] == 1.0
    assert res.holes[0].to_dict()["strokes_received"] == 1


def test_pickup_makes_net_null_and_ags_uses_ndb() -> None:
    scores = par_scores()
    scores[4] = "NR"
    scores[5] = "9"
    res = card.compute_player(ctx(), PlayerInput(scores=scores, golfer_hi=Decimal("12.4"), totals={CellKind.TOTAL: "NR"}))
    hole4 = res.holes[3]
    assert hole4.pickup and hole4.gross is None and hole4.points == 0 and hole4.par_bogey == -1 and hole4.net is None
    assert res.gross_total is None and res.net_total is None
    # hole 4: NDB = 5 + 2 + 1 ; hole 5: min(9, 4 + 2 + 1)
    assert res.adjusted_gross_score == 72 - 5 + 8 - 4 + 7
    assert res.checks[CellKind.TOTAL].match is None
    assert res.cell_signals[(CellKind.TOTAL, None)]["plausibility"] == 1.0
    assert res.cell_signals[(CellKind.SCORE, 4)]["plausibility"] == 1.0


def test_totals_mismatch_warning() -> None:
    res = card.compute_player(ctx(), PlayerInput(scores=par_scores(), totals={CellKind.OUT: "37", CellKind.NET: "60"}, card_hcp="10"))
    assert not res.reconciles
    assert res.issues == (ReconciliationIssue.OUT_MISMATCH,)
    assert WarningCode.TOTALS_MISMATCH in res.warnings
    assert res.cell_signals[(CellKind.NET, None)]["reconciliation"] == 0.5
    assert res.cell_signals[(CellKind.SCORE, 2)]["reconciliation"] == 0.0


def test_handicap_missing_and_mismatch() -> None:
    missing = card.compute_player(ctx(), PlayerInput(scores=par_scores()))
    assert missing.handicap.source is HandicapSource.NONE and missing.handicap.playing_handicap is None
    assert missing.warnings == (WarningCode.HANDICAP_MISSING,)
    assert missing.net_total == 72 and missing.adjusted_gross_score is None and missing.score_differential is None
    mismatch = card.compute_player(ctx(), PlayerInput(scores=par_scores(), golfer_hi=Decimal("12.4"), card_hcp="18"))
    assert WarningCode.HANDICAP_MISMATCH in mismatch.warnings
    ch_meaning = ctx(card_handicap_meaning=CardHandicapMeaning.COURSE_HANDICAP)
    ok_ch = card.compute_player(ch_meaning, PlayerInput(scores=par_scores(), golfer_hi=Decimal("12.4"), card_hcp="14"))
    assert ok_ch.warnings == ()
    hi_meaning = ctx(card_handicap_meaning=CardHandicapMeaning.HANDICAP_INDEX)
    bad_hi = card.compute_player(hi_meaning, PlayerInput(scores=par_scores(), golfer_hi=Decimal("12.4"), card_hcp="12.5"))
    assert WarningCode.HANDICAP_MISMATCH in bad_hi.warnings
    no_ratings = card.compute_player(ctx(ratings=None), PlayerInput(scores=par_scores(), golfer_hi=Decimal("12.4"), card_hcp="99"))
    assert no_ratings.warnings == () and no_ratings.handicap.course_handicap is None


def test_card_handicap_meanings_and_manual() -> None:
    ph = card.compute_player(ctx(), PlayerInput(scores=par_scores(), card_hcp="+2"))
    assert ph.handicap.source is HandicapSource.CARD and ph.handicap.playing_handicap == -2
    assert ph.handicap.handicap_index is None and ph.adjusted_gross_score is None
    assert ph.net_total == 74
    ch = card.compute_player(ctx(card_handicap_meaning=CardHandicapMeaning.COURSE_HANDICAP), PlayerInput(scores=par_scores(), card_hcp="20"))
    assert (ch.handicap.course_handicap, ch.handicap.playing_handicap) == (20, 19)
    hi = card.compute_player(ctx(card_handicap_meaning=CardHandicapMeaning.HANDICAP_INDEX), PlayerInput(scores=par_scores(), card_hcp="12.4"))
    assert hi.handicap.handicap_index == Decimal("12.4") and hi.handicap.course_handicap == 14
    assert hi.adjusted_gross_score == 72
    manual = card.compute_player(ctx(), PlayerInput(scores=par_scores(), manual_hi=Decimal("-1.0"), golfer_hi=Decimal("30")))
    assert manual.handicap.source is HandicapSource.MANUAL and manual.handicap.playing_handicap == -1


def test_more_than_36_strokes() -> None:
    res = card.compute_player(ctx(allowance_pct=100), PlayerInput(scores=par_scores(), golfer_hi=Decimal("40.0")))
    assert res.handicap.course_handicap == 46
    assert sum(h.strokes_received for h in res.holes) == 46
    assert max(h.strokes_received for h in res.holes) == 3


def test_stableford_points_card() -> None:
    points = dict.fromkeys(range(1, 19), "2")
    points[1] = "0"
    points[2] = "x"
    points[3] = "4"
    res = card.compute_player(
        ctx(score_mode=ScoreMode.STABLEFORD_POINTS),
        PlayerInput(points=points, card_hcp="0", totals={CellKind.POINTS_TOTAL: "36"}),
    )
    assert res.holes[0].pickup and res.holes[1].pickup
    assert res.holes[2].gross == 1 and res.holes[2].points == 4
    assert res.points_total == 2 * 15 + 4
    assert res.checks[CellKind.POINTS_TOTAL].match is False
    assert res.cell_signals[(CellKind.POINTS, 3)]["reconciliation"] == 0.0


def test_stableford_agreement_signal() -> None:
    points = dict.fromkeys(range(1, 19), "3")
    points[6] = "2"
    points[7] = ""
    res = card.compute_player(ctx(), PlayerInput(scores=par_scores(), points=points, golfer_hi=Decimal("12.4")))
    by_si_le_13 = [h for h in res.holes if h.strokes_received == 1][0].hole
    assert res.cell_signals[(CellKind.SCORE, by_si_le_13)]["stableford_agreement"] == 1.0
    assert res.cell_signals[(CellKind.POINTS, 6)]["stableford_agreement"] == 1.0  # SI 17: no stroke, 2 points
    assert res.cell_signals[(CellKind.POINTS, 7)]["stableford_agreement"] is None
    unknown = card.compute_player(ctx(), PlayerInput(scores=par_scores(), points=points))
    assert unknown.cell_signals[(CellKind.SCORE, 1)]["stableford_agreement"] is None


def test_back_nine_round() -> None:
    scores = {n: str(p) for n, p in zip(range(10, 19), PARS[9:], strict=True)}
    res = card.compute_player(
        ctx(holes_played=9, nine=Nine.BACK, pcc=1),
        PlayerInput(scores=scores, golfer_hi=Decimal("12.4"), totals={CellKind.IN: "36", CellKind.OUT: "36"}),
    )
    assert [h.hole for h in res.holes] == list(range(10, 19))
    # CH9 = round(6.2 * 133/113 + (36.1 - 36)) = round(7.397) = 7; PH = round(6.65) = 7
    assert (res.handicap.course_handicap, res.handicap.playing_handicap) == (7, 7)
    # (113/133) x (36 - 36.1 - 0.5) = -0.51 -> -0.5
    assert res.score_differential == Decimal("-0.5")
    assert res.checks[CellKind.IN].match is True and res.checks[CellKind.OUT].match is None
    assert res.cell_signals[(CellKind.OUT, None)]["plausibility"] == 0.0


def test_front_nine_and_nine_hole_course() -> None:
    front = card.compute_player(
        ctx(holes_played=9, nine=Nine.FRONT, ratings=Ratings(Decimal("72.1"), 131)),
        PlayerInput(scores=par_scores(), golfer_hi=Decimal("12.4")),
    )
    assert [h.hole for h in front.holes] == list(range(1, 10))
    # CR9 = 36.1 (36.05 rounded), slope 131: 6.2*131/113 + 0.1 = 7.29 -> 7
    assert front.handicap.course_handicap == 7
    nine_course = tuple(HoleDef(n, p, s) for n, p, s in zip(range(1, 10), PARS[:9], [1, 3, 5, 7, 9, 2, 4, 6, 8], strict=True))
    small = card.compute_player(
        ctx(holes=nine_course, course_holes_count=9, holes_played=9, ratings=Ratings(Decimal("35.5"), 120)),
        PlayerInput(scores=par_scores(), golfer_hi=Decimal("20.0")),
    )
    # 10 * 120/113 + (35.5 - 36) = 10.12 -> 10
    assert small.handicap.course_handicap == 10
    assert len(small.holes) == 9


def test_zero_gross_is_pickup_and_no_holes() -> None:
    scores = par_scores()
    scores[1] = "0"
    res = card.compute_player(ctx(), PlayerInput(scores=scores, card_hcp="5"))
    assert res.holes[0].pickup
    empty = card.compute_player(ctx(holes=()), PlayerInput())
    assert empty.gross_total is None and empty.points_total == 0


def test_detect_score_mode() -> None:
    assert card.detect_score_mode([{1: "4"}], [{1: "2"}]) is ScoreMode.GROSS
    assert card.detect_score_mode([{1: ""}], [{1: "2"}]) is ScoreMode.STABLEFORD_POINTS
    assert card.detect_score_mode([], []) is ScoreMode.GROSS
