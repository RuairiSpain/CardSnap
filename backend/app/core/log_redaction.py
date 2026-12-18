"""Redaction of credentials and personal data in log output (docs/SECURITY.md "Information disclosure"). Stdlib only.

Applied by `JsonFormatter` and, through `RedactingFilter`, to every root handler (including the Azure Monitor
exporter), so a token, SAS signature, webhook secret or e-mail address that ends up in a message or exception text
never reaches stdout or Application Insights in clear text.
"""

from __future__ import annotations

import logging
import re
from typing import Any

REDACTED = "[REDACTED]"
_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    # Authorization: Bearer <token> (any token, JWT or opaque).
    (re.compile(r"(?i)\b(bearer)\s+[A-Za-z0-9._~+/=-]{8,}"), r"\1 " + REDACTED),
    # Bare JWS/JWT (header.payload.signature, base64url "eyJ" prefix).
    (re.compile(r"\beyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]*"), "[JWT]"),
    # SAS signatures and other signed query parameters.
    (re.compile(r"(?i)\b(sig|signature|skoid|sktid|token|key)=([^&\s\"'<>]+)"), r"\1=" + REDACTED),
    # Storage / service connection-string secrets.
    (re.compile(r"(?i)\b(AccountKey|SharedAccessKey|SharedAccessSignature|Password|Pwd)=([^;\s\"']+)"), r"\1=" + REDACTED),
    # Webhook secrets, Stripe keys and signing secrets.
    (re.compile(r"\bwhsec_[A-Za-z0-9_-]+"), "whsec_" + REDACTED),
    (re.compile(r"\b(sk|rk|pk)_(live|test)_[A-Za-z0-9]+"), r"\1_\2_" + REDACTED),
    # Our envelope-encrypted secrets (app.core.secret_box) are not secret, but they are noise.
    (re.compile(r"\be1\.[a-z0-9]{1,6}\.[A-Za-z0-9_-]{20,}"), "[SEALED]"),
)
_EMAIL = re.compile(r"\b([A-Za-z0-9._%+-])[A-Za-z0-9._%+-]*@([A-Za-z0-9.-]+\.[A-Za-z]{2,})\b")


def redact(text: str) -> str:
    """Mask secrets completely and e-mail local parts partially (j***@example.com keeps logs useful for support)."""
    for pattern, replacement in _PATTERNS:
        text = pattern.sub(replacement, text)
    return _EMAIL.sub(r"\1***@\2", text)


def redact_value(value: Any) -> Any:
    """Recursively redact strings inside dicts/lists/tuples (structured log fields)."""
    if isinstance(value, str):
        return redact(value)
    if isinstance(value, dict):
        return {key: redact_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [redact_value(item) for item in value]
    return value


class RedactingFilter(logging.Filter):
    """Rewrites the record in place: the formatted message is redacted and the args are dropped."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except (TypeError, ValueError):
            message = str(record.msg)
        record.msg = redact(message)
        record.args = None
        extra = getattr(record, "extra_fields", None)
        if isinstance(extra, dict):
            record.extra_fields = redact_value(extra)
        return True
