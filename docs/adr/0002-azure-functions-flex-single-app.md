# ADR-0002: One Function App (Flex Consumption) hosting the FastAPI ASGI app, queue triggers and timers

- Status: Accepted
- Date: 2026-12-18

## Context

We need an HTTP API, an asynchronous scan worker, a webhook sender and two scheduled jobs. Load is bursty: after a competition, around 40 cards arrive within minutes, and there is little traffic at night. The team is small.

## Decision

We deploy one Python 3.12 Function App on **Flex Consumption**. `function_app.py` creates `func.AsgiFunctionApp(app=create_app())` and registers `process_scan` and `deliver_webhook` (queue triggers on `scan-jobs` and `webhook-jobs`, `connection="AzureWebJobsStorage"`), plus the timers `monthly_overage` and `retention_sweep`. `host.json` sets `routePrefix` to `""`, so FastAPI owns `/api/v1`. HTTP and worker functions scale independently by per-function scaling groups in Flex.

## Consequences

There is one build artifact and one identity, and the shared code is simple. Heavy imports (OpenCV, OpenAI) must be lazy so API cold starts stay fast. If the worker later needs more memory or GPU, `process_scan` can be split into a second app without code changes, because it is behind the `JobQueue` port.
