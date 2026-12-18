"""Scratch/handicap boards, "thru" for cards in progress, live stroke play and competition phases (ADR-0029)."""

from __future__ import annotations

from dataclasses import replace
from datetime import date

from app.domain import leaderboard as lb
from app.domain.enums import (
    CompetitionFormat,
    CompetitionPhase,
    CompetitionStatus,
    LeaderboardType,
    PlayerStatus,
    ScoringBasis,
)
from app.domain.leaderboard import Entry, HoleScore
from app.domain.stableford import par_bogey, points

PAR = 4


def card(rid: str, grosses: list[int | None], ph: int = 0, *, in_progress: bool = False, pickups: tuple[int, ...] = ()) -> Entry:
    holes = []
    for i, g in enumerate(grosses):
        strokes = 1 if i < ph else 0
        holes.append(HoleScore(i + 1, PAR, g, strokes, points(PAR, strokes, g), par_bogey(PAR, strokes, g), pickup=i + 1 in pickups))
    complete = all(g is not None for g in grosses) and len(grosses) == 18
    gross = sum(g or 0 for g in grosses) if complete else None
    return Entry(rid, rid.upper(), PlayerStatus.OK, ph, tuple(holes), gross, gross - ph if gross is not None else None, in_progress=in_progress)


def test_basis_and_default_type() -> None:
    assert lb.basis_for(LeaderboardType.SCRATCH) is ScoringBasis.GROSS
    assert lb.basis_for(LeaderboardType.HANDICAP) is ScoringBasis.NET
    assert lb.default_type(ScoringBasis.GROSS) is LeaderboardType.SCRATCH
    assert lb.default_type(ScoringBasis.NET) is LeaderboardType.HANDICAP


def test_competition_phase() -> None:
    today = date(2026, 6, 1)
    assert lb.competition_phase(date(2026, 6, 2), CompetitionStatus.OPEN, today) is CompetitionPhase.UPCOMING
    assert lb.competition_phase(today, CompetitionStatus.OPEN, today) is CompetitionPhase.CURRENT
    assert lb.competition_phase(date(2026, 5, 1), CompetitionStatus.CLOSED, today) is CompetitionPhase.CURRENT
    assert lb.competition_phase(date(2026, 5, 1), CompetitionStatus.PUBLISHED, today) is CompetitionPhase.PAST


def test_holes_recorded_and_to_par() -> None:
    e = card("a", [5, None, 3] + [None] * 15, ph=2, in_progress=True, pickups=(2,))
    assert lb.holes_recorded(e) == 3
    assert lb.to_par(e, ScoringBasis.GROSS) == 0  # +1 and -1
    assert lb.to_par(e, ScoringBasis.NET) == -1  # strokes on hole 1 only (hole 2 has no score)
    assert lb.to_par(card("b", [None] * 18, in_progress=True), ScoringBasis.GROSS) is None


def test_scratch_and_handicap_boards_differ() -> None:
    low = card("low", [4] * 18, ph=0)  # gross 72, net 72
    high = card("high", [5] * 18, ph=18)  # gross 90, net 72
    scratch = lb.rank([low, high], CompetitionFormat.STROKE, lb.basis_for(LeaderboardType.SCRATCH), 18, None)
    assert [(r.entry.round_id, r.position_label, r.to_par) for r in scratch] == [("low", "1", 0), ("high", "2", 18)]
    handicap = lb.rank([low, high], CompetitionFormat.STROKE, lb.basis_for(LeaderboardType.HANDICAP), 18, None)
    # Net 72 each; count-back on the net last 9 (36 vs 45 - 9) is equal too -> a genuine tie.
    assert [r.position_label for r in handicap] == ["T1", "T1"]
    assert all(r.thru is None and r.to_par == 0 for r in handicap)


def test_live_stroke_play_ranks_on_to_par_with_thru() -> None:
    finished = card("fin", [4] * 17 + [5])  # +1, complete
    leader = card("lead", [3, 4, 4] + [None] * 15, in_progress=True)  # -1 thru 3
    level = card("lvl", [5, 4, 4, 4] + [None] * 14, in_progress=True)  # +1 thru 4 -> ties with fin
    waiting = card("wait", [None] * 18, in_progress=True)
    rows = lb.rank([finished, leader, level, waiting], CompetitionFormat.STROKE, ScoringBasis.GROSS, 18, None)
    got = [(r.entry.round_id, r.position_label, r.thru, r.to_par) for r in rows]
    assert got == [("lead", "1", 3, -1), ("fin", "T2", None, 1), ("lvl", "T2", 4, 1), ("wait", "-", 0, None)]
    assert rows[1].countback["last9"] == 37 and rows[2].countback["last9"] is None
    assert not rows[1].countback_decided


def test_stableford_in_progress_ties_on_points_and_countback_still_decides_finished_cards() -> None:
    a = card("a", [4] * 9 + [5] * 9)  # 27 points gross, worse back nine
    b = card("b", [5] * 9 + [4] * 9)  # 27 points, better back nine
    c = card("c", [4] * 9 + [3, 6, 6, 6, 6, 6, 6] + [None] * 2, in_progress=True)  # 18 + 3 points, thru 16
    rows = lb.rank([a, b, c], CompetitionFormat.STABLEFORD, ScoringBasis.GROSS, 18, None)
    assert [(r.entry.round_id, r.position_label) for r in rows] == [("b", "1"), ("a", "2"), ("c", "3")]
    assert rows[0].countback_decided and rows[2].thru == 16 and rows[2].points == 21
    same = card("d", [4] * 9 + [5] * 7 + [None] * 2, in_progress=True)  # 25 points; two more birdie-free pars below make 27
    same = replace(same, holes=tuple(replace(h, gross=4 if h.hole in (10, 11) else h.gross) for h in same.holes))
    tied = lb.rank([a, b, same], CompetitionFormat.STABLEFORD, ScoringBasis.GROSS, 18, None)
    # The in-progress card on 27 points could still win or lose the count-back, so all three share first place (and
    # the finished cards are not shown as "1" and "T2" while the third card on the same score is still out).
    assert [(r.entry.round_id, r.position_label) for r in tied] == [("b", "T1"), ("a", "T1"), ("d", "T1")]
    assert not any(r.countback_decided for r in tied)


def test_unranked_labels() -> None:
    nr = replace(card("n", [4] * 18), status=PlayerStatus.NO_RETURN)
    dq = replace(card("q", [4] * 18), status=PlayerStatus.DISQUALIFIED)
    started_nr = replace(card("s", [4] * 18, in_progress=True), status=PlayerStatus.NO_RETURN)
    assert lb.unranked_label(nr) == "NR" and lb.unranked_label(dq) == "DQ" and lb.unranked_label(started_nr) == "NR"
    assert lb.unranked_label(card("w", [None] * 18, in_progress=True)) == "-"
    incomplete = card("i", [4] * 17 + [None])
    rows = lb.rank([incomplete], CompetitionFormat.STROKE, ScoringBasis.GROSS, 18, None)
    assert rows[0].position_label == "NR" and rows[0].thru is None


def test_live_tie_is_transitive_and_countback_applies_once_the_score_has_no_card_in_progress() -> None:
    early = card("early", [5] + [4] * 17)  # +1, bogey on 1: better last nine
    late = card("late", [4] * 17 + [5])  # +1, bogey on 18
    out = card("out", [5, 4, 4, 4] + [None] * 14, in_progress=True)  # +1 thru 4
    lead = card("lead", [3] + [None] * 17, in_progress=True)  # -1 thru 1
    rows = lb.rank([late, early, out, lead], CompetitionFormat.STROKE, ScoringBasis.GROSS, 18, None)
    assert [(r.entry.round_id, r.position_label) for r in rows] == [("lead", "1"), ("early", "T2"), ("late", "T2"), ("out", "T2")]
    done = lb.rank([late, early], CompetitionFormat.STROKE, ScoringBasis.GROSS, 18, None)
    assert [(r.entry.round_id, r.position_label) for r in done] == [("early", "1"), ("late", "2")] and done[0].countback_decided
