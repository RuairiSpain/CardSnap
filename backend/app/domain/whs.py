"""World Handicap System maths (SPEC §4.1, ADR-0016). Exact arithmetic with Fraction/Decimal only."""

from __future__ import annotations

import math
from collections.abc import Sequence
from decimal import Decimal
from fractions import Fraction

Number = int | Decimal | Fraction

_HALF = Fraction(1, 2)


def _frac(x: Number) -> Fraction:
    return Fraction(x)


def round_half_up(x: Number) -> int:
    """Round to the nearest integer with .5 away from zero (+2.5 -> 3, -2.5 -> -3)."""
    f = _frac(x)
    magnitude = math.floor(abs(f) + _HALF)
    return magnitude if f >= 0 else -magnitude


def round_half_up_1dp(x: Number) -> Decimal:
    """Round to 1 decimal place with .05 away from zero."""
    tenths = round_half_up(_frac(x) * 10)
    return Decimal(tenths) / Decimal(10)


def course_handicap(handicap_index: Number, slope: int, course_rating: Number, par: int) -> int:
    """CH = round_half_up(HI x Slope / 113 + (CR - Par))."""
    return round_half_up(_frac(handicap_index) * slope / 113 + (_frac(course_rating) - par))


def nine_hole_ratings(
    course_rating: Number, slope: int, nine_course_rating: Number | None, nine_slope: int | None
) -> tuple[Decimal, int]:
    """Return (CR9, Slope9), falling back to CR/2 (1 dp, half-up) and the 18-hole slope."""
    source = _frac(nine_course_rating) if nine_course_rating is not None else _frac(course_rating) / 2
    cr9 = round_half_up_1dp(source)
    slope9 = nine_slope if nine_slope is not None else slope
    return cr9, slope9


def course_handicap_nine(handicap_index: Number, slope9: int, course_rating9: Number, par9: int) -> int:
    """CH9 = round_half_up((HI / 2) x Slope9 / 113 + (CR9 - Par9))."""
    return round_half_up(_frac(handicap_index) / 2 * slope9 / 113 + (_frac(course_rating9) - par9))


def playing_handicap(course_hcp: int, allowance_pct: int) -> int:
    """PH = round_half_up(CH x allowance / 100)."""
    return round_half_up(Fraction(course_hcp * allowance_pct, 100))


def si_ranks(stroke_indexes: Sequence[int]) -> list[int]:
    """1-based rank of each hole's stroke index among the holes played (ties broken by position)."""
    order = sorted(range(len(stroke_indexes)), key=lambda i: (stroke_indexes[i], i))
    ranks = [0] * len(stroke_indexes)
    for rank, idx in enumerate(order, start=1):
        ranks[idx] = rank
    return ranks


def strokes_received(playing_hcp: int, rank: int, holes: int) -> int:
    """Strokes received on a hole of the given SI rank among `holes` holes played."""
    if playing_hcp >= 0:
        base, rem = divmod(playing_hcp, holes)
        return base + (1 if rank <= rem else 0)
    plus = -playing_hcp
    base, rem = divmod(plus, holes)
    return -(base + (1 if rank > holes - rem else 0))


def allocate_strokes(playing_hcp: int, stroke_indexes: Sequence[int]) -> list[int]:
    """Strokes received for each hole, in the given hole order."""
    n = len(stroke_indexes)
    return [strokes_received(playing_hcp, rank, n) for rank in si_ranks(stroke_indexes)]


def net_double_bogey(par: int, strokes: int) -> int:
    return par + 2 + strokes


def adjusted_gross_score(holes: Sequence[tuple[int, int, int | None]]) -> int:
    """AGS = sum(min(gross, NDB)); a pickup (gross None) counts as NDB. Items are (par, strokes, gross)."""
    total = 0
    for par, strokes, gross in holes:
        ndb = net_double_bogey(par, strokes)
        total += ndb if gross is None else min(gross, ndb)
    return total


def score_differential(ags: int, course_rating: Number, slope: int, pcc: int, *, nine_holes: bool = False) -> Decimal:
    """(113 / Slope) x (AGS - CR - PCC), 1 dp half-up. 9-hole rounds use PCC/2 (with CR9/Slope9 passed in)."""
    pcc_term = Fraction(pcc, 2) if nine_holes else Fraction(pcc)
    value = Fraction(113, slope) * (ags - _frac(course_rating) - pcc_term)
    return round_half_up_1dp(value)
