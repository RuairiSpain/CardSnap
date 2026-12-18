# ADR-0012: The frontend is built once and configured at runtime with `/config.json`

- Status: Accepted
- Date: 2026-12-18

## Context

CD must build once and promote the same artifact to dev, test and prod, but Vite `VITE_*` variables are baked in at build time.

## Decision

The SPA fetches `/config.json` before mounting (`apiBaseUrl`, `authMode`, `entraClientId`, `entraAuthority`, `entraKnownAuthority`, `entraApiScope`, `appInsightsConnectionString`, `environment`). CD writes the file per environment from GitHub Environment vars before uploading to SWA. `public/config.json` in the repo holds local defaults. The service worker treats it as network-first.

## Consequences

There is one artifact for all environments, and config changes need no rebuild. The extra request at startup costs about 5 ms on SWA's CDN.
