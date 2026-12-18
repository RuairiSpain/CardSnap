# ADR-0005: Shared-schema multi-tenancy with `club_id` and the `X-Club-Id` header

- Status: Accepted
- Date: 2026-12-18

## Context

Clubs are small tenants (KB–MB of rows each), and users (for example, a pro working at two clubs) may belong to several clubs.

## Decision

There is one database and one schema. Every tenant row has `club_id`. The tenant comes from the `X-Club-Id` request header and is validated against `memberships` for the authenticated user, giving `AuthContext.role`. Repositories (`TenantRepository`) always filter on `club_id`. Cross-tenant access returns **404**, never 403. Blob paths are prefixed `{club_id}/`. Platform admins can access any club with effective role owner, which is audited.

## Consequences

Tenancy is cheap and simple, and per-tenant DB isolation isn't possible later without a migration. Tests must prove isolation for every endpoint (the `two_clubs` fixture).
