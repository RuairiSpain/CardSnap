# ADR-0013: Call the Function App directly with CORS instead of a SWA linked backend

- Status: Accepted
- Date: 2026-12-18

## Context

SWA linked backends require the Standard tier and are limited for Flex Consumption apps. We also want the same topology locally (Vite on :5173, API on :8000).

## Decision

The SPA calls `apiBaseUrl` (the Function App hostname or a custom domain) directly. CORS is handled **only** by FastAPI `CORSMiddleware` (`CORS_ALLOWED_ORIGINS`), and the Function App platform CORS list stays empty so it doesn't intercept. Blob service CORS allows PUT and GET from the SWA origin.

## Consequences

There's one extra preflight per new request type (cached via `max_age=600`). Dev and test can use SWA Free, and prod uses SWA Standard for the custom domain and SLA.

Update (review, 2026-12-18): the decision stands for all environments (no linked backend, also not in prod). Because
the API host is only known at deploy time (Flex default hostnames look like `<name>-<hash>.<region>-01.azurewebsites.net`,
and prod may use a custom domain), the SPA's CSP is generated at deploy time with exact origins (API, Blob endpoint,
Entra External ID host, App Insights ingestion) by `infra/scripts/generate-swa-config.sh` instead of wildcards.
