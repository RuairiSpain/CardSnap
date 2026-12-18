"""Competition ranking with count-back (SPEC §3.8 FR-7.2, §4.4) and scratch/handicap boards (SPEC §3.14, ADR-0029).

Scratch boards rank on gross (gross strokes, or Stableford/par-bogey results without handicap strokes); handicap boards
rank on net. Cards still being returned (`Entry.in_progress`) show "thru N"; in stroke play they are ranked live on
score to par and are never separated by count-back.

Count-back always uses the card's hole numbers (last 9 = holes 10-18, ...), also for 10th-tee and shotgun starts, as
the R&A / CONGU guidance recommends; net stroke-play segments deduct 1/2, 1/3, 1/6 and 1/18 of the playing handicap
(pro rata of the holes played for 9-hole rounds).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction

from app.domain import stableford
from app.domain.enums import (
    CompetitionFormat,
    CompetitionPhase,
    CompetitionStatus,
    LeaderboardType,
    Nine,
    PlayerStatus,
    ScoringBasis,
)

CountbackValue = int | Fraction


@dataclass(frozen=True)
class HoleScore:
    hole: int
    par: int
    gross: int | None
    strokes_received: int
    points: int
    par_bogey: int
    pickup: bool = False


@dataclass(frozen=True)
class Entry:
    round_id: str
    display_name: str
    status: PlayerStatus
    playing_handicap: int | None
    holes: tuple[HoleScore, ...]
    gross_total: int | None
    net_total: int | None
    extra: dict[str, object] = field(default_factory=dict)
    in_progress: bool = False


@dataclass(frozen=True)
class Row:
    entry: Entry
    position: int | None
    position_label: str
    tied: bool
    gross: int | None
    net: int | None
    points: int
    par_bogey: int | None
    countback: dict[str, CountbackValue | None]
    countback_decided: bool
    thru: int | None = None
    to_par: int | None = None


def countback_segments(holes_played: int, nine: Nine | None) -> list[tuple[str, tuple[int, ...]]]:
    """Last 9/6/3/1 holes by card hole number; 9-hole rounds use the last 6/3/1 of the nine played."""
    if holes_played >= 18:
        return [("last9", tuple(range(10, 19))), ("last6", tuple(range(13, 19))), ("last3", (16, 17, 18)), ("last1", (18,))]
    end = 18 if nine is Nine.BACK else 9
    return [
        ("last9", ()),
        ("last6", tuple(range(end - 5, end + 1))),
        ("last3", tuple(range(end - 2, end + 1))),
        ("last1", (end,)),
    ]


def holes_recorded(entry: Entry) -> int:
    """Holes with a score or a pickup: "thru N" for cards still in progress."""
    return sum(1 for h in entry.holes if h.gross is not None or h.pickup)


def to_par(entry: Entry, basis: ScoringBasis) -> int | None:
    """Strokes relative to par over the holes with a score (net subtracts the strokes received on those holes)."""
    played = [h for h in entry.holes if h.gross is not None]
    if not played:
        return None
    gross = sum((h.gross or 0) - h.par for h in played)
    return gross if basis is ScoringBasis.GROSS else gross - sum(h.strokes_received for h in played)


def basis_for(kind: LeaderboardType) -> ScoringBasis:
    return ScoringBasis.GROSS if kind is LeaderboardType.SCRATCH else ScoringBasis.NET


def default_type(basis: ScoringBasis) -> LeaderboardType:
    return LeaderboardType.SCRATCH if basis is ScoringBasis.GROSS else LeaderboardType.HANDICAP


def competition_phase(played_on: date, status: CompetitionStatus, today: date) -> CompetitionPhase:
    """upcoming: in the future; current: played but not yet published; past: published."""
    if played_on > today:
        return CompetitionPhase.UPCOMING
    return CompetitionPhase.PAST if status is CompetitionStatus.PUBLISHED else CompetitionPhase.CURRENT


def _live(entry: Entry) -> bool:
    return entry.in_progress and entry.status is PlayerStatus.OK and holes_recorded(entry) > 0


def _is_unranked(entry: Entry, fmt: CompetitionFormat, basis: ScoringBasis) -> bool:
    if entry.status is not PlayerStatus.OK:
        return True
    if entry.in_progress:
        return not _live(entry)
    if fmt is not CompetitionFormat.STROKE:
        return False
    # Stroke play needs a complete card and a total; a missing total must never rank as 0 (i.e. first).
    total = entry.gross_total if basis is ScoringBasis.GROSS else entry.net_total
    return total is None or any(h.gross is None for h in entry.holes)


def _hole_points(h: HoleScore, basis: ScoringBasis) -> int:
    return h.points if basis is ScoringBasis.NET else stableford.points(h.par, 0, h.gross)


def _hole_par_bogey(h: HoleScore, basis: ScoringBasis) -> int:
    return h.par_bogey if basis is ScoringBasis.NET else stableford.par_bogey(h.par, 0, h.gross)


def _segment_value(
    entry: Entry, holes: tuple[int, ...], fmt: CompetitionFormat, basis: ScoringBasis, holes_played: int
) -> CountbackValue | None:
    if not holes:
        return None
    selected = [h for h in entry.holes if h.hole in holes]
    if fmt is CompetitionFormat.STABLEFORD:
        return sum(_hole_points(h, basis) for h in selected)
    if fmt is CompetitionFormat.PAR_BOGEY:
        return sum(_hole_par_bogey(h, basis) for h in selected)
    gross = sum(h.gross or 0 for h in selected)
    if basis is ScoringBasis.GROSS:
        return gross
    return Fraction(gross) - Fraction((entry.playing_handicap or 0) * len(holes), holes_played)


def _primary(entry: Entry, fmt: CompetitionFormat, basis: ScoringBasis, live: bool) -> int:
    if fmt is CompetitionFormat.STABLEFORD:
        return sum(_hole_points(h, basis) for h in entry.holes)
    if fmt is CompetitionFormat.PAR_BOGEY:
        return sum(_hole_par_bogey(h, basis) for h in entry.holes)
    if live:
        return to_par(entry, basis) or 0
    total = entry.gross_total if basis is ScoringBasis.GROSS else entry.net_total
    return total if total is not None else 0


def format_countback(value: CountbackValue | None) -> int | str | None:
    """Integers stay ints; fractional net stroke values become strings ("35.5")."""
    if value is None:
        return None
    if isinstance(value, Fraction) and value.denominator != 1:
        dec = (Decimal(value.numerator) / Decimal(value.denominator)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        return format(dec.normalize(), "f")
    return int(value)


def unranked_label(entry: Entry) -> str:
    """DQ, NR (no return or an incomplete stroke-play card) or "-" for a card in progress without any score yet."""
    if entry.status is PlayerStatus.DISQUALIFIED:
        return "DQ"
    return "-" if entry.status is PlayerStatus.OK and entry.in_progress else "NR"


@dataclass(frozen=True)
class _Ranked:
    key: tuple[Fraction, ...]
    entry: Entry
    primary: int
    countback: dict[str, CountbackValue | None]

    def same_place(self, other: _Ranked, live_primaries: frozenset[int]) -> bool:
        """Equal after count-back. A card in progress cannot be separated by count-back, so every entry on the same
        primary score as a card in progress shares that place (tying only neighbours would not be transitive: two
        finished cards split by count-back must not end up at "1" and "T2" next to an in-progress card on the same
        score)."""
        if self.primary != other.primary:
            return False
        return self.primary in live_primaries or self.key == other.key


def rank(
    entries: Sequence[Entry],
    fmt: CompetitionFormat,
    basis: ScoringBasis,
    holes_played: int,
    nine: Nine | None,
) -> list[Row]:
    segments = countback_segments(holes_played, nine)
    higher_better = fmt is not CompetitionFormat.STROKE
    sign = -1 if higher_better else 1
    live = fmt is CompetitionFormat.STROKE and any(_live(e) for e in entries)
    ranked: list[_Ranked] = []
    unranked: list[Entry] = []
    for entry in entries:
        if _is_unranked(entry, fmt, basis):
            unranked.append(entry)
            continue
        primary = _primary(entry, fmt, basis, live)
        if entry.in_progress:
            cb: dict[str, CountbackValue | None] = dict.fromkeys(label for label, _ in segments)
            key = (Fraction(sign * primary), Fraction(1))
        else:
            cb = {label: _segment_value(entry, holes, fmt, basis, holes_played) for label, holes in segments}
            key = (Fraction(sign * primary), Fraction(0), *(Fraction(sign * v) for v in cb.values() if v is not None))
        ranked.append(_Ranked(key, entry, primary, cb))
    ranked.sort(key=lambda item: (item.key, item.entry.display_name.lower(), item.entry.round_id))
    live_primaries = frozenset(item.primary for item in ranked if item.entry.in_progress)
    group_start: list[int] = []
    for idx, item in enumerate(ranked):
        group_start.append(group_start[-1] if idx and ranked[idx - 1].same_place(item, live_primaries) else idx)
    rows: list[Row] = []
    for idx, item in enumerate(ranked):
        first = group_start[idx]
        tied = (idx > first) or (idx + 1 < len(ranked) and group_start[idx + 1] == first)
        nxt = ranked[idx + 1] if idx + 1 < len(ranked) else None
        decided = nxt is not None and nxt.primary == item.primary and group_start[idx + 1] != first
        position = first + 1
        label = f"T{position}" if tied else str(position)
        rows.append(_row(item.entry, fmt, basis, position, label, tied, item.countback, decided))
    unranked.sort(key=lambda e: (e.status is PlayerStatus.DISQUALIFIED, e.display_name.lower(), e.round_id))
    for entry in unranked:
        rows.append(_row(entry, fmt, basis, None, unranked_label(entry), False, dict.fromkeys(lbl for lbl, _ in segments), False))
    return rows


def _row(
    entry: Entry,
    fmt: CompetitionFormat,
    basis: ScoringBasis,
    position: int | None,
    label: str,
    tied: bool,
    cb: dict[str, CountbackValue | None],
    decided: bool,
) -> Row:
    return Row(
        entry=entry,
        position=position,
        position_label=label,
        tied=tied,
        gross=entry.gross_total,
        net=entry.net_total,
        points=sum(_hole_points(h, basis) for h in entry.holes),
        par_bogey=sum(_hole_par_bogey(h, basis) for h in entry.holes) if fmt is CompetitionFormat.PAR_BOGEY else None,
        countback=cb,
        countback_decided=decided,
        thru=holes_recorded(entry) if entry.in_progress else None,
        to_par=to_par(entry, basis),
    )


@dataclass(frozen=True)
class Division:
    division_id: str
    min_handicap_index: Decimal
    max_handicap_index: Decimal
    sort_order: int


def assign_division(handicap_index: Decimal | None, divisions: Sequence[Division]) -> str | None:
    if handicap_index is None:
        return None
    for division in sorted(divisions, key=lambda d: (d.sort_order, d.division_id)):
        if division.min_handicap_index <= handicap_index <= division.max_handicap_index:
            return division.division_id
    return None
