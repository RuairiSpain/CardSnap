# ADR-0019: Outbound webhooks signed with HMAC, delivered via a queue

- Status: Accepted
- Date: 2026-12-18

## Context

Clubs want results pushed to their own systems (websites, handicap secretaries' tools).

## Decision

Admins register HTTPS endpoints (Pro and Premier). Events are `scan.approved`, `scan.rejected`, `competition.published` and `ping`. Each delivery is stored in `webhook_deliveries` and processed by the `deliver_webhook` queue function. Requests carry `X-CardSnap-Signature: t=..,v1=hmac_sha256(secret, "t.body")` and use a 10 s timeout. Retries back off at 1m, 5m, 30m, 2h and 12h, and an endpoint is auto-disabled after 20 consecutive failures. An SSRF guard blocks private, loopback and link-local destinations.

## Consequences

Delivery is at-least-once, so receivers dedupe on `X-CardSnap-Delivery`. The secret is stored as-is (it is needed for signing) in a TDE-encrypted DB.
