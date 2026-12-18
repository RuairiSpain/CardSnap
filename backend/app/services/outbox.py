"""Transactional outbox: queue messages are sent only after the unit of work commits, so a worker can never pick
up a job for a row that is not yet visible (or was rolled back)."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from sqlalchemy import event
from sqlalchemy.orm import Session, sessionmaker

from app.services.ports import JobQueue, ScanJob, WebhookJob

_KEY = "cardsnap_outbox"


def _jobs(session: Session) -> list[tuple[str, Any, timedelta | None]]:
    jobs: list[tuple[str, Any, timedelta | None]] = session.info.setdefault(_KEY, [])
    return jobs


def add_scan_job(session: Session, job: ScanJob) -> None:
    _jobs(session).append(("scan", job, None))


def add_webhook_job(session: Session, job: WebhookJob, delay: timedelta | None = None) -> None:
    _jobs(session).append(("webhook", job, delay))


def dispatch(session: Session, queue: JobQueue) -> None:
    jobs = session.info.pop(_KEY, [])
    for kind, job, delay in jobs:
        if kind == "scan":
            queue.enqueue_scan(job)
        else:
            queue.enqueue_webhook(job, delay)


def discard(session: Session) -> None:
    session.info.pop(_KEY, None)


def install(factory: sessionmaker[Session], queue: JobQueue) -> None:
    def _after_commit(session: Session) -> None:
        dispatch(session, queue)

    def _after_rollback(session: Session) -> None:
        discard(session)

    event.listen(factory, "after_commit", _after_commit)
    event.listen(factory, "after_rollback", _after_rollback)
