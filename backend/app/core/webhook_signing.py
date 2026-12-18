"""Outbound webhook secrets and signatures (ADR-0019, ADR-0025). Stdlib only.

`X-CardSnap-Signature: t=<unix seconds>,v1=<hex HMAC-SHA256(secret, "<t>." + body)>`. Receivers must recompute the
HMAC over the raw body, compare in constant time, reject timestamps more than 5 minutes away from their clock and
remember processed `X-CardSnap-Delivery` ids (replay protection); `verify_signature` is the reference implementation.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import uuid

SECRET_BYTES = 24  # 192-bit HMAC key; sealed it fits the 80-character column (app.core.secret_box)
SIGNATURE_TOLERANCE_SECONDS = 300
SECRET_PREFIX = "whsec_"


def render_secret(raw: bytes) -> str:
    return SECRET_PREFIX + base64.urlsafe_b64encode(raw).decode().rstrip("=")


def new_secret() -> str:
    return render_secret(secrets.token_bytes(SECRET_BYTES))


def secret_bytes(secret: str) -> bytes:
    body = secret.removeprefix(SECRET_PREFIX)
    return base64.urlsafe_b64decode(body + "=" * (-len(body) % 4))


def secret_aad(club_id: uuid.UUID, endpoint_id: uuid.UUID) -> bytes:
    return f"webhook:{club_id}:{endpoint_id}".encode()


def signature_header(secret: str, timestamp: int, body: bytes) -> str:
    digest = hmac.new(secret.encode(), f"{timestamp}.".encode() + body, hashlib.sha256).hexdigest()
    return f"t={timestamp},v1={digest}"


def verify_signature(secret: str, header: str, body: bytes, now: int, tolerance: int = SIGNATURE_TOLERANCE_SECONDS) -> bool:
    """Receiver-side check (documented for integrators, used in tests): constant-time compare + replay window."""
    fields: dict[str, list[str]] = {}
    for part in header.split(","):
        key, _, value = part.strip().partition("=")
        fields.setdefault(key, []).append(value)
    try:
        timestamp = int(fields.get("t", [""])[0])
    except ValueError:
        return False
    if abs(now - timestamp) > tolerance:
        return False
    expected = signature_header(secret, timestamp, body).split("v1=", 1)[1]
    return any(hmac.compare_digest(expected, candidate) for candidate in fields.get("v1", []))
