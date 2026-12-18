# ADR-0006: Microsoft Entra External ID for authentication, with a dev header mode

- Status: Accepted
- Date: 2026-12-18

## Context

We need customer identities (club staff) with email/password and social login, MFA optionally, and no password handling by us.

## Decision

Users authenticate in an Entra External ID (CIAM) tenant created manually (it isn't Bicep-managed). The SPA uses MSAL redirect flow with scope `access_as_user`, and the API validates JWTs against JWKS (`AUTH_ISSUER`, `AUTH_AUDIENCE`, `AUTH_JWKS_URL`, `AUTH_REQUIRED_SCOPE`). Users are provisioned just in time and keyed by the `oid` claim. For local development and CI, `AUTH_MODE=dev` accepts `X-Dev-User: <email>` (and `X-Dev-Platform-Admin: true`). The app **refuses to start** with `AUTH_MODE=dev` unless `APP_ENV` ∈ {local, ci}.

## Consequences

Roles live in our DB, not in token claims, so changing a role takes effect immediately. The CIAM tenant setup is a documented manual step.
