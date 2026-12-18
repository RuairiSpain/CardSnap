# ADR-0027: Platform owner dashboard with daily rollups and a read-only support role

- Status: Accepted
- Date: 2026-12-18

## Context

The SaaS owner and his staff need cross-tenant KPIs (clubs by lifecycle, cards scanned over several windows, quality,
MRR/ARR, trial conversion, AI cost vs revenue, satisfaction) and a drill-down Global → Region → Country → Club. The
existing `/admin` routes are per club and write-capable. Aggregating `scans` and `scan_cells` for every request does
not scale on a serverless Azure SQL that should stay cheap, and support staff should be able to look without being
able to change subscriptions or grant cards.

## Decision

- **Role**: a new server-side flag `users.is_platform_support` (migration 0002, set only with
  `scripts/make_admin.py --support`). `require_platform_staff` (`app/api/platform_deps.py`) admits platform admins and
  support staff and is used only on GET routes; every write keeps `require_platform`. `route_security.py` enforces
  that split at startup. `/me` returns `platform_role` so the UI can show the right navigation; the server re-checks
  every call.
- **Regions**: a stdlib mapping of every ISO 3166-1 alpha-2 code to UK & Ireland, Europe, North America, Latin
  America, Asia-Pacific, Middle East & Africa, plus `other` for unmapped codes (`app/domain/regions.py`). Scopes are
  expressed as SQL on `clubs.country` (new index `ix_clubs_country`), never as long `IN (club ids)` lists, which keeps
  SQL Server well below its 2,100-parameter limit.
- **Rollup with live fallback**: `platform_daily_stats` stores one row per (UTC day, club) with scans created,
  approvals/auto-approvals and cell statistics (by approval day) and feedback counts. A nightly timer (01:15 UTC)
  rewrites the last 3 completed days idempotently, so late approvals and feedback are picked up. A row with
  `club_id = NULL` marks a day as complete and holds the totals. Queries read stored rows for marked days and compute
  every other day (always today, or any day the timer missed) live with grouped SQL (`ix_scans_created_at`,
  `ix_scans_approved_at`). The rollup is a pure speed-up: results are identical with or without it (tested).
- **Money and cost**: MRR from current paid subscriptions (annual / 12), per currency; an indicative EUR total uses
  fixed FX constants; AI cost is the PRICING.md planning figure €0.006/card. Gross margin = (MRR − AI cost of the last
  30 days) / MRR. These are trend indicators, not accounting.
- **Pure logic** (lifecycle, NPS, windows, buckets, money) lives in `app/domain/platform_metrics.py` with 100 % line
  coverage; the frontend keeps chart geometry, ranges, breadcrumbs and CSV in `src/lib` (node-tested). Charts are
  hand-written SVG; no chart library.
- **Audit**: club-level reads by platform staff (club dashboard, competition drill-down) write
  `platform_admin_access` with the path and the staff role, once per path, club and hour.

## Consequences

- Dashboard requests are a handful of grouped queries regardless of history length; the rollup table grows by about
  (active clubs + 1) rows per day.
- UTC days can differ from a club's local day near midnight; acceptable for platform trends (club screens keep local
  time).
- Revenue excludes overage invoices and Stripe fees; if exact revenue is needed, read Stripe balance transactions.
- If Entra app roles are introduced later, `platform_role` can be derived from the token as well, behind the same
  dependency.
