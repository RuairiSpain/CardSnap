"""In-process JobQueue: jobs run after the request's unit of work commits (QUEUE_BACKEND=inline)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta

from app.services.ports import ScanJob, WebhookJob

ScanHandler = Callable[[ScanJob], None]
WebhookHandler = Callable[[WebhookJob], None]


class InlineJobQueue:
    def __init__(self) -> None:
        self.pending_scans: list[ScanJob] = []
        self.pending_webhooks: list[WebhookJob] = []
        self.delayed_webhooks: list[tuple[WebhookJob, timedelta]] = []
        self.scan_handler: ScanHandler | None = None
        self.webhook_handler: WebhookHandler | None = None

    def enqueue_scan(self, job: ScanJob) -> None:
        self.pending_scans.append(job)

    def enqueue_webhook(self, job: WebhookJob, delay: timedelta | None = None) -> None:
        if delay is not None and delay.total_seconds() > 0:
            # Retries with back-off are not replayed in-process; they stay inspectable for tests.
            self.delayed_webhooks.append((job, delay))
            return
        self.pending_webhooks.append(job)

    def flush(self) -> None:
        """Run pending jobs (handlers may enqueue more jobs, which are run too)."""
        while self.pending_scans or self.pending_webhooks:
            if self.pending_scans:
                job = self.pending_scans.pop(0)
                if self.scan_handler is not None:
                    self.scan_handler(job)
                continue
            hook = self.pending_webhooks.pop(0)
            if self.webhook_handler is not None:
                self.webhook_handler(hook)
