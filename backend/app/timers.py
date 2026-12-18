"""Timer jobs: monthly overage invoicing, the retention sweep and the platform dashboard rollup (ARCHITECTURE §4)."""

from __future__ import annotations

from datetime import datetime

from app.core.container import Container, get_container
from app.services import billing_service, outbox, platform_dashboard_service, retention_service


def run_monthly_overage(now: datetime | None = None, container: Container | None = None) -> list[str]:
    container = container or get_container()
    return billing_service.run_monthly_overage(container, now or container.clock.now())


def run_retention_sweep(now: datetime | None = None, container: Container | None = None) -> retention_service.SweepResult:
    container = container or get_container()
    return retention_service.run_retention_sweep(container, now or container.clock.now())


def run_platform_rollup(now: datetime | None = None, container: Container | None = None) -> list[str]:
    """Nightly rollup of the last completed UTC days into platform_daily_stats (ADR-0027)."""
    container = container or get_container()
    return platform_dashboard_service.run_rollup(container, now or container.clock.now())


def run_outbox_dispatch(now: datetime | None = None, container: Container | None = None) -> int:
    """Publish due durable outbox messages left after a queue failure or process restart."""
    container = container or get_container()
    return outbox.dispatch_pending(container.session_factory, container.queue, now or container.clock.now())
