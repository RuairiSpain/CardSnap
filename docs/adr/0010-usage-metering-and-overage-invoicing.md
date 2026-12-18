# ADR-0010: Usage metered per calendar month at registration; overage invoiced by our timer

- Status: Accepted
- Date: 2026-12-18

## Context

Plans include N cards per month. Stripe subscription periods are anchored to the signup date, while clubs think in calendar months. Annual plans would otherwise only invoice usage once a year.

## Decision

Usage is counted in `usage_events` (+1 at `POST /scans`, −1 credit for pipeline quality rejections, `grant` from operators) and aggregated in `usage_months`, keyed by **UTC calendar month**. The trial is counted lifetime (period `trial`). Overage is computed by us, and on the 1st of each month the `monthly_overage` timer creates a Stripe invoice item for the previous month plus an immediately finalised invoice (idempotency key `overage-{club}-{period}`). We don't use Stripe metered prices.

## Consequences

There is no proration complexity and invoices are predictable. Our DB is the source of truth for usage. An operator can re-run the timer safely.
