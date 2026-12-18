# ADR-0024: In-process rate limiting and body limits in the API

- Status: Accepted
- Date: 2026-12-18

## Context

The API had no rate limiting although `429 rate_limited` was in the error catalogue, and the 10 MB body limit only
looked at `Content-Length` and answered `400`. Public endpoints (invite token lookup, Stripe webhook, readiness probe)
and the capture endpoints (`POST /uploads`, `POST /scans`) need protection against retry loops, token guessing and
abuse. Azure Front Door/APIM would add cost and another hop to a scale-to-zero product.

## Decision

- Token buckets in the API process (`app/core/rate_limit.py`, stdlib only), keyed per user, per club or per client IP
  (right-most `X-Forwarded-For` entry), applied as FastAPI dependencies. Policies and limits are listed in API.md §0.6.
  Exceeding a bucket returns `429 rate_limited` with `Retry-After` and `details.retry_after`/`details.policy`.
- Memory is bounded (LRU, 50k keys). `RATE_LIMIT_ENABLED=false` disables limiting for load tests.
- Bodies over 10 MB return `413 payload_too_large`, checked on `Content-Length` and while streaming.
- CORS wraps both, so the browser can read 413/429 responses; `Retry-After` is an exposed header.
- The PWA treats 429 and 5xx like network loss: captures stay queued and are retried on the next flush.

## Consequences

Limits are **per instance**: with N Flex instances a client can reach N times the rate, and buckets reset on scale-in.
That is acceptable for abuse and bug protection. If a hard global quota is ever needed (for example per tenant across
instances), move the limits to Azure Front Door/APIM or a shared store (Redis) behind the same dependency interface.
