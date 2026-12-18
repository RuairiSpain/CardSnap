"""Queue job handlers for the Functions triggers `process_scan` and `deliver_webhook` (ARCHITECTURE §4, §5.2)."""

from __future__ import annotations

import logging
import uuid
from typing import Any

from app.core.container import Container, get_container
from app.core.logging import club_id_var, scan_id_var
from app.services.base import Actor
from app.services.pipeline import Pipeline, error_code_of
from app.services.ports import BlobNotFoundError
from app.services.webhook_service import WebhookService

logger = logging.getLogger(__name__)


def _uuid(value: Any) -> uuid.UUID | None:
    try:
        return uuid.UUID(str(value))
    except (TypeError, ValueError):
        return None


def handle_scan_job(message: dict[str, Any], dequeue_count: int = 1, container: Container | None = None) -> None:
    """Process one scan. Idempotent: messages for scans not in uploaded/processing are acknowledged.

    Transient failures re-raise so the queue redelivers; on the last attempt the scan is marked `failed`.
    """
    container = container or get_container()
    scan_id = _uuid(message.get("scan_id"))
    club_id = _uuid(message.get("club_id"))
    if scan_id is None or club_id is None:
        logger.warning("discarding malformed scan job: %s", message)
        return
    scan_id_var.set(str(scan_id))
    club_id_var.set(str(club_id))
    final_attempt = dequeue_count >= container.settings.scan_max_attempts
    try:
        with container.session() as session:
            pipeline = Pipeline(session, container, Actor.system(club_id))
            scan = pipeline.start(scan_id)
            if scan is None:
                return
            session.commit()
            pipeline.process(scan, final_attempt=final_attempt)
    except Exception as exc:
        code = "image_missing" if isinstance(exc, BlobNotFoundError) else error_code_of(exc)
        logger.exception("scan processing failed (attempt %s): %s", dequeue_count, code)
        if not final_attempt:
            raise
        with container.session() as session:
            Pipeline(session, container, Actor.system(club_id)).fail(scan_id, code, f"{type(exc).__name__}: {exc}")


def handle_webhook_job(message: dict[str, Any], dequeue_count: int = 1, container: Container | None = None) -> None:
    """Deliver one webhook; back-off retries are scheduled by the service, so errors are not re-raised."""
    container = container or get_container()
    delivery_id = _uuid(message.get("delivery_id"))
    club_id = _uuid(message.get("club_id"))
    if delivery_id is None or club_id is None:
        logger.warning("discarding malformed webhook job: %s", message)
        return
    club_id_var.set(str(club_id))
    with container.session() as session:
        WebhookService(session, container, Actor.system(club_id)).deliver(delivery_id)
