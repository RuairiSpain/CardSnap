"""Recompute a scan's players, cell confidences and warnings from its current cell values (SPEC §3.5 steps 9-12,
§4.1-4.5). Used by the pipeline and after every staff edit."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any

from app.db.models import Competition, Course, Golfer, HandicapHistory, Scan, ScanCell, ScanPlayer, Tee
from app.domain import card, confidence
from app.domain.enums import (
    GROSS_TOTAL_KINDS,
    PIPELINE_WARNINGS,
    POINTS_TOTAL_KINDS,
    CellKind,
    CompetitionStatus,
    ConfidenceBand,
    HandicapSource,
    Nine,
    PlayerStatus,
    ScoreMode,
    ScoreModeRequest,
    WarningCode,
)
from app.domain.scoring import TotalCheck
from app.services.base import Service
from app.services.course_service import CourseService
from app.services.usage_service import UsageService


@dataclass(frozen=True)
class RoundShape:
    holes_played: int
    nine: Nine | None


def warning(code: WarningCode, position: int | None = None, detail: str | None = None) -> dict[str, Any]:
    return {"code": code.value, "player_position": position, "detail": detail}


def handicap_on(session_repo_rows: Sequence[HandicapHistory], golfer: Golfer, played_on: date | None) -> Decimal | None:
    """HI effective on the play date: latest history entry <= date, else the golfer's current HI."""
    if played_on is not None:
        eligible = [h for h in session_repo_rows if h.effective_date <= played_on]
        if eligible:
            return max(eligible, key=lambda h: (h.effective_date, h.created_at)).handicap_index
    return golfer.handicap_index


class ScanComputer(Service):
    def shape(self, scan: Scan, course: Course | None, competition: Competition | None) -> RoundShape:
        holes_count = course.holes_count if course else 18
        holes_played = scan.holes_played or (competition.holes if competition else None) or holes_count
        nine = scan.nine or (competition.nine if competition else None)
        if holes_played == 9 and holes_count == 18 and nine is None:
            nine = Nine.FRONT
        if holes_played == 18 or holes_count == 9:
            nine = None
        return RoundShape(holes_played, nine)

    def resolve_score_mode(self, scan: Scan, cells: Sequence[ScanCell]) -> ScoreMode:
        if scan.score_mode is not None:
            return ScoreMode(scan.score_mode)
        if scan.score_mode_requested != ScoreModeRequest.AUTO:
            return ScoreMode(scan.score_mode_requested)
        scores: dict[int, dict[int, str]] = {}
        points: dict[int, dict[int, str]] = {}
        for c in cells:
            if c.hole_number is None or c.player_position is None:
                continue
            target = scores if c.kind is CellKind.SCORE else points if c.kind is CellKind.POINTS else None
            if target is not None:
                target.setdefault(c.player_position, {})[c.hole_number] = c.value
        return card.detect_score_mode(list(scores.values()), list(points.values()))

    def recompute(self, scan: Scan) -> None:
        club = self.other(UsageService).club()
        courses = self.other(CourseService)
        course = self.repo(Course).get(scan.course_id)
        competition = self.repo(Competition).get(scan.competition_id)
        players = self.repo(ScanPlayer).list(ScanPlayer.scan_id == scan.id, order_by=[ScanPlayer.position])
        cells = self.repo(ScanCell).list(ScanCell.scan_id == scan.id)
        shape = self.shape(scan, course, competition)
        scan.holes_played, scan.nine = shape.holes_played, shape.nine
        scan.score_mode = self.resolve_score_mode(scan, cells)
        allowance = competition.allowance_pct if competition else club.default_allowance_pct
        pcc = competition.pcc if competition else 0
        warnings = [w for w in scan.warnings or [] if w.get("code") in PIPELINE_WARNINGS]
        by_position: dict[int | None, list[ScanCell]] = {}
        for c in cells:
            by_position.setdefault(c.player_position, []).append(c)
        thresholds = self.settings.thresholds
        weights = self.settings.weights
        for player in players:
            tee_id = player.tee_id or scan.tee_id
            tee = self.repo(Tee).get(tee_id) if course is not None else None
            if tee is not None and tee.course_id != scan.course_id:
                tee = None
            holes = courses.effective_holes(course.id, tee.id if tee else None) if course else ()
            ctx = card.CardContext(
                holes=holes,
                course_holes_count=course.holes_count if course else 18,
                holes_played=shape.holes_played,
                nine=shape.nine,
                score_mode=ScoreMode(scan.score_mode),
                ratings=courses.ratings(tee),
                allowance_pct=allowance,
                pcc=pcc,
                card_handicap_meaning=club.card_handicap_meaning,
            )
            player_cells = by_position.get(player.position, [])
            result = card.compute_player(ctx, self._player_input(scan, player, player_cells))
            self._apply_result(player, result, player_cells)
            self._score_cells(player_cells, result, thresholds, weights, player)
            if course is not None and tee is None:
                warnings.append(warning(WarningCode.TEE_UNKNOWN, player.position))
            if player.status is PlayerStatus.OK and player.golfer_id is None:
                warnings.append(warning(WarningCode.GOLFER_UNMATCHED, player.position))
            warnings.extend(warning(code, player.position) for code in result.warnings)
        self._score_card_cells(by_position.get(None, []), thresholds, weights)
        if competition is not None and competition.status is CompetitionStatus.CLOSED:
            warnings.append(warning(WarningCode.COMPETITION_CLOSED))
        if scan.played_on is None:
            warnings.append(warning(WarningCode.PLAYED_ON_MISSING))
        scan.warnings = warnings
        self.session.flush()

    def _player_input(self, scan: Scan, player: ScanPlayer, cells: Sequence[ScanCell]) -> card.PlayerInput:
        scores: dict[int, str] = {}
        points: dict[int, str] = {}
        totals: dict[CellKind, str] = {}
        card_hcp: str | None = None
        for c in cells:
            if c.kind is CellKind.SCORE and c.hole_number is not None:
                scores[c.hole_number] = c.value
            elif c.kind is CellKind.POINTS and c.hole_number is not None:
                points[c.hole_number] = c.value
            elif c.kind in (*GROSS_TOTAL_KINDS, *POINTS_TOTAL_KINDS, CellKind.NET):
                totals[c.kind] = c.value
            elif c.kind is CellKind.HCP:
                card_hcp = c.value
        golfer_hi: Decimal | None = None
        if player.golfer_id is not None:
            golfer = self.repo(Golfer).get(player.golfer_id)
            if golfer is not None:
                history = self.repo(HandicapHistory).list(HandicapHistory.golfer_id == golfer.id)
                golfer_hi = handicap_on(history, golfer, scan.played_on)
        manual = player.handicap_index if player.handicap_source is HandicapSource.MANUAL else None
        return card.PlayerInput(scores, points, totals, card_hcp, golfer_hi, manual)

    @staticmethod
    def _total_entry(check: TotalCheck | None, cell: ScanCell | None) -> dict[str, Any] | None:
        if check is None or cell is None:
            return None
        return {"cell_id": str(cell.id), "written": check.written, "computed": check.computed, "match": check.match}

    def _apply_result(self, player: ScanPlayer, result: card.PlayerResult, cells: Sequence[ScanCell]) -> None:
        h = result.handicap
        if player.handicap_source is not HandicapSource.MANUAL:
            player.handicap_index = h.handicap_index
        player.course_handicap = h.course_handicap
        player.playing_handicap = h.playing_handicap
        player.handicap_source = h.source
        player.gross_total = result.gross_total
        player.net_total = result.net_total
        player.points_total = result.points_total
        player.par_bogey_total = result.par_bogey_total
        player.adjusted_gross_score = result.adjusted_gross_score
        player.score_differential = result.score_differential
        player.reconciles = result.reconciles
        by_key = {(c.kind, c.hole_number): c for c in cells}
        holes = []
        for hole in result.holes:
            entry: dict[str, Any] = hole.to_dict()
            score_cell = by_key.get((CellKind.SCORE, hole.hole))
            points_cell = by_key.get((CellKind.POINTS, hole.hole))
            entry["gross_cell_id"] = str(score_cell.id) if score_cell else None
            entry["points_cell_id"] = str(points_cell.id) if points_cell else None
            holes.append(entry)
        totals: dict[str, Any] = {
            kind.value: self._total_entry(result.checks.get(kind), by_key.get((kind, None)))
            for kind in (*GROSS_TOTAL_KINDS, CellKind.POINTS_OUT, CellKind.POINTS_IN)
        }
        points_check = result.checks.get(CellKind.POINTS_TOTAL)
        points_cell = by_key.get((CellKind.POINTS_TOTAL, None))
        totals["points_total"] = {
            "cell_id": str(points_cell.id) if points_cell else None,
            "written": points_check.written if points_check and points_cell else None,
            "computed": result.points_total,
            "match": points_check.match if points_check and points_cell else None,
        }
        player.computed = {
            "holes": holes,
            "totals": totals,
            "reconciliation_issues": [i.value for i in result.issues],
        }

    def _score_cells(
        self,
        cells: Sequence[ScanCell],
        result: card.PlayerResult,
        thresholds: confidence.Thresholds,
        weights: dict[str, float],
        player: ScanPlayer,
    ) -> None:
        for c in cells:
            signals = dict(c.signals or confidence.empty_signals())
            if c.kind is CellKind.NAME:
                candidates = player.golfer_candidates or []
                best = float(candidates[0]["score"]) if candidates else 0.0
                second = float(candidates[1]["score"]) if len(candidates) > 1 else 0.0
                score = round(best, 3)
                band = confidence.name_band(
                    best,
                    second,
                    threshold=self.settings.name_match_autolink_threshold,
                    margin=self.settings.name_match_autolink_margin,
                )
            else:
                computed = result.cell_signals.get((c.kind, c.hole_number))
                if computed is not None:
                    signals.update(computed)
                score = confidence.score(signals, weights)
                band = confidence.band(score, thresholds)
            c.signals = signals
            if c.corrected:
                c.original_band = band
                c.confidence, c.band = 1.0, ConfidenceBand.GREEN
            else:
                c.original_band = band
                c.confidence, c.band = score, band

    def _score_card_cells(self, cells: Sequence[ScanCell], thresholds: confidence.Thresholds, weights: dict[str, float]) -> None:
        for c in cells:
            score = confidence.score(c.signals or {}, weights)
            band = confidence.band(score, thresholds)
            if c.corrected:
                c.original_band = band
                c.confidence, c.band = 1.0, ConfidenceBand.GREEN
                continue
            c.confidence, c.original_band, c.band = score, band, band
