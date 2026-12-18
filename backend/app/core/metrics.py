"""Custom metrics (ARCHITECTURE §10) via the OpenTelemetry API; a no-op meter when no SDK is configured."""

from __future__ import annotations

import time
from collections.abc import Iterator
from contextlib import contextmanager

from opentelemetry import metrics

_meter = metrics.get_meter("cardsnap")
_scans_registered = _meter.create_counter("scans.registered")
_scans_completed = _meter.create_counter("scans.completed")
_step_duration = _meter.create_histogram("pipeline.step.duration_ms", unit="ms")
_band_count = _meter.create_counter("confidence.band.count")


def scan_registered() -> None:
    _scans_registered.add(1)


def scan_completed(status: str) -> None:
    _scans_completed.add(1, {"status": status})


def band_counted(band: str, count: int) -> None:
    _band_count.add(count, {"band": band})


@contextmanager
def step(name: str) -> Iterator[None]:
    started = time.perf_counter()
    try:
        yield
    finally:
        _step_duration.record((time.perf_counter() - started) * 1000, {"step": name})
