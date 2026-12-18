"""Scan processing pipeline (SPEC §3.5 steps 1-14, ARCHITECTURE §5)."""

from __future__ import annotations

import hashlib
import json
import logging
import posixpath
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from app.core import metrics
from app.core.clock import iso
from app.core.config import TEMPLATE_MATCH_MIN_INLIERS
from app.core.errors import AppError
from app.core.image_safety import ImageRejectedError
from app.db.models import Correction, Course, Scan, ScanCell, ScanPlayer, Template
from app.domain import confidence, duplicates, merge, template_geometry
from app.domain.card import detect_score_mode
from app.domain.enums import (
    QUALITY_REJECT_REASONS,
    SIGNATURE_KINDS,
    CellKind,
    ConfidenceBand,
    HandicapSource,
    PlayerStatus,
    RejectReason,
    ScanStatus,
    ScoreMode,
    ScoreModeRequest,
    TemplateSource,
    TemplateStatus,
    WarningCode,
    WebhookEventType,
)
from app.domain.name_match import auto_link
from app.domain.template_geometry import Box, CellSpec
from app.domain.values import normalize_value
from app.services.approval import ApprovalService
from app.services.auto_layout import AutoLayoutService
from app.services.base import Service
from app.services.course_service import CourseService
from app.services.golfer_service import GolferService
from app.services.ports import (
    AdapterError,
    Alignment,
    OcrResult,
    OcrUnavailableError,
    VisionResult,
    VisionUnavailableError,
)
from app.services.scan_compute import ScanComputer, warning
from app.services.template_service import TemplateService
from app.services.upload_service import UploadService
from app.services.usage_service import UsageService
from app.services.webhook_service import WebhookService

logger = logging.getLogger(__name__)
INK_THRESHOLD = 0.02
SIGNED = "signed"
_FULL_CARD = Box(0.0, 0.0, 1.0, 1.0)


@dataclass
class CellDraft:
    spec: CellSpec
    ocr: str | None
    ocr_confidence: float | None
    vision: str | None
    polygon: list[list[float]] | None
    value: str = ""
    extracted_value: str = ""
    reviewed: bool = False


def vision_values(result: VisionResult | None) -> dict[str, str | None]:
    """Vision output keyed by cell key (raw strings)."""
    if result is None:
        return {}
    values: dict[str, str | None] = {}
    if result.date is not None:
        values[template_geometry.cell_key(None, CellKind.DATE, None, "date")] = result.date
    if result.competition_name is not None:
        values[template_geometry.cell_key(None, CellKind.TEXT, None, "competition_name")] = result.competition_name
    for p in result.players:
        values[template_geometry.cell_key(p.position, CellKind.NAME, None, None)] = p.name
        values[template_geometry.cell_key(p.position, CellKind.HCP, None, None)] = p.handicap
        for hole in p.holes:
            values[template_geometry.cell_key(p.position, CellKind.SCORE, hole.hole, None)] = hole.score
            values[template_geometry.cell_key(p.position, CellKind.POINTS, hole.hole, None)] = hole.points
        totals = {
            CellKind.OUT: p.out,
            CellKind.IN: p.in_,
            CellKind.TOTAL: p.total,
            CellKind.POINTS_OUT: p.points_out,
            CellKind.POINTS_IN: p.points_in,
            CellKind.POINTS_TOTAL: p.points_total,
        }
        for kind, value in totals.items():
            values[template_geometry.cell_key(p.position, kind, None, None)] = value
    return values


def vision_only_specs(result: VisionResult | None) -> list[CellSpec]:
    """Cells to create when there is no template (no polygons)."""
    if result is None:
        return []
    specs: list[CellSpec] = []
    for p in result.players:
        specs.append(CellSpec(p.position, CellKind.NAME, None, None, _FULL_CARD))
        if p.handicap is not None:
            specs.append(CellSpec(p.position, CellKind.HCP, None, None, _FULL_CARD))
        for hole in p.holes:
            if hole.score is not None:
                specs.append(CellSpec(p.position, CellKind.SCORE, hole.hole, None, _FULL_CARD))
            if hole.points is not None:
                specs.append(CellSpec(p.position, CellKind.POINTS, hole.hole, None, _FULL_CARD))
        for kind, value in (
            (CellKind.OUT, p.out),
            (CellKind.IN, p.in_),
            (CellKind.TOTAL, p.total),
            (CellKind.POINTS_OUT, p.points_out),
            (CellKind.POINTS_IN, p.points_in),
            (CellKind.POINTS_TOTAL, p.points_total),
        ):
            if value is not None:
                specs.append(CellSpec(p.position, kind, None, None, _FULL_CARD))
    return specs


def ocr_values(result: OcrResult | None, specs: Sequence[CellSpec]) -> dict[str, tuple[str, float | None]]:
    """OCR text per cell (words left-to-right) and the min word confidence; '' when OCR saw nothing."""
    if result is None:
        return {}
    boxes = [template_geometry.polygon_bbox(list(w.polygon)) if w.polygon else Box(0, 0, 0, 0) for w in result.words]
    assigned = template_geometry.assign_words(boxes, [s.box for s in specs])
    out: dict[str, tuple[str, float | None]] = {}
    for idx, spec in enumerate(specs):
        word_ids = sorted(assigned.get(idx, []), key=lambda w: boxes[w].x)
        if not word_ids:
            out[spec.key] = ("", None)
            continue
        text = " ".join(result.words[w].text for w in word_ids)
        out[spec.key] = (text, min(result.words[w].confidence for w in word_ids))
    return out


class Pipeline(Service):
    # --- step 1 ---------------------------------------------------------------------------------

    def start(self, scan_id: uuid.UUID) -> Scan | None:
        scan = self.repo(Scan).get(scan_id)
        if scan is None or scan.status not in (ScanStatus.UPLOADED, ScanStatus.PROCESSING):
            return None
        scan.status = ScanStatus.PROCESSING
        scan.processing_started_at = self.now()
        scan.attempt_count = (scan.attempt_count or 0) + 1
        scan.error_code = None
        self.session.flush()
        return scan

    def fail(self, scan_id: uuid.UUID, error_code: str, detail: str) -> None:
        scan = self.repo(Scan).get(scan_id)
        if scan is None or scan.status not in (ScanStatus.UPLOADED, ScanStatus.PROCESSING):
            return
        scan.status = ScanStatus.FAILED
        scan.error_code = error_code
        scan.error_detail = detail[:2000]
        scan.processing_finished_at = self.now()
        self.session.flush()
        metrics.scan_completed(ScanStatus.FAILED.value)

    # --- steps 2-14 -----------------------------------------------------------------------------

    def process(self, scan: Scan, *, final_attempt: bool) -> None:
        with metrics.step("load"):
            try:
                image = self.other(UploadService).read_image(scan.blob_path, scan.content_type)
            except ImageRejectedError as exc:
                logger.warning("scan %s image rejected: %s", scan.id, exc.reason)
                self.reject(scan, RejectReason.QUALITY_NO_CARD)
                return
        scan.sha256 = hashlib.sha256(image).hexdigest()
        scan.size_bytes = len(image)
        warnings: list[dict[str, Any]] = []
        with metrics.step("quality"):
            try:
                quality = self.container.aligner.assess_quality(image)
            except ValueError:
                self.reject(scan, RejectReason.QUALITY_NO_CARD)
                return
        scan.image_width, scan.image_height = quality.width, quality.height
        scan.quality = {
            "blur_score": quality.blur_score,
            "glare_ratio": quality.glare_ratio,
            "card_detected": quality.card_quad is not None,
            "alignment_inliers": None,
        }
        s = self.settings
        if quality.blur_score < s.quality_blur_reject:
            self.reject(scan, RejectReason.QUALITY_BLUR)
            return
        if quality.glare_ratio > s.quality_glare_reject:
            self.reject(scan, RejectReason.QUALITY_GLARE)
            return
        if quality.blur_score < s.quality_blur_warn:
            warnings.append(warning(WarningCode.BLUR_MODERATE))
        if quality.glare_ratio >= s.quality_glare_warn:
            warnings.append(warning(WarningCode.GLARE_MODERATE))

        with metrics.step("template"):
            template, alignment = self.resolve_template(scan, image, warnings)
        with metrics.step("align"):
            if template is not None and alignment is None:
                alignment = self.container.aligner.align(image, self.container.blobs.get_bytes(template.reference_blob_path))
            if alignment is not None and alignment.inliers < s.align_min_inliers:
                alignment = None
        if alignment is None and quality.card_quad is None:
            self.reject(scan, RejectReason.QUALITY_NO_CARD)
            return
        if template is not None and alignment is None:
            warnings.append(warning(WarningCode.ALIGNMENT_WEAK, detail="vision_only"))
        elif alignment is not None and alignment.inliers < s.align_weak_inliers:
            warnings.append(warning(WarningCode.ALIGNMENT_WEAK))
        scan.template_id = template.id if template else None
        scan.homography = [list(row) for row in alignment.homography] if alignment else None
        scan.quality = {**scan.quality, "alignment_inliers": alignment.inliers if alignment else None}
        aligned = alignment.aligned_image if alignment else image

        specs = template_geometry.cell_specs(template.definition) if template and alignment else []
        with metrics.step("ocr"):
            ocr = self._read_ocr(aligned, scan.blob_path, final_attempt) if specs else None
        with metrics.step("vision"):
            summary = template_geometry.summarize(template.definition) if template else ""
            hint = len(template_geometry.players_in(template.definition)) if template else None
            vision = self._read_vision(aligned, summary, hint or None, scan.blob_path, final_attempt)
        if not specs:
            specs = vision_only_specs(vision)
        drafts = self._drafts(specs, ocr, vision, alignment)
        with metrics.step("merge"):
            positions = self._merge(scan, drafts, image)
        self._reapply_corrections(scan, drafts)
        if vision is not None and template is not None and len(vision.players) != len(positions):
            warnings.append(warning(WarningCode.PLAYER_COUNT_MISMATCH, detail=f"vision={len(vision.players)}"))
        self._signature_warnings(drafts, positions, warnings)
        self._duplicates(scan, aligned, warnings)
        scan.ocr_model = ocr.model if ocr else None
        scan.vision_model = vision.model if vision else None
        scan.warnings = warnings
        with metrics.step("persist"):
            self._persist(scan, drafts, positions)
            self.other(ScanComputer).recompute(scan)
        self._store_extraction(scan, ocr, vision, drafts)
        self._finish(scan)

    # --- helpers --------------------------------------------------------------------------------

    def reject(self, scan: Scan, reason: RejectReason) -> None:
        scan.status = ScanStatus.REJECTED
        scan.rejected_reason = reason
        scan.processing_finished_at = self.now()
        if reason in QUALITY_REJECT_REASONS:
            self.other(UsageService).credit(scan.id)
        self.session.flush()
        self.audit("scan.rejected", "scan", scan.id, {"reason": reason.value, "system": True})
        self.other(WebhookService).emit(WebhookEventType.SCAN_REJECTED, {"scan_id": str(scan.id), "reason": reason.value})
        metrics.scan_completed(ScanStatus.REJECTED.value)

    def resolve_template(
        self, scan: Scan, image: bytes, warnings: list[dict[str, Any]]
    ) -> tuple[Template | None, Alignment | None]:
        courses = self.other(CourseService)
        course = self.repo(Course).get(scan.course_id)
        if course is not None:
            template = courses.active_template(course.id)
            if template is None:
                template = self._draft_template(scan, course, image)
                if template is not None:
                    warnings.append(warning(WarningCode.TEMPLATE_DRAFT_PENDING))
            return template, None
        best: tuple[Template, Alignment] | None = None
        for candidate in self.repo(Template).list(Template.status == TemplateStatus.ACTIVE):
            aligned = self.container.aligner.align(image, self.container.blobs.get_bytes(candidate.reference_blob_path))
            if aligned is not None and aligned.inliers >= TEMPLATE_MATCH_MIN_INLIERS and (best is None or aligned.inliers > best[1].inliers):
                best = (candidate, aligned)
        if best is None:
            warnings.append(warning(WarningCode.COURSE_UNKNOWN))
            return None, None
        scan.course_id = best[0].course_id
        return best

    def _draft_template(self, scan: Scan, course: Course, image: bytes) -> Template | None:
        """Reuse the latest auto-layout draft of the course, else run auto-layout on this image."""
        drafts = self.repo(Template).list(
            Template.course_id == course.id,
            Template.status == TemplateStatus.DRAFT,
            Template.source == TemplateSource.AUTO_LAYOUT,
            order_by=[Template.version.desc()],
        )
        if drafts:
            return drafts[0]
        templates = self.other(TemplateService)
        try:
            deskewed = self.container.aligner.deskew_card(image)
            source = deskewed.image if deskewed is not None else image
            definition = self.other(AutoLayoutService).infer(source, course.id, source_path=scan.blob_path)
            return templates.create_from_image(
                course.id, image, source=TemplateSource.AUTO_LAYOUT, definition=definition, created_from_scan_id=scan.id
            )
        except AppError as exc:
            logger.info("auto-layout failed for scan %s: %s", scan.id, exc.code)
            return None

    def _read_ocr(self, image: bytes, source_path: str, final_attempt: bool) -> OcrResult | None:
        try:
            return self.container.ocr.read(image, source_path=source_path)
        except OcrUnavailableError:
            if not final_attempt:
                raise
            return None

    def _read_vision(
        self, image: bytes, summary: str, hint: int | None, source_path: str, final_attempt: bool
    ) -> VisionResult | None:
        try:
            return self.container.vision.read_card(image, summary, hint, source_path=source_path)
        except VisionUnavailableError:
            if not final_attempt:
                raise
            return None

    def _drafts(
        self, specs: Sequence[CellSpec], ocr: OcrResult | None, vision: VisionResult | None, alignment: Alignment | None
    ) -> list[CellDraft]:
        ocr_map = ocr_values(ocr, specs) if ocr is not None else {}
        vision_map = vision_values(vision)
        drafts: list[CellDraft] = []
        for spec in specs:
            ocr_text, ocr_conf = ocr_map.get(spec.key, (None, None))
            polygon = None
            if alignment is not None:
                polygon = [[round(x, 5), round(y, 5)] for x, y in template_geometry.box_to_polygon(alignment.homography, spec.box)]
            drafts.append(
                CellDraft(
                    spec=spec,
                    ocr=normalize_value(ocr_text, spec.kind) if ocr is not None else None,
                    ocr_confidence=ocr_conf,
                    vision=normalize_value(vision_map.get(spec.key), spec.kind) if spec.key in vision_map else None,
                    polygon=polygon,
                )
            )
        return drafts

    def _merge(self, scan: Scan, drafts: list[CellDraft], image: bytes) -> list[int]:
        """Merge values; returns the player positions present on the card."""
        holes = self.other(CourseService).effective_holes(scan.course_id, scan.tee_id) if scan.course_id else ()
        pars = {h.number: h.par for h in holes}
        played = sorted(pars) or list(range(1, 19))
        rows: dict[int, dict[tuple[CellKind, int | None], merge.RawCell]] = {}
        for d in drafts:
            if d.spec.kind in SIGNATURE_KINDS:
                d.value = self._signature_value(d, image)
            elif d.spec.player_position is None:
                d.value = merge.merge_value(merge.RawCell(d.ocr, d.vision, d.ocr_confidence), lambda _v: 1.0, lambda _v: 0.5)
            else:
                rows.setdefault(d.spec.player_position, {})[(d.spec.kind, d.spec.hole_number)] = merge.RawCell(
                    d.ocr, d.vision, d.ocr_confidence
                )
        merged = {pos: merge.merge_player_row(row, pars, played) for pos, row in rows.items()}
        for d in drafts:
            if d.spec.player_position in merged and d.spec.kind not in SIGNATURE_KINDS:
                d.value = merged[d.spec.player_position][(d.spec.kind, d.spec.hole_number)]
        present = [
            pos
            for pos, values in merged.items()
            if any(v.strip() for (kind, _), v in values.items() if kind in (CellKind.NAME, CellKind.SCORE, CellKind.POINTS))
        ]
        if scan.score_mode_requested == ScoreModeRequest.AUTO:
            scores = [{h: v for (k, h), v in merged[p].items() if k is CellKind.SCORE and h} for p in present]
            points = [{h: v for (k, h), v in merged[p].items() if k is CellKind.POINTS and h} for p in present]
            scan.score_mode = detect_score_mode(scores, points)
        else:
            scan.score_mode = ScoreMode(scan.score_mode_requested)
        return sorted(present)

    def _signature_value(self, draft: CellDraft, image: bytes) -> str:
        if draft.polygon is not None:
            ratio = self.container.aligner.ink_ratio(image, [(p[0], p[1]) for p in draft.polygon])
            return SIGNED if ratio >= INK_THRESHOLD else ""
        return SIGNED if draft.vision == SIGNED else ""

    @staticmethod
    def _signature_warnings(drafts: Sequence[CellDraft], positions: Sequence[int], warnings: list[dict[str, Any]]) -> None:
        for d in drafts:
            if d.spec.kind is CellKind.MARKER_SIGNATURE and not d.value:
                warnings.append(warning(WarningCode.MARKER_SIGNATURE_MISSING))
            elif d.spec.kind is CellKind.PLAYER_SIGNATURE and not d.value and d.spec.player_position in positions:
                warnings.append(warning(WarningCode.PLAYER_SIGNATURE_MISSING, d.spec.player_position))

    def _duplicates(self, scan: Scan, aligned: bytes, warnings: list[dict[str, Any]]) -> None:
        scan.phash = self.container.aligner.phash(aligned)
        since = self.now() - timedelta(days=self.settings.duplicate_lookback_days)
        others = self.repo(Scan).list(Scan.created_at >= since, Scan.id != scan.id)
        target = duplicates.Fingerprint(str(scan.id), scan.phash, scan.sha256)
        found = duplicates.find_duplicate(
            target, [duplicates.Fingerprint(str(o.id), o.phash, o.sha256) for o in others], self.settings.duplicate_hamming_max
        )
        scan.duplicate_of_scan_id = uuid.UUID(found) if found else None
        if found:
            warnings.append(warning(WarningCode.DUPLICATE_SUSPECTED, detail=found))

    def _persist(self, scan: Scan, drafts: Sequence[CellDraft], positions: Sequence[int]) -> None:
        cells_repo = self.repo(ScanCell)
        existing = {c.cell_key: c for c in cells_repo.list(ScanCell.scan_id == scan.id)}
        keep: set[str] = set()
        for d in drafts:
            if d.spec.player_position is not None and d.spec.player_position not in positions:
                continue
            key = d.spec.key
            keep.add(key)
            cell = existing.get(key) or cells_repo.add(
                ScanCell(
                    id=uuid.uuid4(),
                    scan_id=scan.id,
                    player_position=d.spec.player_position,
                    kind=d.spec.kind,
                    hole_number=d.spec.hole_number,
                    field_key=d.spec.field_key,
                    cell_key=key,
                    band=ConfidenceBand.RED,
                    original_band=ConfidenceBand.RED,
                )
            )
            signals = confidence.empty_signals()
            signals["agreement"] = confidence.agreement(d.ocr, d.vision) if d.spec.kind not in SIGNATURE_KINDS else None
            signals["ocr_confidence"] = d.ocr_confidence
            extracted = d.extracted_value[:80]
            cell.original_value = extracted
            cell.value = d.value[:80]
            cell.ocr_value = d.ocr[:80] if d.ocr is not None else None
            cell.ocr_confidence = d.ocr_confidence
            cell.vision_value = d.vision[:80] if d.vision is not None else None
            cell.signals = signals
            cell.polygon = d.polygon
            cell.corrected = d.reviewed and cell.value != cell.original_value
        corrected_ids = {c.cell_id for c in self.repo(Correction).list(Correction.scan_id == scan.id)}
        for key, cell in existing.items():
            if key not in keep and cell.id not in corrected_ids:
                cells_repo.delete(cell)
        self.session.flush()
        self._persist_players(scan, drafts, positions)

    def _reapply_corrections(self, scan: Scan, drafts: Sequence[CellDraft]) -> None:
        """Keep reviewed cell values authoritative while refreshing their extraction evidence."""
        cells = {c.id: c for c in self.repo(ScanCell).list(ScanCell.scan_id == scan.id)}
        by_key = {cell.cell_key: cell for cell in cells.values()}
        reviewed_ids = {c.cell_id for c in self.repo(Correction).list(Correction.scan_id == scan.id)}
        for draft in drafts:
            draft.extracted_value = draft.value
            existing = by_key.get(draft.spec.key)
            if existing is not None and existing.id in reviewed_ids:
                draft.value = existing.value
                draft.reviewed = True
        if any(draft.reviewed for draft in drafts) and scan.score_mode_requested == ScoreModeRequest.AUTO:
            scan.score_mode = None

    def _persist_players(self, scan: Scan, drafts: Sequence[CellDraft], positions: Sequence[int]) -> None:
        players_repo = self.repo(ScanPlayer)
        existing = {p.position: p for p in players_repo.list(ScanPlayer.scan_id == scan.id)}
        for position, player in existing.items():
            if position not in positions:
                players_repo.delete(player)
        golfers = self.other(GolferService)
        entries = golfers.entries()
        marker = next((d for d in drafts if d.spec.kind is CellKind.MARKER_SIGNATURE), None)
        for position in positions:
            name = next((d.value for d in drafts if d.spec.kind is CellKind.NAME and d.spec.player_position == position), "")
            signature = next(
                (d for d in drafts if d.spec.kind is CellKind.PLAYER_SIGNATURE and d.spec.player_position == position), None
            )
            player = existing.get(position) or players_repo.add(
                ScanPlayer(id=uuid.uuid4(), scan_id=scan.id, position=position, status=PlayerStatus.OK, handicap_source=HandicapSource.NONE)
            )
            candidates = golfers.candidates(name, 5, entries)
            player.name_text = name[:120] or None
            player.golfer_candidates = [
                {"golfer_id": c.golfer_id, "display_name": c.display_name, "score": c.score} for c in candidates
            ]
            linked = auto_link(candidates, self.settings.name_match_autolink_threshold, self.settings.name_match_autolink_margin)
            if player.golfer_id is None or player.auto_linked:
                player.golfer_id = uuid.UUID(linked.golfer_id) if linked else None
                player.auto_linked = linked is not None
            player.marker_signed = bool(marker.value) if marker else None
            player.player_signed = bool(signature.value) if signature else None
        self.session.flush()

    def _store_extraction(self, scan: Scan, ocr: OcrResult | None, vision: VisionResult | None, drafts: Sequence[CellDraft]) -> None:
        path = posixpath.join(posixpath.dirname(scan.blob_path), f"{scan.id}.extraction.json")
        payload = {
            "scan_id": str(scan.id),
            "created_at": iso(self.now()),
            "ocr_model": scan.ocr_model,
            "vision_model": scan.vision_model,
            "ocr_words": [{"text": w.text, "polygon": w.polygon, "confidence": w.confidence} for w in (ocr.words if ocr else ())],
            "vision_players": len(vision.players) if vision else None,
            "cells": [
                {
                    "key": d.spec.key,
                    "ocr": d.ocr,
                    "vision": d.vision,
                    "value": d.extracted_value,
                    "reviewed_value": d.value if d.reviewed else None,
                    "polygon": d.polygon,
                }
                for d in drafts
            ],
        }
        self.container.blobs.put_bytes(path, json.dumps(payload).encode(), "application/json")
        scan.extraction_blob_path = path

    def _finish(self, scan: Scan) -> None:
        scan.processing_finished_at = self.now()
        cells = self.repo(ScanCell).list(ScanCell.scan_id == scan.id)
        approvals = self.other(ApprovalService)
        if approvals.can_auto_approve(scan, self.other(UsageService).club()):
            approvals.approve(scan, auto=True)
        else:
            scan.status = ScanStatus.NEEDS_REVIEW
        self.session.flush()
        for band in ConfidenceBand:
            metrics.band_counted(band.value, sum(1 for c in cells if c.band is band))
        metrics.scan_completed(scan.status.value)


def error_code_of(exc: BaseException) -> str:
    return exc.code if isinstance(exc, AdapterError) else "internal_error"
