"""Outbound webhook HTTP POST via httpx: no redirects, pinned to the vetted IP, bounded response (ADR-0019)."""

from __future__ import annotations

from time import monotonic
from urllib.parse import urlsplit, urlunsplit

import httpx

from app.core.ssrf import Resolver, resolve_public_target

MAX_RESPONSE_BYTES = 64 * 1024


class UnsafeDestinationError(Exception):
    """The URL does not resolve exclusively to public addresses (SSRF guard)."""


class HttpWebhookSender:
    def __init__(self, client: httpx.Client | None = None, resolver: Resolver | None = None) -> None:
        self.client = client or httpx.Client(follow_redirects=False, trust_env=False)
        self.resolver = resolver

    def _target(self, url: str) -> tuple[str, str, str]:
        """Return (pinned URL, Host header, SNI hostname); DNS is resolved exactly once, here."""
        target = resolve_public_target(url, self.resolver) if self.resolver else resolve_public_target(url)
        if target is None:
            raise UnsafeDestinationError("destination not allowed")
        parts = urlsplit(url)
        address = f"[{target.address}]" if ":" in target.address else target.address
        pinned = urlunsplit(("https", f"{address}:{target.port}", parts.path or "/", parts.query, ""))
        host = target.hostname if target.port == 443 else f"{target.hostname}:{target.port}"
        return pinned, host, target.hostname

    def post(self, url: str, body: bytes, headers: dict[str, str], timeout_s: float) -> int:
        pinned, host, sni = self._target(url)
        deadline = monotonic() + timeout_s
        with self.client.stream(
            "POST",
            pinned,
            content=body,
            headers={**headers, "Host": host},
            timeout=timeout_s,
            # TLS certificate validation uses the original hostname, not the IP we connect to.
            extensions={"sni_hostname": sni},
        ) as response:
            received = 0
            for chunk in response.iter_raw():
                received += len(chunk)
                if received >= MAX_RESPONSE_BYTES or monotonic() > deadline:
                    break
            return response.status_code
