"""Accuracy analytics from staff corrections and the anonymised evaluation dataset (SPEC X7, API.md §10.8/§11)."""

from __future__ import annotations

import hashlib
import json
import uuid
from collections import defaultdict
from collections.abc import Iterator
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.db.models import Course, Scan, ScanCell, Template
from app.domain.enums import DONE_STATUSES, ScanStatus


def _bounds(date_from: date | None, date_to: date | None) -> list[sa.ColumnElement[bool]]:
    criteria: list[sa.ColumnElement[bool]] = [Scan.status.in_(DONE_STATUSES), Scan.approved_at.is_not(None)]
    if date_from is not None:
        criteria.append(Scan.approved_at >= datetime.combine(date_from, time.min, UTC))
    if date_to is not None:
        criteria.append(Scan.approved_at < datetime.combine(date_to + timedelta(days=1), time.min, UTC))
    return criteria


def _bucket() -> dict[str, int]:
    return {"total": 0, "corrected": 0}


def accuracy(session: Session, club_id: uuid.UUID | None, date_from: date | None, date_to: date | None) -> dict[str, Any]:
    criteria = _bounds(date_from, date_to)
    if club_id is not None:
        criteria.append(Scan.club_id == club_id)
    scans = {s.id: s for s in session.scalars(sa.select(Scan).where(*criteria))}
    by_band: dict[str, dict[str, int]] = defaultdict(_bucket)
    by_kind: dict[str, dict[str, int]] = defaultdict(_bucket)
    by_template: dict[uuid.UUID, dict[str, int]] = defaultdict(_bucket)
    by_club: dict[uuid.UUID, dict[str, int]] = defaultdict(_bucket)
    weekly: dict[date, dict[str, int]] = defaultdict(lambda: {"cells_total": 0, "cells_corrected": 0})
    total = corrected = 0
    if scans:
        cells = session.scalars(sa.select(ScanCell).where(ScanCell.scan_id.in_(list(scans))))
        for cell in cells:
            scan = scans[cell.scan_id]
            fixed = int(cell.value != cell.original_value)
            total += 1
            corrected += fixed
            for bucket in (by_band[cell.original_band.value], by_kind[cell.kind.value], by_club[scan.club_id]):
                bucket["total"] += 1
                bucket["corrected"] += fixed
            if scan.template_id is not None:
                by_template[scan.template_id]["total"] += 1
                by_template[scan.template_id]["corrected"] += fixed
            approved = scan.approved_at.date() if scan.approved_at else date.min
            week = approved - timedelta(days=approved.weekday())
            weekly[week]["cells_total"] += 1
            weekly[week]["cells_corrected"] += fixed
    templates = {t.id: t for t in session.scalars(sa.select(Template).where(Template.id.in_(list(by_template))))} if by_template else {}
    course_ids = {t.course_id for t in templates.values()}
    courses = {c.id: c.name for c in session.scalars(sa.select(Course).where(Course.id.in_(course_ids)))} if course_ids else {}
    result: dict[str, Any] = {
        "scans_reviewed": len(scans),
        "cells_total": total,
        "cells_corrected": corrected,
        "cell_accuracy": round(1 - corrected / total, 4) if total else None,
        "auto_approved_scans": sum(1 for s in scans.values() if s.status is ScanStatus.AUTO_APPROVED),
        "by_band": dict(by_band),
        "by_kind": dict(by_kind),
        "by_template": [
            {
                "template_id": str(tid),
                "course_name": courses.get(templates[tid].course_id) if tid in templates else None,
                "version": templates[tid].version if tid in templates else None,
                **counts,
            }
            for tid, counts in sorted(by_template.items(), key=lambda kv: str(kv[0]))
        ],
        "weekly": [{"week_start": w.isoformat(), **counts} for w, counts in sorted(weekly.items())],
    }
    if club_id is None:
        result["by_club"] = [{"club_id": str(cid), **counts} for cid, counts in sorted(by_club.items(), key=lambda kv: str(kv[0]))]
    return result


def club_hash(club_id: uuid.UUID) -> str:
    return hashlib.sha256(f"cardsnap:{club_id}".encode()).hexdigest()[:16]


def evaluation_dataset(session: Session, date_from: date | None, date_to: date | None) -> Iterator[str]:
    """NDJSON lines, one per cell of approved scans (corrected or approved), anonymised by club hash."""
    scans = {s.id: s for s in session.scalars(sa.select(Scan).where(*_bounds(date_from, date_to)))}
    if not scans:
        return
    for cell in session.scalars(sa.select(ScanCell).where(ScanCell.scan_id.in_(list(scans))).order_by(ScanCell.scan_id, ScanCell.id)):
        scan = scans[cell.scan_id]
        yield json.dumps(
            {
                "scan_id": str(scan.id),
                "club_id_hash": club_hash(scan.club_id),
                "template_id": str(scan.template_id) if scan.template_id else None,
                "kind": cell.kind.value,
                "hole_number": cell.hole_number,
                "ocr_value": cell.ocr_value,
                "vision_value": cell.vision_value,
                "original_value": cell.original_value,
                "final_value": cell.value,
                "confidence": cell.confidence,
                "band": cell.original_band.value,
                "signals": cell.signals,
                "polygon": cell.polygon,
                "image_blob_path": scan.blob_path if scan.image_deleted_at is None else None,
            }
        ) + "\n"
