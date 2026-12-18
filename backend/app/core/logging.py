"""Structured JSON logging with request context (NFR-6)."""

from __future__ import annotations

import json
import logging
import sys
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any

from app.core.log_redaction import RedactingFilter, redact, redact_value

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)
club_id_var: ContextVar[str | None] = ContextVar("club_id", default=None)
user_id_var: ContextVar[str | None] = ContextVar("user_id", default=None)
scan_id_var: ContextVar[str | None] = ContextVar("scan_id", default=None)

_CONTEXT_VARS = {"request_id": request_id_var, "club_id": club_id_var, "user_id": user_id_var, "scan_id": scan_id_var}


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat().replace("+00:00", "Z"),
            "level": record.levelname,
            "logger": record.name,
            "message": redact(record.getMessage()),
        }
        for key, var in _CONTEXT_VARS.items():
            value = var.get()
            if value is not None:
                payload[key] = value
        extra = getattr(record, "extra_fields", None)
        if isinstance(extra, dict):
            payload.update(redact_value(extra))
        if record.exc_info:
            payload["exc_info"] = redact(self.formatException(record.exc_info))
        return json.dumps(payload, default=str)


def configure_logging(level: str = "INFO", appinsights_connection_string: str = "") -> None:
    root = logging.getLogger()
    root.setLevel(level.upper())
    if not any(isinstance(h.formatter, JsonFormatter) for h in root.handlers):
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(JsonFormatter())
        root.addHandler(handler)
    if appinsights_connection_string:
        _configure_azure_monitor(appinsights_connection_string)
    # Every handler (stdout JSON and the Azure Monitor exporter) sees redacted records only.
    for handler in root.handlers:
        if not any(isinstance(f, RedactingFilter) for f in handler.filters):
            handler.addFilter(RedactingFilter())


def _configure_azure_monitor(connection_string: str) -> None:
    from azure.monitor.opentelemetry import configure_azure_monitor  # lazy: heavy import

    configure_azure_monitor(connection_string=connection_string)


def log_event(logger: logging.Logger, message: str, **fields: Any) -> None:
    logger.info(message, extra={"extra_fields": fields})
