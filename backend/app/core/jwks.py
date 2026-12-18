"""JWKS cache with key-rotation support, bounded refetches and fetch timeouts (ADR-0025).

- Keys are cached for `ttl` seconds (default 6 h); an unknown `kid` triggers one refetch (Entra rotates signing keys
  and publishes the new key before using it), but refetches are rate limited to one per `min_refresh_interval`, so
  tokens with random `kid` values cannot turn the API into a JWKS-fetch amplifier.
- If a refresh fails, the previously cached keys stay usable until `ttl + stale_grace` (identity-provider outage
  tolerance) but unknown keys are refused.
- Fetches are https-only, time out after `timeout` seconds and refuse documents over 256 KB.
- Only RSA signing keys (`use` absent or `sig`) are kept.
"""

from __future__ import annotations

import json
import threading
import time
import urllib.request
from collections.abc import Callable
from typing import Any
from urllib.parse import urlsplit

import jwt

MAX_JWKS_BYTES = 256 * 1024
Fetcher = Callable[[str, float], dict[str, Any]]


class JwksError(Exception):
    """The key set cannot be fetched/parsed, or it does not contain the requested key id."""


def fetch_jwks(url: str, timeout: float) -> dict[str, Any]:
    if urlsplit(url).scheme != "https":
        raise JwksError("JWKS URL must be https")
    request = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "cardsnap-api"})  # noqa: S310 - https enforced above
    with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
        body = response.read(MAX_JWKS_BYTES + 1)
    if len(body) > MAX_JWKS_BYTES:
        raise JwksError("JWKS document too large")
    data = json.loads(body)
    if not isinstance(data, dict):
        raise JwksError("JWKS document must be a JSON object")
    return data


class JwksCache:
    def __init__(
        self,
        url: str,
        *,
        fetcher: Fetcher = fetch_jwks,
        timeout: float = 5.0,
        ttl: float = 6 * 3600,
        min_refresh_interval: float = 60.0,
        stale_grace: float = 24 * 3600,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.url = url
        self._fetcher = fetcher
        self._timeout = timeout
        self._ttl = ttl
        self._min_refresh = min_refresh_interval
        self._stale_grace = stale_grace
        self._clock = clock
        self._lock = threading.Lock()
        self._keys: dict[str, jwt.PyJWK] = {}
        self._fetched_at: float | None = None
        self._attempted_at: float | None = None

    @staticmethod
    def _parse(data: dict[str, Any]) -> dict[str, jwt.PyJWK]:
        keys: dict[str, jwt.PyJWK] = {}
        for raw in data.get("keys", []) if isinstance(data.get("keys"), list) else []:
            if not isinstance(raw, dict) or raw.get("kty") != "RSA" or raw.get("use", "sig") != "sig":
                continue
            kid = raw.get("kid")
            if not isinstance(kid, str) or not kid:
                continue
            try:
                keys[kid] = jwt.PyJWK(raw, algorithm="RS256")
            except (jwt.PyJWKError, jwt.InvalidKeyError, ValueError, TypeError):
                continue
        return keys

    def _refresh(self, now: float) -> None:
        self._attempted_at = now
        try:
            keys = self._parse(self._fetcher(self.url, self._timeout))
        except Exception as exc:  # noqa: BLE001 - network, TLS, JSON: all mean "no fresh keys"
            raise JwksError(f"JWKS fetch failed: {type(exc).__name__}") from exc
        if not keys:
            raise JwksError("JWKS has no usable RSA signing keys")
        self._keys = keys
        self._fetched_at = now

    def get(self, kid: str) -> jwt.PyJWK:
        with self._lock:
            now = self._clock()
            expired = self._fetched_at is None or now - self._fetched_at >= self._ttl
            unknown = kid not in self._keys
            may_refresh = self._attempted_at is None or now - self._attempted_at >= self._min_refresh
            if (expired or unknown) and may_refresh:
                try:
                    self._refresh(now)
                except JwksError:
                    usable = self._fetched_at is not None and now - self._fetched_at < self._ttl + self._stale_grace
                    if not usable or kid not in self._keys:
                        raise
            elif expired and self._fetched_at is not None and now - self._fetched_at >= self._ttl + self._stale_grace:
                raise JwksError("JWKS cache expired and refresh is throttled")
            key = self._keys.get(kid)
            if key is None:
                raise JwksError("unknown signing key id")
            return key
