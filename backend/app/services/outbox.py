"""Database-backed transactional outbox for scan and webhook jobs."""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

import sqlalchemy as sa
from sqlalchemy import event
from sqlalchemy.orm import Session, sessionmaker

from app.db.models import OutboxMessage
from app.services.ports import JobQueue, ScanJob, WebhookJob

logger = logging.getLogger(__name__)
_INTERNAL_KEY = "cardsnap_outbox_dispatch"
_LEASE = timedelta(minutes=1)
_BATCH_SIZE = 100
_RETRY_DELAYS = (
    timedelta(seconds=2),
    timedelta(seconds=5),
    timedelta(seconds=15),
    timedelta(minutes=1),
    timedelta(minutes=5),
)


def add_scan_job(session: Session, job: ScanJob, now: datetime | None = None) -> OutboxMessage:
    return _add(session, "scan", uuid.UUID(job.club_id), job.to_dict(), now)


def add_webhook_job(
    session: Session, job: WebhookJob, delay: timedelta | None = None, now: datetime | None = None
) -> OutboxMessage:
    current = now or _utcnow()
    return _add(session, "webhook", uuid.UUID(job.club_id), job.to_dict(), current + (delay or timedelta()))


def _add(
    session: Session, kind: str, club_id: uuid.UUID, payload: dict[str, str], available_at: datetime | None
) -> OutboxMessage:
    current = available_at or _utcnow()
    message = OutboxMessage(
        club_id=club_id,
        kind=kind,
        payload=payload,
        available_at=current,
        attempts=0,
    )
    session.add(message)
    return message


def _utcnow() -> datetime:
    from datetime import UTC

    return datetime.now(UTC)


def _retry_delay(attempt: int) -> timedelta:
    return _RETRY_DELAYS[min(max(attempt, 1) - 1, len(_RETRY_DELAYS) - 1)]


def _scan_job(payload: dict[str, Any]) -> ScanJob:
    return ScanJob(payload["scan_id"], payload["club_id"], payload["reason"], payload["enqueued_at"])


def _webhook_job(payload: dict[str, Any]) -> WebhookJob:
    return WebhookJob(payload["delivery_id"], payload["club_id"])


def dispatch_pending(
    factory: sessionmaker[Session],
    queue: JobQueue,
    now: datetime,
    *,
    limit: int = _BATCH_SIZE,
) -> int:
    """Claim and publish due messages. Queue failures remain durable and become eligible for retry."""
    session = factory()
    session.info[_INTERNAL_KEY] = True
    try:
        due = (
            sa.select(OutboxMessage)
            .where(
                OutboxMessage.dispatched_at.is_(None),
                OutboxMessage.available_at <= now,
                sa.or_(OutboxMessage.locked_until.is_(None), OutboxMessage.locked_until <= now),
            )
            .order_by(OutboxMessage.available_at, OutboxMessage.id)
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
        messages = list(session.scalars(due))
        claims: dict[uuid.UUID, uuid.UUID] = {}
        for message in messages:
            token = uuid.uuid4()
            claims[message.id] = token
            message.claim_token = token
            message.locked_until = now + _LEASE
            message.attempts += 1
        session.commit()

        dispatched = 0
        for message in messages:
            token = claims[message.id]
            try:
                if message.kind == "scan":
                    queue.enqueue_scan(_scan_job(message.payload))
                else:
                    queue.enqueue_webhook(_webhook_job(message.payload))
            except Exception as exc:
                error = f"{type(exc).__name__}: {exc}"[:500]
                logger.warning("outbox dispatch failed for %s: %s", message.id, error)
                session.execute(
                    sa.update(OutboxMessage)
                    .where(OutboxMessage.id == message.id, OutboxMessage.claim_token == token)
                    .values(
                        available_at=now + _retry_delay(message.attempts),
                        locked_until=None,
                        claim_token=None,
                        last_error=error,
                    )
                )
                continue
            result = session.execute(
                sa.update(OutboxMessage)
                .where(OutboxMessage.id == message.id, OutboxMessage.claim_token == token)
                .values(
                    dispatched_at=now,
                    locked_until=None,
                    claim_token=None,
                    last_error=None,
                )
            )
            dispatched += result.rowcount
        session.commit()
        return dispatched
    except Exception:
        session.rollback()
        logger.exception("could not dispatch transactional outbox")
        return 0
    finally:
        session.close()


def discard(session: Session) -> None:
    """Compatibility helper; rollback already discards pending outbox rows."""
    session.info.pop(_INTERNAL_KEY, None)


def install(
    factory: sessionmaker[Session],
    queue: JobQueue,
    now: Callable[[], datetime],
) -> None:
    def _after_commit(session: Session) -> None:
        if session.info.get(_INTERNAL_KEY):
            return
        dispatch_pending(factory, queue, now())

    event.listen(factory, "after_commit", _after_commit)
