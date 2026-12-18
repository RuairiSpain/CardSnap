# ADR-0003: Hexagonal architecture with a stdlib-only domain package

- Status: Accepted
- Date: 2026-12-18

## Context

The golf rules (WHS, Stableford, count-back), the confidence logic and the pricing must be correct and 100% tested. Cloud services must be swappable with fakes for local development and tests.

## Decision

The layering is `app/domain` (pure, **stdlib only**, enforced by an AST test), then `app/services` (use cases and `ports.py` Protocols), then `app/adapters` (Azure, Stripe, OpenCV, fakes), then `app/api` (FastAPI). Wiring happens in `app/core/container.py`, selected by `*_BACKEND` env vars. Fakes: `blob_local`/`blob_memory`, `queue_inline`, `ocr_fake`, `vision_fake` (with `.truth.json` sidecars), `billing_fake`, `email_console` and `auth_dev`.

## Consequences

Domain tests are fast and exhaustive. Domain code can't use numpy, so homographies are computed with plain lists and 3×3 maths, while image work stays in the OpenCV adapter. There is some duplication of small data classes between the domain and ports.
