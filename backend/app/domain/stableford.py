"""Stableford and par/bogey per-hole rules (SPEC §4.1)."""

from __future__ import annotations


def points(par: int, strokes: int, gross: int | None) -> int:
    """max(0, 2 + par - (gross - strokes)); a pickup (None) scores 0."""
    if gross is None:
        return 0
    return max(0, 2 + par - (gross - strokes))


def gross_from_points(par: int, strokes: int, written_points: int) -> int | None:
    """Derived gross for stableford-only cards: par + 2 + strokes - p for p > 0; p == 0 is a pickup (None)."""
    if written_points <= 0:
        return None
    return par + 2 + strokes - written_points


def par_bogey(par: int, strokes: int, gross: int | None) -> int:
    """+1 if net < par, 0 if equal, -1 if greater or pickup."""
    if gross is None:
        return -1
    net = gross - strokes
    if net < par:
        return 1
    return 0 if net == par else -1
