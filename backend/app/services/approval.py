"""Approval: rounds, learned aliases, accuracy counters, webhooks and audit (SPEC FR-5.5..5.7, ADR-0018)."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from typing import Any

from app.core.errors import AppError
from app.db.models import Club, Competition, Golfer, Round, Scan, ScanCell, ScanPlayer, Template
from app.domain.enums import (
    GROSS_TOTAL_KINDS,
    POINTS_TOTAL_KINDS,
    CellKind,
    CompetitionStatus,
    ConfidenceBand,
    PlayerStatus,
    ScanStatus,
    TemplateStatus,
    WebhookEventType,
)
from app.services.base import Service
from app.services.golfer_service import GolferService
from app.services.webhook_service import WebhookService

MIN_OVERRIDE_REASON = 3
_BANDED_KINDS = frozenset({CellKind.SCORE, CellKind.POINTS, *GROSS_TOTAL_KINDS, *POINTS_TOTAL_KINDS})


class ApprovalService(Service):
    def players(self, scan: Scan) -> list[ScanPlayer]:
        return self.repo(ScanPlayer).list(ScanPlayer.scan_id == scan.id, order_by=[ScanPlayer.position])

    def check_manual(self, scan: Scan, players: Sequence[ScanPlayer], overrides: dict[int, str]) -> None:
        if scan.course_id is None:
            raise AppError("course_required")
        if any((p.tee_id or scan.tee_id) is None for p in players if p.status is PlayerStatus.OK) or not players:
            raise AppError("tee_required")
        unlinked = [p.position for p in players if p.status is PlayerStatus.OK and p.golfer_id is None]
        if unlinked:
            raise AppError("golfer_not_linked", details={"positions": unlinked})
        for position, reason in overrides.items():
            for p in players:
                if p.position == position:
                    p.override_reason = reason
        unreconciled = [
            p.position
            for p in players
            if p.status is PlayerStatus.OK and not p.reconciles and len((p.override_reason or "").strip()) < MIN_OVERRIDE_REASON
        ]
        if unreconciled:
            raise AppError("totals_not_reconciled", details={"positions": unreconciled})
        competition = self.repo(Competition).get(scan.competition_id)
        if competition is not None and competition.status is CompetitionStatus.PUBLISHED:
            raise AppError("competition_published")

    def can_auto_approve(self, scan: Scan, club: Club) -> bool:
        """FR-5.6: every condition must hold."""
        if not club.auto_approve_enabled or scan.warnings or scan.course_id is None:
            return False
        template = self.repo(Template).get(scan.template_id)
        if template is None or template.status is not TemplateStatus.ACTIVE:
            return False
        competition = self.repo(Competition).get(scan.competition_id)
        if competition is not None and competition.status is not CompetitionStatus.OPEN:
            return False
        players = self.players(scan)
        if not players or any(not p.reconciles or not p.auto_linked or (p.tee_id or scan.tee_id) is None for p in players):
            return False
        cells = self.repo(ScanCell).list(ScanCell.scan_id == scan.id)
        return all(
            c.band is ConfidenceBand.GREEN for c in cells if c.kind in _BANDED_KINDS or c.kind is CellKind.NAME
        )

    def approve(self, scan: Scan, *, auto: bool, overrides: dict[int, str] | None = None) -> list[Round]:
        players = self.players(scan)
        if not auto:
            self.check_manual(scan, players, overrides or {})
        now = self.now()
        rounds = self.create_rounds(scan, players)
        golfers = self.other(GolferService)
        for player in players:
            golfer = self.repo(Golfer).get(player.golfer_id)
            if golfer is not None:
                golfers.learn_alias(golfer, player.name_text)
        cells = self.repo(ScanCell).list(ScanCell.scan_id == scan.id)
        scan.cells_total = len(cells)
        scan.cells_corrected = sum(1 for c in cells if c.value != c.original_value)
        scan.status = ScanStatus.AUTO_APPROVED if auto else ScanStatus.APPROVED
        scan.approved_at = now
        scan.reviewed_by_user_id = None if auto else self.actor.user_id
        self.session.flush()
        self.audit("scan.auto_approved" if auto else "scan.approved", "scan", scan.id, {"rounds": len(rounds)})
        self.emit_approved(scan, rounds)
        return rounds

    def create_rounds(self, scan: Scan, players: Sequence[ScanPlayer]) -> list[Round]:
        competition = self.repo(Competition).get(scan.competition_id)
        club = self.session.get(Club, self.club_id)
        allowance = competition.allowance_pct if competition else (club.default_allowance_pct if club else 95)
        pcc = competition.pcc if competition else 0
        rounds: list[Round] = []
        for player in players:
            tee_id = player.tee_id or scan.tee_id
            if player.golfer_id is None or tee_id is None or scan.course_id is None:
                continue
            computed = player.computed or {}
            ok = player.status is PlayerStatus.OK
            rounds.append(
                self.repo(Round).add(
                    Round(
                        id=uuid.uuid4(),
                        golfer_id=player.golfer_id,
                        scan_id=scan.id,
                        scan_player_id=player.id,
                        competition_id=scan.competition_id,
                        course_id=scan.course_id,
                        tee_id=tee_id,
                        played_on=scan.played_on or self.now().date(),
                        holes_played=scan.holes_played or 18,
                        nine=scan.nine,
                        status=player.status,
                        handicap_index=player.handicap_index,
                        course_handicap=player.course_handicap,
                        playing_handicap=player.playing_handicap,
                        allowance_pct=allowance,
                        gross_total=player.gross_total if ok else None,
                        net_total=player.net_total if ok else None,
                        stableford_points=player.points_total if ok else None,
                        par_bogey_total=player.par_bogey_total if ok else None,
                        adjusted_gross_score=player.adjusted_gross_score if ok else None,
                        score_differential=player.score_differential if ok else None,
                        pcc=pcc,
                        hole_scores=[_hole_score(h) for h in computed.get("holes", [])],
                    )
                )
            )
        self.session.flush()
        return rounds

    def delete_rounds(self, scan: Scan) -> None:
        self.repo(Round).delete_where(Round.scan_id == scan.id)
        self.session.flush()

    def emit_approved(self, scan: Scan, rounds: Sequence[Round]) -> None:
        golfers = self.other(GolferService)
        data: dict[str, Any] = {
            "scan_id": str(scan.id),
            "competition_id": str(scan.competition_id) if scan.competition_id else None,
            "played_on": scan.played_on.isoformat() if scan.played_on else None,
            "rounds": golfers.round_views(list(rounds)),
        }
        self.other(WebhookService).emit(WebhookEventType.SCAN_APPROVED, data)


def _hole_score(hole: dict[str, Any]) -> dict[str, Any]:
    keys = ("hole", "gross", "strokes_received", "net", "points", "pickup", "par_bogey")
    return {k: hole.get(k) for k in keys}
