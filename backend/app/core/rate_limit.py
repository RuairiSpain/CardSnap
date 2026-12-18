"""In-process token-bucket rate limiting (API.md §0.6). Stdlib only.

Buckets live in the memory of one worker process, so limits are enforced **per instance**: with N Flex Consumption
instances a client can get up to N x the configured rate. That is enough to stop runaway clients, retry loops and
token guessing; a shared limit would need Redis or Azure Front Door/APIM rate-limit rules. Azure Front Door Premium
with WAF (managed OWASP rules + rate-limit rules per IP) is the documented optional upgrade (docs/SECURITY.md,
ADR-0024/0025).

Keys combine the subject kinds so no single dimension can be used to escape a limit: per user, per club and per
client IP (the right-most X-Forwarded-For entry, which the Azure front end appends).
"""

from __future__ import annotations

import math
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class Policy:
    """`capacity` requests in a burst, refilled at `refill_per_second`."""

    capacity: float
    refill_per_second: float


# Keys are "<policy>:<subject>" where the subject is a user, a club or a client IP.
DEFAULT_POLICIES: dict[str, Policy] = {
    # POST /uploads and POST /scans: a whole competition flushed from the offline queue must pass.
    "capture_user": Policy(capacity=120, refill_per_second=2.0),
    "capture_club": Policy(capacity=400, refill_per_second=6.0),
    # Expensive staff actions (reprocess, auto-layout, imports) per user.
    "heavy_user": Policy(capacity=20, refill_per_second=0.2),
    # Invite e-mails per club.
    "invite_club": Policy(capacity=20, refill_per_second=20 / 3600),
    # Endpoints without authentication, per client IP.
    "public_ip": Policy(capacity=60, refill_per_second=1.0),
    # Token lookups/accepts (guessing protection), per client IP.
    "token_ip": Policy(capacity=10, refill_per_second=10 / 60),
    # Stripe webhooks (Stripe retries on 429), per client IP.
    "webhook_ip": Policy(capacity=200, refill_per_second=20.0),
    # Every authenticated request per client IP: generous (a club's staff share one NAT address), stops floods.
    "api_ip": Policy(capacity=600, refill_per_second=10.0),
    # Failed authentications per client IP (token stuffing / forged-token probing).
    "auth_fail_ip": Policy(capacity=20, refill_per_second=20 / 300),
    # Capture per client IP, on top of the per-user and per-club buckets.
    "capture_ip": Policy(capacity=600, refill_per_second=10.0),
    # Invite e-mails per inviting admin (in addition to per club).
    "invite_user": Policy(capacity=10, refill_per_second=10 / 3600),
    # Feedback / satisfaction ratings.
    "feedback_user": Policy(capacity=5, refill_per_second=5 / 3600),
    "feedback_club": Policy(capacity=30, refill_per_second=30 / 86400),
    # Bulk exports (CSV/JSON) per user.
    "export_user": Policy(capacity=10, refill_per_second=10 / 600),
    # Club creation (each club starts a free trial) per user.
    "club_create_user": Policy(capacity=5, refill_per_second=5 / 86400),
    # Platform-admin API per admin.
    "admin_user": Policy(capacity=120, refill_per_second=2.0),
    # Audit entries for authorisation failures per user (the request is still refused, only the entry is skipped).
    "audit_denied_user": Policy(capacity=20, refill_per_second=20 / 3600),
}


class RateLimitExceededError(Exception):
    def __init__(self, policy: str, retry_after: int) -> None:
        super().__init__(f"rate limit {policy} exceeded")
        self.policy = policy
        self.retry_after = retry_after


class RateLimiter:
    """Thread-safe token buckets with LRU eviction (bounded memory)."""

    def __init__(
        self,
        policies: dict[str, Policy] | None = None,
        *,
        enabled: bool = True,
        max_keys: int = 50_000,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.policies = dict(DEFAULT_POLICIES if policies is None else policies)
        self.enabled = enabled
        self.max_keys = max_keys
        self._clock = clock
        self._lock = threading.Lock()
        self._buckets: OrderedDict[str, tuple[float, float]] = OrderedDict()

    def _take(self, key: str, policy: Policy, now: float) -> float:
        """Consume one token; return 0 when allowed, else the seconds until a token is available."""
        tokens, updated = self._buckets.get(key, (policy.capacity, now))
        tokens = min(policy.capacity, tokens + (now - updated) * policy.refill_per_second)
        if tokens >= 1:
            self._buckets[key] = (tokens - 1, now)
            self._buckets.move_to_end(key)
            return 0.0
        self._buckets[key] = (tokens, now)
        self._buckets.move_to_end(key)
        return (1 - tokens) / policy.refill_per_second if policy.refill_per_second > 0 else math.inf

    def hit(self, *checks: tuple[str, str]) -> None:
        """Consume one token from every (policy, subject) bucket; raise when any of them is empty.

        Buckets are checked in order and nothing is consumed from later buckets once one refuses.
        """
        if not self.enabled:
            return
        with self._lock:
            now = self._clock()
            for policy_name, subject in checks:
                policy = self.policies[policy_name]
                wait = self._take(f"{policy_name}:{subject}", policy, now)
                if wait > 0:
                    raise RateLimitExceededError(policy_name, max(1, math.ceil(min(3600.0, wait))))
            while len(self._buckets) > self.max_keys:
                self._buckets.popitem(last=False)

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()
