"""Explicit allow-list of routes that run WITHOUT an authentication dependency (API.md §14, ADR-0029).

Every other route must depend on `get_current_user` (directly or via StaffDep/AdminDep/OwnerDep/PlatformDep/
PlatformStaffDep). A route test compares the app's unauthenticated routes against this set, so adding a public route
is always a deliberate, reviewed change. Each entry says why it is safe without a user.
"""

from __future__ import annotations

API_PREFIX = "/api/v1"

PUBLIC_ROUTES: frozenset[tuple[str, str]] = frozenset(
    {
        # Liveness/readiness probes; no data.
        ("GET", f"{API_PREFIX}/health"),
        ("GET", f"{API_PREFIX}/health/ready"),
        # Public price list for the marketing site and sign-up.
        ("GET", f"{API_PREFIX}/meta/plans"),
        # Invite preview before sign-in; protected by the unguessable invite token and TokenLimit.
        ("GET", f"{API_PREFIX}/invites/lookup"),
        # Stripe -> us; authenticated by the Stripe-Signature HMAC, not by a user.
        ("POST", f"{API_PREFIX}/billing/webhook"),
        # Published leaderboard share links (ADR-0029): 256-bit revocable token, names and scores only, PublicLimit.
        ("GET", f"{API_PREFIX}/public/leaderboards/{{token}}"),
    }
)

# Only mounted with BLOB_BACKEND=local (development); authenticated by an HMAC signature in the query string.
LOCAL_BLOB_PUBLIC_ROUTES: frozenset[tuple[str, str]] = frozenset(
    {
        ("PUT", f"{API_PREFIX}/_local-blob/{{blob_path}}"),
        ("GET", f"{API_PREFIX}/_local-blob/{{blob_path}}"),
    }
)
