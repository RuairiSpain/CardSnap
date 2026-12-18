"""Daily retention sweep: scan images/extractions past each club's retention and stale upload intents (ADR-0015)."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta

import sqlalchemy as sa

from app.core.container import Container
from app.db.models import Club, Scan, UploadIntent
from app.services.upload_service import UPLOAD_MAX_AGE

logger = logging.getLogger(__name__)
BATCH_SIZE = 1000


@dataclass
class SweepResult:
    images_deleted: int = 0
    uploads_deleted: int = 0


def _sweep_club_scans(container: Container, club_id: object, cutoff: datetime) -> int:
    deleted = 0
    while True:
        with container.session() as session:
            scans = list(
                session.scalars(
                    sa.select(Scan)
                    .where(Scan.club_id == club_id, Scan.created_at < cutoff, Scan.image_deleted_at.is_(None))
                    .order_by(Scan.created_at, Scan.id)
                    .limit(BATCH_SIZE)
                )
            )
            for scan in scans:
                container.blobs.delete(scan.blob_path)
                if scan.extraction_blob_path:
                    container.blobs.delete(scan.extraction_blob_path)
                scan.image_deleted_at = container.clock.now()
            deleted += len(scans)
        if len(scans) < BATCH_SIZE:
            return deleted


def _sweep_uploads(container: Container, cutoff: datetime) -> int:
    deleted = 0
    while True:
        with container.session() as session:
            intents = list(
                session.scalars(
                    sa.select(UploadIntent)
                    .where(UploadIntent.consumed_at.is_(None), UploadIntent.created_at < cutoff)
                    .order_by(UploadIntent.created_at, UploadIntent.id)
                    .limit(BATCH_SIZE)
                )
            )
            for intent in intents:
                container.blobs.delete(intent.blob_path)
                # Mark as handled so the sweep is idempotent; the row stays for the audit trail.
                intent.consumed_at = container.clock.now()
            deleted += len(intents)
        if len(intents) < BATCH_SIZE:
            return deleted


def run_retention_sweep(container: Container, now: datetime) -> SweepResult:
    result = SweepResult()
    with container.session() as session:
        clubs = [(c.id, c.retention_days) for c in session.scalars(sa.select(Club).where(Club.deleted_at.is_(None)))]
    for club_id, days in clubs:
        result.images_deleted += _sweep_club_scans(container, club_id, now - timedelta(days=days))
    result.uploads_deleted = _sweep_uploads(container, now - UPLOAD_MAX_AGE)
    logger.info("retention sweep: %s images, %s uploads", result.images_deleted, result.uploads_deleted)
    return result
