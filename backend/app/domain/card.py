"""Per-player scorecard computation: handicap resolution (SPEC §4.2), WHS/Stableford (§4.1) and reconciliation (§4.3)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal

from app.domain import confidence, scoring, stableford, whs
from app.domain.enums import (
    GROSS_TOTAL_KINDS,
    POINTS_TOTAL_KINDS,
    CardHandicapMeaning,
    CellKind,
    HandicapSource,
    Nine,
    ReconciliationIssue,
    ScoreMode,
    WarningCode,
)
from app.domain.values import is_pickup, parse_hcp, parse_int


@dataclass(frozen=True)
class HoleDef:
    number: int
    par: int
    stroke_index: int


@dataclass(frozen=True)
class Ratings:
    course_rating: Decimal
    slope: int
    front9_course_rating: Decimal | None = None
    front9_slope: int | None = None
    back9_course_rating: Decimal | None = None
    back9_slope: int | None = None


@dataclass(frozen=True)
class CardContext:
    holes: tuple[HoleDef, ...]
    course_holes_count: int
    holes_played: int
    nine: Nine | None
    score_mode: ScoreMode
    ratings: Ratings | None
    allowance_pct: int
    pcc: int = 0
    card_handicap_meaning: CardHandicapMeaning = CardHandicapMeaning.PLAYING_HANDICAP


@dataclass(frozen=True)
class PlayerInput:
    scores: Mapping[int, str] = field(default_factory=dict)
    points: Mapping[int, str] = field(default_factory=dict)
    totals: Mapping[CellKind, str] = field(default_factory=dict)
    card_hcp: str | None = None
    golfer_hi: Decimal | None = None
    manual_hi: Decimal | None = None


@dataclass(frozen=True)
class HandicapResult:
    handicap_index: Decimal | None
    course_handicap: int | None
    playing_handicap: int | None
    source: HandicapSource
    warnings: tuple[WarningCode, ...] = ()


@dataclass(frozen=True)
class HoleResult:
    hole: int
    par: int
    stroke_index: int
    strokes_received: int
    gross: int | None
    net: int | None
    points: int
    pickup: bool
    par_bogey: int

    def to_dict(self) -> dict[str, int | bool | None]:
        return {
            "hole": self.hole,
            "par": self.par,
            "stroke_index": self.stroke_index,
            "strokes_received": self.strokes_received,
            "gross": self.gross,
            "net": self.net,
            "points": self.points,
            "pickup": self.pickup,
            "par_bogey": self.par_bogey,
        }


@dataclass(frozen=True)
class PlayerResult:
    handicap: HandicapResult
    holes: tuple[HoleResult, ...]
    checks: Mapping[CellKind, scoring.TotalCheck]
    gross_total: int | None
    net_total: int | None
    points_total: int
    par_bogey_total: int
    adjusted_gross_score: int | None
    score_differential: Decimal | None
    reconciles: bool
    issues: tuple[ReconciliationIssue, ...]
    cell_signals: Mapping[tuple[CellKind, int | None], dict[str, float | None]]
    warnings: tuple[WarningCode, ...]


def played_holes(ctx: CardContext) -> list[HoleDef]:
    holes = sorted(ctx.holes, key=lambda h: h.number)
    if ctx.holes_played >= 18 or ctx.course_holes_count <= 9:
        return holes
    if ctx.nine is Nine.BACK:
        return [h for h in holes if h.number >= 10]
    return [h for h in holes if h.number <= 9]


def nine_ratings(ctx: CardContext, r: Ratings) -> tuple[Decimal, int]:
    """CR9/Slope9 for a 9-hole round; on a 9-hole course the tee ratings already are 9-hole values."""
    if ctx.course_holes_count <= 9:
        return whs.nine_hole_ratings(r.course_rating, r.slope, r.front9_course_rating or r.course_rating, r.front9_slope)
    if ctx.nine is Nine.BACK:
        return whs.nine_hole_ratings(r.course_rating, r.slope, r.back9_course_rating, r.back9_slope)
    return whs.nine_hole_ratings(r.course_rating, r.slope, r.front9_course_rating, r.front9_slope)


def _is_nine(ctx: CardContext) -> bool:
    return ctx.holes_played < 18 or ctx.course_holes_count <= 9


def course_handicap_for(ctx: CardContext, hi: Decimal, played: Sequence[HoleDef]) -> int | None:
    if ctx.ratings is None:
        return None
    par = sum(h.par for h in played)
    if _is_nine(ctx):
        cr9, slope9 = nine_ratings(ctx, ctx.ratings)
        return whs.course_handicap_nine(hi, slope9, cr9, par)
    return whs.course_handicap(hi, ctx.ratings.slope, ctx.ratings.course_rating, par)


def _from_index(ctx: CardContext, hi: Decimal, played: Sequence[HoleDef], source: HandicapSource) -> HandicapResult:
    ch = course_handicap_for(ctx, hi, played)
    ph = whs.playing_handicap(ch, ctx.allowance_pct) if ch is not None else None
    return HandicapResult(hi, ch, ph, source)


def _card_mismatch(ctx: CardContext, card: Decimal, result: HandicapResult) -> bool:
    meaning = ctx.card_handicap_meaning
    if meaning is CardHandicapMeaning.HANDICAP_INDEX:
        return card != result.handicap_index
    implied = result.playing_handicap if meaning is CardHandicapMeaning.PLAYING_HANDICAP else result.course_handicap
    return implied is not None and whs.round_half_up(card) != implied


def resolve_handicap(ctx: CardContext, player: PlayerInput, played: Sequence[HoleDef]) -> HandicapResult:
    card = parse_hcp(player.card_hcp)
    if player.manual_hi is not None:
        return _from_index(ctx, player.manual_hi, played, HandicapSource.MANUAL)
    if player.golfer_hi is not None:
        result = _from_index(ctx, player.golfer_hi, played, HandicapSource.GOLFER_RECORD)
        if card is not None and _card_mismatch(ctx, card, result):
            return HandicapResult(
                result.handicap_index,
                result.course_handicap,
                result.playing_handicap,
                result.source,
                (WarningCode.HANDICAP_MISMATCH,),
            )
        return result
    if card is None:
        return HandicapResult(None, None, None, HandicapSource.NONE, (WarningCode.HANDICAP_MISSING,))
    meaning = ctx.card_handicap_meaning
    if meaning is CardHandicapMeaning.HANDICAP_INDEX:
        return _from_index(ctx, card, played, HandicapSource.CARD)
    if meaning is CardHandicapMeaning.COURSE_HANDICAP:
        ch = whs.round_half_up(card)
        return HandicapResult(None, ch, whs.playing_handicap(ch, ctx.allowance_pct), HandicapSource.CARD)
    return HandicapResult(None, None, whs.round_half_up(card), HandicapSource.CARD)


def _hole_result(ctx: CardContext, hole: HoleDef, strokes: int, player: PlayerInput) -> HoleResult:
    if ctx.score_mode is ScoreMode.STABLEFORD_POINTS:
        written = parse_int(player.points.get(hole.number))
        gross = stableford.gross_from_points(hole.par, strokes, written) if written is not None else None
    else:
        parsed = parse_int(player.scores.get(hole.number))
        gross = parsed if parsed is not None and parsed > 0 else None
    pts = stableford.points(hole.par, strokes, gross)
    return HoleResult(
        hole=hole.number,
        par=hole.par,
        stroke_index=hole.stroke_index,
        strokes_received=strokes,
        gross=gross,
        net=gross - strokes if gross is not None else None,
        points=pts,
        pickup=gross is None,
        par_bogey=stableford.par_bogey(hole.par, strokes, gross),
    )


def _differential(ctx: CardContext, ags: int | None, played: Sequence[HoleDef]) -> Decimal | None:
    if ags is None or ctx.ratings is None:
        return None
    if _is_nine(ctx):
        cr9, slope9 = nine_ratings(ctx, ctx.ratings)
        return whs.score_differential(ags, cr9, slope9, ctx.pcc, nine_holes=True)
    return whs.score_differential(ags, ctx.ratings.course_rating, ctx.ratings.slope, ctx.pcc)


def _signals(
    ctx: CardContext,
    player: PlayerInput,
    holes: Sequence[HoleResult],
    checks: Mapping[CellKind, scoring.TotalCheck],
    handicap_known: bool,
) -> dict[tuple[CellKind, int | None], dict[str, float | None]]:
    played = [h.hole for h in holes]
    par_by_hole = {h.hole: h.par for h in holes}
    out: dict[tuple[CellKind, int | None], dict[str, float | None]] = {}
    points_line = bool(player.points)
    for h in holes:
        agreement: float | None = None
        written_points = parse_int(player.points.get(h.hole))
        if ctx.score_mode is ScoreMode.GROSS and points_line and handicap_known and written_points is not None:
            agreement = 1.0 if written_points == h.points else 0.0
        if h.hole in player.scores:
            out[(CellKind.SCORE, h.hole)] = {
                "reconciliation": scoring.hole_reconciliation(
                    h.hole, {k: c for k, c in checks.items() if k in GROSS_TOTAL_KINDS}, played
                ),
                "stableford_agreement": agreement,
                "plausibility": confidence.gross_plausibility(player.scores[h.hole], h.par),
            }
        if h.hole in player.points:
            out[(CellKind.POINTS, h.hole)] = {
                "reconciliation": scoring.hole_reconciliation(
                    h.hole, {k: c for k, c in checks.items() if k in POINTS_TOTAL_KINDS}, played
                ),
                "stableford_agreement": agreement,
                "plausibility": confidence.points_plausibility(player.points[h.hole]),
            }
    for kind, raw in player.totals.items():
        if kind not in checks:
            out[(kind, None)] = {"reconciliation": 0.5, "stableford_agreement": None, "plausibility": 1.0}
            continue
        seg = scoring.segment_holes(kind, played)
        out[(kind, None)] = {
            "reconciliation": scoring.total_reconciliation(checks[kind]),
            "stableford_agreement": None,
            "plausibility": confidence.total_plausibility(
                raw, len(seg), sum(par_by_hole[x] for x in seg), points=kind in POINTS_TOTAL_KINDS
            ),
        }
    if player.card_hcp is not None:
        out[(CellKind.HCP, None)] = {
            "reconciliation": None,
            "stableford_agreement": None,
            "plausibility": confidence.hcp_plausibility(player.card_hcp),
        }
    return out


def compute_player(ctx: CardContext, player: PlayerInput) -> PlayerResult:
    played = played_holes(ctx)
    handicap = resolve_handicap(ctx, player, played)
    ph = handicap.playing_handicap or 0
    strokes = whs.allocate_strokes(ph, [h.stroke_index for h in played])
    holes = tuple(_hole_result(ctx, hole, s, player) for hole, s in zip(played, strokes, strict=True))
    has_pickup = any(h.pickup for h in holes)
    gross_total = None if has_pickup or not holes else sum(h.gross or 0 for h in holes)
    net_total = gross_total - ph if gross_total is not None else None
    ags = (
        whs.adjusted_gross_score([(h.par, h.strokes_received, h.gross) for h in holes])
        if handicap.handicap_index is not None and holes
        else None
    )
    numbers = [h.hole for h in holes]
    gross_values = {h.hole: h.gross for h in holes}
    points_values: dict[int, int | None] = {h.hole: h.points for h in holes}
    checks = {
        **scoring.gross_checks(player.totals, gross_values, numbers),
        **scoring.points_checks(player.totals, points_values, numbers),
    }
    issues = tuple(scoring.issues_of(checks))
    warnings = list(handicap.warnings)
    if issues:
        warnings.append(WarningCode.TOTALS_MISMATCH)
    return PlayerResult(
        handicap=handicap,
        holes=holes,
        checks=checks,
        gross_total=gross_total,
        net_total=net_total,
        points_total=sum(h.points for h in holes),
        par_bogey_total=sum(h.par_bogey for h in holes),
        adjusted_gross_score=ags,
        score_differential=_differential(ctx, ags, played),
        reconciles=not issues,
        issues=issues,
        cell_signals=_signals(ctx, player, holes, checks, handicap.source is not HandicapSource.NONE),
        warnings=tuple(warnings),
    )


def detect_score_mode(scores: Sequence[Mapping[int, str]], points: Sequence[Mapping[int, str]]) -> ScoreMode:
    """gross when any score line has values, else stableford_points when only points lines have values."""
    has_scores = any(not is_pickup(v) for row in scores for v in row.values())
    has_points = any(not is_pickup(v) for row in points for v in row.values())
    if not has_scores and has_points:
        return ScoreMode.STABLEFORD_POINTS
    return ScoreMode.GROSS
