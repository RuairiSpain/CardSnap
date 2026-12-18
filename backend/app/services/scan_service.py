"""Scan registration and review (API.md §6, SPEC §3.4/3.6)."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from typing import Any

import sqlalchemy as sa

from app.core import metrics
from app.core.clock import local_today
from app.core.errors import AppError
from app.db.models import (
    Competition,
    CompetitionTee,
    Correction,
    Course,
    Golfer,
    Round,
    Scan,
    ScanCell,
    ScanPlayer,
    Template,
    UsageEvent,
)
from app.domain import name_match
from app.domain.confidence import score
from app.domain.enums import (
    DONE_STATUSES,
    QUALITY_REJECT_REASONS,
    CellKind,
    CompetitionStatus,
    ConfidenceBand,
    HandicapSource,
    Nine,
    PlayerStatus,
    RejectReason,
    ScanStatus,
    ScoreMode,
    ScoreModeRequest,
    UploadPurpose,
    WebhookEventType,
)
from app.domain.values import is_valid_edit
from app.services.approval import ApprovalService
from app.services.base import Service
from app.services.course_service import CourseService
from app.services.golfer_service import GolferService
from app.services.pagination import Page, paginate
from app.services.scan_compute import ScanComputer
from app.services.upload_service import UploadService
from app.services.usage_service import UsageService
from app.services.views import scan_detail_view, scan_summary_view
from app.services.webhook_service import WebhookService

_REJECTABLE = (ScanStatus.UPLOADED, ScanStatus.NEEDS_REVIEW, ScanStatus.FAILED)
_REPROCESSABLE = (ScanStatus.NEEDS_REVIEW, ScanStatus.FAILED, ScanStatus.REJECTED)


class ScanService(Service):
    # --- reads ----------------------------------------------------------------------------------

    def get(self, scan_id: uuid.UUID) -> Scan:
        return self.repo(Scan).require_code(scan_id, "scan_not_found")

    def summaries(self, scans: Sequence[Scan]) -> list[dict[str, Any]]:
        if not scans:
            return []
        ids = [s.id for s in scans]
        courses = {c.id: c.name for c in self.repo(Course).list(Course.id.in_({s.course_id for s in scans if s.course_id}))}
        comp_ids = {s.competition_id for s in scans if s.competition_id}
        comps = {c.id: c.name for c in self.repo(Competition).list(Competition.id.in_(comp_ids))} if comp_ids else {}
        players: dict[uuid.UUID, list[ScanPlayer]] = {}
        for p in self.repo(ScanPlayer).list(ScanPlayer.scan_id.in_(ids)):
            players.setdefault(p.scan_id, []).append(p)
        bands: dict[uuid.UUID, list[ConfidenceBand]] = {}
        rows = self.session.execute(
            sa.select(ScanCell.scan_id, ScanCell.band).where(ScanCell.club_id == self.club_id, ScanCell.scan_id.in_(ids))
        ).all()
        for scan_id, band in rows:
            bands.setdefault(scan_id, []).append(ConfidenceBand(band))
        return [
            scan_summary_view(
                s,
                course_name=courses.get(s.course_id) if s.course_id else None,
                competition_name=comps.get(s.competition_id) if s.competition_id else None,
                players=players.get(s.id, []),
                bands=bands.get(s.id, []),
                blobs=self.container.blobs,
                ttl=self.container.read_ttl,
            )
            for s in scans
        ]

    def summary(self, scan: Scan) -> dict[str, Any]:
        return self.summaries([scan])[0]

    def detail(self, scan: Scan) -> dict[str, Any]:
        players = self.repo(ScanPlayer).list(ScanPlayer.scan_id == scan.id, order_by=[ScanPlayer.position])
        cells = self.repo(ScanCell).list(ScanCell.scan_id == scan.id)
        golfer_ids = {p.golfer_id for p in players if p.golfer_id}
        golfers = {g.id: g for g in self.repo(Golfer).list(Golfer.id.in_(golfer_ids))} if golfer_ids else {}
        return scan_detail_view(
            scan,
            template=self.repo(Template).get(scan.template_id),
            players=players,
            cells=cells,
            golfers=golfers,
            blobs=self.container.blobs,
            now=self.now(),
            ttl=self.container.read_ttl,
        )

    def list(
        self,
        *,
        statuses: Sequence[ScanStatus],
        competition_id: uuid.UUID | None,
        course_id: uuid.UUID | None,
        date_from: date | None,
        date_to: date | None,
        q: str | None,
        limit: int,
        cursor: str | None,
    ) -> Page[dict[str, Any]]:
        stmt = self.repo(Scan).select()
        if statuses:
            stmt = stmt.where(Scan.status.in_(statuses))
        if competition_id:
            stmt = stmt.where(Scan.competition_id == competition_id)
        if course_id:
            stmt = stmt.where(Scan.course_id == course_id)
        if date_from:
            stmt = stmt.where(Scan.played_on >= date_from)
        if date_to:
            stmt = stmt.where(Scan.played_on <= date_to)
        if q:
            matching = sa.select(ScanPlayer.scan_id).where(
                ScanPlayer.club_id == self.club_id, ScanPlayer.name_text.ilike(f"%{q.strip()}%")
            )
            stmt = stmt.where(Scan.id.in_(matching))
        stmt = stmt.order_by(Scan.created_at.desc(), Scan.id.desc())
        page = paginate(self.session, stmt, limit, cursor)
        return Page(self.summaries(page.items), page.next_cursor)

    def counts(self) -> dict[str, int]:
        found = self.repo(Scan).group_count(Scan.status)
        return {s.value: int(found.get(s, 0)) for s in ScanStatus}

    # --- registration ---------------------------------------------------------------------------

    def find_by_capture_id(self, capture_id: uuid.UUID | None) -> Scan | None:
        if capture_id is None:
            return None
        return self.repo(Scan).first(Scan.client_capture_id == capture_id)

    def register(self, data: dict[str, Any]) -> tuple[Scan, bool]:
        """POST /scans; returns (scan, created). Idempotent on client_capture_id / Idempotency-Key."""
        existing = self.find_by_capture_id(data.get("client_capture_id"))
        if existing is not None:
            return existing, False
        uploads = self.other(UploadService)
        intent, size = uploads.consume(data["upload_id"], UploadPurpose.SCAN)
        course_id, tee_id, competition_id, played_on = self._resolve_context(
            data.get("course_id"), data.get("tee_id"), data.get("competition_id"), data.get("played_on")
        )
        usage = self.other(UsageService)
        decision, plan, _, _ = usage.check()
        requested = ScoreModeRequest(data.get("score_mode") or ScoreModeRequest.AUTO)
        scan = self.repo(Scan).add(
            Scan(
                id=uuid.uuid4(),
                upload_id=intent.id,
                status=ScanStatus.UPLOADED,
                course_id=course_id,
                tee_id=tee_id,
                competition_id=competition_id,
                played_on=played_on,
                score_mode_requested=requested.value,
                blob_path=intent.blob_path,
                content_type=intent.content_type,
                size_bytes=size,
                warnings=[],
                client_capture_id=data.get("client_capture_id"),
                uploaded_by_user_id=self.actor.user_id,
                attempt_count=0,
            )
        )
        self.session.flush()
        uploads.mark_consumed(intent)
        usage.record_scan(scan.id, decision, plan)
        self.audit("scan.registered", "scan", scan.id, {"upload_id": str(intent.id)})
        self.session.flush()
        self.enqueue_scan(scan.id, "registered")
        metrics.scan_registered()
        return scan, True

    def _resolve_context(
        self,
        course_id: uuid.UUID | None,
        tee_id: uuid.UUID | None,
        competition_id: uuid.UUID | None,
        played_on: date | None,
    ) -> tuple[uuid.UUID | None, uuid.UUID | None, uuid.UUID | None, date]:
        courses = self.other(CourseService)
        if competition_id is not None:
            competition = self.repo(Competition).require(competition_id, "competition")
            if competition.status is not CompetitionStatus.OPEN:
                raise AppError("competition_closed")
            course_id = course_id or competition.course_id
            played_on = played_on or competition.played_on
            if tee_id is None:
                first = self.repo(CompetitionTee).list(
                    CompetitionTee.competition_id == competition.id, order_by=[CompetitionTee.sort_order, CompetitionTee.id]
                )
                tee_id = first[0].tee_id if first else None
        if course_id is not None:
            courses.get(course_id)
        if tee_id is not None:
            if course_id is None:
                raise AppError("not_found", "Tee not found", {"resource": "tee"})
            courses.get_tee(course_id, tee_id)
        if played_on is None:
            played_on = local_today(self.now(), self.other(UsageService).club().timezone)
        return course_id, tee_id, competition_id, played_on

    # --- review ---------------------------------------------------------------------------------

    def _needs_review(self, scan_id: uuid.UUID) -> Scan:
        scan = self.get(scan_id)
        if scan.status is not ScanStatus.NEEDS_REVIEW:
            raise AppError("scan_invalid_status", details={"status": scan.status.value})
        return scan

    def update_meta(self, scan_id: uuid.UUID, data: dict[str, Any]) -> tuple[Scan, bool]:
        """PATCH /scans/{id}; returns (scan, reprocessing)."""
        scan = self._needs_review(scan_id)
        courses = self.other(CourseService)
        if "competition_id" in data and data["competition_id"] is not None:
            competition = self.repo(Competition).require(data["competition_id"], "competition")
            if competition.status is not CompetitionStatus.OPEN:
                raise AppError("competition_closed")
        reprocess = False
        if "course_id" in data and data["course_id"] != scan.course_id:
            if data["course_id"] is not None:
                courses.get(data["course_id"])
                active = courses.active_template(data["course_id"])
                reprocess = active is not None and active.id != scan.template_id
            scan.course_id = data["course_id"]
            if "tee_id" not in data:
                scan.tee_id = None
        if "tee_id" in data:
            if data["tee_id"] is not None:
                if scan.course_id is None:
                    raise AppError("not_found", "Tee not found", {"resource": "tee"})
                courses.get_tee(scan.course_id, data["tee_id"])
            scan.tee_id = data["tee_id"]
        for key in ("competition_id", "played_on", "holes_played"):
            if key in data:
                setattr(scan, key, data[key])
        if "nine" in data:
            scan.nine = Nine(data["nine"]) if data["nine"] else None
        if data.get("score_mode") is not None:
            scan.score_mode = ScoreMode(data["score_mode"])
            scan.score_mode_requested = scan.score_mode.value
        self.audit("scan.player_updated", "scan", scan.id, {"metadata": {k: str(v) for k, v in data.items()}})
        if reprocess:
            scan.status = ScanStatus.PROCESSING
            self.session.flush()
            self.enqueue_scan(scan.id, "metadata_changed")
            return scan, True
        self.other(ScanComputer).recompute(scan)
        return scan, False

    def edit_cells(self, scan_id: uuid.UUID, edits: Sequence[dict[str, Any]]) -> Scan:
        scan = self._needs_review(scan_id)
        cells = {c.id: c for c in self.repo(ScanCell).list(ScanCell.scan_id == scan.id)}
        changed_names: set[int] = set()
        for edit in edits:
            cell = cells.get(edit["cell_id"])
            if cell is None:
                raise AppError("not_found", "Cell not found", {"resource": "scan_cell"})
            value = edit["value"]
            if not is_valid_edit(cell.kind, value):
                raise AppError("cell_value_invalid", details={"cell_id": str(cell.id), "value": value})
            if value == cell.value:
                continue
            self.repo(Correction).add(
                Correction(
                    scan_id=scan.id,
                    cell_id=cell.id,
                    kind=cell.kind,
                    hole_number=cell.hole_number,
                    player_position=cell.player_position,
                    previous_value=cell.value,
                    new_value=value,
                    original_value=cell.original_value,
                    original_confidence=cell.confidence if not cell.corrected else score(cell.signals or {}, self.settings.weights),
                    original_band=cell.original_band,
                    ocr_value=cell.ocr_value,
                    vision_value=cell.vision_value,
                    template_id=scan.template_id,
                    user_id=self.actor.user_id,
                )
            )
            cell.value = value
            cell.corrected = value != cell.original_value
            if cell.kind is CellKind.NAME and cell.player_position is not None:
                changed_names.add(cell.player_position)
        self.session.flush()
        if changed_names:
            self._rematch_names(scan, changed_names, cells.values())
        self.audit("scan.cells_edited", "scan", scan.id, {"edits": len(edits)})
        self.other(ScanComputer).recompute(scan)
        return scan

    def _rematch_names(self, scan: Scan, positions: set[int], cells: Any) -> None:
        golfers = self.other(GolferService)
        entries = golfers.entries()
        names = {c.player_position: c.value for c in cells if c.kind is CellKind.NAME}
        for player in self.repo(ScanPlayer).list(ScanPlayer.scan_id == scan.id, ScanPlayer.position.in_(positions)):
            name = names.get(player.position, "")
            player.name_text = name[:120] or None
            candidates = golfers.candidates(name, 5, entries)
            player.golfer_candidates = [
                {"golfer_id": c.golfer_id, "display_name": c.display_name, "score": c.score} for c in candidates
            ]
            if player.auto_linked or player.golfer_id is None:
                linked = name_match.auto_link(
                    candidates, self.settings.name_match_autolink_threshold, self.settings.name_match_autolink_margin
                )
                player.golfer_id = uuid.UUID(linked.golfer_id) if linked else None
                player.auto_linked = linked is not None
        self.session.flush()

    def update_player(self, scan_id: uuid.UUID, position: int, data: dict[str, Any]) -> Scan:
        scan = self._needs_review(scan_id)
        player = self.repo(ScanPlayer).first(ScanPlayer.scan_id == scan.id, ScanPlayer.position == position)
        if player is None:
            raise AppError("not_found", "Player not found", {"resource": "scan_player"})
        if "golfer_id" in data:
            if data["golfer_id"] is not None:
                golfer = self.other(GolferService).get(data["golfer_id"])
                if golfer.erased_at is not None:
                    raise AppError("golfer_erased")
            player.golfer_id = data["golfer_id"]
            player.auto_linked = False
        if "tee_id" in data:
            if data["tee_id"] is not None:
                if scan.course_id is None:
                    raise AppError("not_found", "Tee not found", {"resource": "tee"})
                self.other(CourseService).get_tee(scan.course_id, data["tee_id"])
            player.tee_id = data["tee_id"]
        if "handicap_index" in data:
            hi = data["handicap_index"]
            player.handicap_index = Decimal(str(hi)) if hi is not None else None
            player.handicap_source = HandicapSource.MANUAL if hi is not None else HandicapSource.NONE
        if data.get("status") is not None:
            player.status = PlayerStatus(data["status"])
        if "override_reason" in data:
            player.override_reason = data["override_reason"]
        self.session.flush()
        self.audit("scan.player_updated", "scan", scan.id, {"position": position, **{k: str(v) for k, v in data.items()}})
        self.other(ScanComputer).recompute(scan)
        return scan

    def approve(self, scan_id: uuid.UUID, overrides: dict[int, str]) -> tuple[Scan, list[Round]]:
        scan = self._needs_review(scan_id)
        rounds = self.other(ApprovalService).approve(scan, auto=False, overrides=overrides)
        return scan, rounds

    def reject(self, scan_id: uuid.UUID, reason: RejectReason, note: str | None) -> Scan:
        scan = self.get(scan_id)
        if scan.status not in _REJECTABLE:
            raise AppError("scan_invalid_status", details={"status": scan.status.value})
        scan.status = ScanStatus.REJECTED
        scan.rejected_reason = reason
        scan.rejected_note = note
        scan.reviewed_by_user_id = self.actor.user_id
        self.session.flush()
        self.audit("scan.rejected", "scan", scan.id, {"reason": reason.value})
        self.other(WebhookService).emit(WebhookEventType.SCAN_REJECTED, {"scan_id": str(scan.id), "reason": reason.value})
        return scan

    def reprocess(self, scan_id: uuid.UUID) -> Scan:
        scan = self.get(scan_id)
        if scan.status not in _REPROCESSABLE or scan.rejected_reason in QUALITY_REJECT_REASONS:
            raise AppError("scan_invalid_status", details={"status": scan.status.value})
        if scan.image_deleted_at is not None:
            raise AppError("image_deleted")
        scan.status = ScanStatus.PROCESSING
        scan.rejected_reason = None
        scan.rejected_note = None
        scan.error_code = None
        scan.score_mode = None
        self.session.flush()
        self.audit("scan.reprocessed", "scan", scan.id)
        self.enqueue_scan(scan.id, "reprocess")
        return scan

    def reopen(self, scan_id: uuid.UUID) -> Scan:
        scan = self.get(scan_id)
        if scan.status not in DONE_STATUSES:
            raise AppError("scan_invalid_status", details={"status": scan.status.value})
        competition = self.repo(Competition).get(scan.competition_id)
        if competition is not None and competition.status is CompetitionStatus.PUBLISHED:
            raise AppError("competition_published")
        self.other(ApprovalService).delete_rounds(scan)
        scan.status = ScanStatus.NEEDS_REVIEW
        scan.approved_at = None
        self.session.flush()
        self.audit("scan.reopened", "scan", scan.id)
        self.other(ScanComputer).recompute(scan)
        return scan

    def delete(self, scan_id: uuid.UUID) -> None:
        scan = self.get(scan_id)
        if scan.status in DONE_STATUSES:
            raise AppError("scan_invalid_status", details={"status": scan.status.value})
        blobs = self.container.blobs
        blobs.delete(scan.blob_path)
        if scan.extraction_blob_path:
            blobs.delete(scan.extraction_blob_path)
        self.repo(Correction).delete_where(Correction.scan_id == scan.id)
        self.repo(ScanCell).delete_where(ScanCell.scan_id == scan.id)
        self.repo(Round).delete_where(Round.scan_id == scan.id)
        self.repo(ScanPlayer).delete_where(ScanPlayer.scan_id == scan.id)
        self.repo(UsageEvent).update_where({"scan_id": None}, UsageEvent.scan_id == scan.id)
        self.repo(Scan).update_where({"duplicate_of_scan_id": None}, Scan.duplicate_of_scan_id == scan.id)
        self.repo(Template).update_where({"created_from_scan_id": None}, Template.created_from_scan_id == scan.id)
        self.audit("scan.deleted", "scan", scan.id, {"status": scan.status.value})
        self.repo(Scan).delete(scan)
        self.session.flush()

