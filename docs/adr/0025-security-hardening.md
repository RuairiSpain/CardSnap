# ADR-0025: Security hardening (STRIDE pass)

- Status: Accepted
- Date: 2026-12-18

## Context

The first review (REVIEW.md) left known risks: webhook secrets in plain text, public service endpoints, a usage-cap
race, unpinned CI actions, no server-side checks of uploaded images. A STRIDE threat model ([SECURITY.md](../SECURITY.md))
showed further gaps: the JWT validator accepted tokens without `iat`/`nbf`, used PyJWT's JWKS client (refetch on every
unknown `kid`), authorisation failures were not audited, routes were protected by convention only, tokens lived in
`localStorage`, and redirect paths were only checked for a leading `/`.

## Decision

1. **AuthN/Z.** Strict RS256-only JWT validation with required `exp/nbf/iat/sub/iss/aud`, 30 s leeway, max 24 h
   lifetime, no key-carrying headers; an own JWKS cache with throttled refetch and fetch timeout. Deny by default:
   `assert_routes_protected` refuses to start the app if a route has no auth dependency outside the public allow-list.
   Platform admins only from server-side sources (DB flag, `PLATFORM_ADMIN_SUBJECTS`, Entra app role).
   Authorisation failures are audited (`security.access_denied`) after the request rolled back.
2. **Secrets at rest.** Webhook signing secrets are sealed with AES-256-GCM (`cryptography`), associated data binds
   them to club + endpoint; keys come from Key Vault (`WEBHOOK-SECRET-KEYS`, `kid:base64key` list for rotation). The
   192-bit secret keeps the sealed value within the existing 80-character column, so **no schema change** is needed;
   older plaintext rows keep working until rotated.
3. **Uploads.** Create-only/read-only user-delegation SAS (≤ 10 min). Before any processing the API/worker validates
   magic bytes, structure (polyglots, trailing data), pixel budget, then re-encodes from pixels, dropping EXIF/GPS and
   all metadata, and overwrites the blob. Storage versions expire after one day.
4. **Usage cap race.** The registration takes a row lock on `usage_months` with a relative `UPDATE` and re-evaluates
   the plan decision under the lock.
5. **Rate limits.** Added per-IP (`api_ip`, `auth_fail_ip`, `capture_ip`), invite per user, feedback, export, club
   creation and platform-admin buckets (ADR-0024 mechanism unchanged; Front Door WAF documented as the upgrade).
6. **Headers, CORS, logs.** Security-headers middleware (HSTS, nosniff, DENY framing, CSP, no-store), CORS without
   credentials and never `*`, dev headers only in dev mode; log redaction of tokens, SAS signatures, secrets, e-mails.
7. **Invites.** Bound to the invited e-mail; single-use through a conditional UPDATE.
8. **LLM.** Output is data: cleaned, clipped and range-checked; the prompt declares card text as data.
9. **Startup guard.** Refuses AI keys/storage connection strings, missing webhook keys, disabled rate limiting or image
   validation, SQL echo, long SAS TTLs and DEBUG logging in Azure.
10. **Frontend.** MSAL cache in `sessionStorage`, sanitised redirects, Stripe-only external navigation, stricter SWA
    headers, Trusted Types report-only.
11. **Infra/CI.** Least-privilege storage roles (Contributor + Delegator), Defender options, SQL auditing everywhere,
    diagnostics and security alerts, prod resource locks; CI with `permissions: {}`, SHA-pinned actions, gitleaks,
    pip-audit, npm audit, Checkov, SBOM.

## Consequences

- New dependencies: `pillow` (runtime, declared), `cryptography` made explicit. New settings: `WEBHOOK_SECRET_KEYS`,
  `UPLOAD_IMAGE_VALIDATION`, `MAX_IMAGE_PIXELS`, `PLATFORM_ADMIN_SUBJECTS`, `AUTH_PLATFORM_ADMIN_ROLE`,
  `AUTH_LEEWAY_SECONDS`, `AUTH_JWKS_TIMEOUT_SECONDS`.
- New routers must use the auth dependencies or be added to the public allow-list on purpose.
- Image re-encoding costs ~100–300 ms per scan in the worker; images in storage no longer carry camera metadata.
- After the first deployment, remove the old `Storage Blob Data Owner` assignment of the Function identity
  (infra/README.md §2.6); Bicep does not delete role assignments.
- Residual risks are tracked in SECURITY.md §5 and REVIEW.md.
