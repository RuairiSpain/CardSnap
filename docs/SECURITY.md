# CardSnap Golf: security model and threat model

Status: 2026-12-18, security hardening pass ([ADR-0025](adr/0025-security-hardening.md), [ADR-0026](adr/0026-private-networking-option.md)).
How to report a vulnerability: see [`/SECURITY.md`](../SECURITY.md).

This document lists what we protect, where the trust boundaries are, the threats per boundary (STRIDE), the
mitigation for each threat with the file that implements it, and the risks that remain.

## 1. Assets

| Asset | Why it matters | Where it lives |
|---|---|---|
| Golfers' personal data (names, membership numbers, handicaps, score history) | GDPR; club reputation | Azure SQL (`golfers`, `rounds`, `scan_players`, `audit_log`) |
| Scorecard images (handwriting, names, sometimes phone EXIF/GPS) | Personal data; GPS reveals location | Blob `scans/`, `templates/` |
| Tenant isolation (club A must never see or change club B) | Core promise of a multi-tenant SaaS | Every club-scoped table (`club_id`) |
| Identities and roles (owner/admin/staff, platform admin) | Privilege boundary | Entra External ID, `memberships`, `users.is_platform_admin`, app role claim |
| Billing state and usage counters | Revenue; trial abuse | `subscriptions`, `usage_events`, `usage_months`, Stripe |
| Secrets: Stripe keys, Stripe webhook secret, webhook signing secrets, webhook encryption keys | Impersonation, fraud | Key Vault (references), `webhook_endpoints.secret` (sealed) |
| Audit trail | Accountability, incident response | `audit_log` (append-only), Log Analytics |
| Availability and cost (OpenAI/Document Intelligence spend) | Denial of wallet | Function App, AI accounts, budgets |

## 2. Trust boundaries and data flows

```
 Browser (PWA, untrusted)                                         Stripe (trusted via signature)
   │  ① HTTPS + Entra access token (Bearer)  ② SAS PUT/GET            │ ⑤ signed webhook
   ▼                                          ▼                         ▼
 Function App API (FastAPI) ───────────── Blob Storage ◄──── Function App (worker / queue triggers)
   │ ③ MI token          │ ③ MI token                                │ ④ MI token        │ ⑥ HTTPS POST (signed)
   ▼                     ▼                                           ▼                   ▼
 Azure SQL (Entra-only)  Key Vault (RBAC)            Azure OpenAI / Document Intelligence   Customer webhook URL
                                                     (image + layout summary, untrusted output)   (untrusted network)
 Entra External ID (JWKS) — token issuer, trusted; fetched over HTTPS with timeout and cache
```

| # | Boundary | Crossing data | Authentication |
|---|---|---|---|
| ① | Internet → API | JSON requests, `X-Club-Id` | Entra JWT (RS256), membership re-read per request |
| ② | Internet → Blob | image bytes | user-delegation SAS: one blob, create-only / read-only, https, ≤ 10 min |
| ③ | API → SQL / Storage / Key Vault | queries, blobs, secrets | managed identity; no keys or connection strings |
| ④ | Worker → AI services | card image, template summary | managed identity (`disableLocalAuth`) |
| ⑤ | Stripe → API | billing events | `Stripe-Signature` HMAC, 300 s tolerance, idempotent event id |
| ⑥ | Worker → customer URL | signed event JSON | HMAC-SHA256 with timestamp; SSRF guard |

## 3. STRIDE threat table

| ID | STRIDE | Threat | Mitigation | Implemented in |
|---|---|---|---|---|
| S1 | Spoofing | Forged/altered JWT (`alg=none`, HS256 with the public key, attacker `jku`/`jwk`/`x5u`) | RS256 allow-list checked before any key lookup; key-carrying headers refused; `kid` required; signature with the cached JWKS key | `backend/app/adapters/auth_entra.py` |
| S2 | Spoofing | Token for another API / tenant, replayed old token, clock tricks | exact `iss`; `aud` in an explicit list; `exp`/`nbf`/`iat`/`sub` required; 30 s leeway; `iat` not in the future; lifetime ≤ 24 h; required scope; `oid` required | `auth_entra.py`, `core/config.py` |
| S3 | Spoofing | JWKS endpoint slow/down, or `kid` spraying to force refetches | JWKS cache (6 h TTL, 24 h stale grace), refetch on unknown `kid` at most once per 60 s, 5 s timeout, 256 KB cap, https only | `backend/app/core/jwks.py` |
| S4 | Spoofing | Dev header auth (`X-Dev-User`) reachable in Azure | `AUTH_MODE=dev` refused outside local/ci (`Settings`), runtime guard, dev headers not offered by CORS outside dev | `core/config.py`, `core/runtime_guard.py`, `main.py` |
| S5 | Spoofing | Platform-admin self-elevation via a header | platform admin only from `users.is_platform_admin`, `PLATFORM_ADMIN_SUBJECTS` (oids) or the Entra app role `CardSnap.PlatformAdmin` | `api/deps.py` (`is_platform_admin`), `auth_entra.py` |
| S6 | Spoofing | Forged Stripe webhook / replay | `construct_event(..., tolerance=300)`; payload ≤ 512 KB; insert-first idempotency on `stripe_events.id`; subscription state re-fetched from Stripe, not trusted from the payload | `adapters/billing_stripe.py`, `api/routers/billing.py`, `services/billing_service.py` |
| S7 | Spoofing | Leaked invite link redeemed by someone else | 256-bit token, SHA-256 at rest, 7-day expiry, bound to the invited e-mail (else `404 invite_invalid`), single-use via conditional `UPDATE … WHERE accepted_at IS NULL`, per-IP limit | `services/member_service.py`, `api/deps.py` |
| T1 | Tampering | Cross-tenant IDOR (another club's id in path/body) | every club-scoped read/write goes through `TenantRepository` (club filter); another club's id is `404`; `X-Club-Id` membership re-verified per request | `db/repositories/base.py`, `api/deps.py` (`require_role`) |
| T2 | Tampering | Route shipped without auth | deny-by-default: `assert_routes_protected` fails app start if any route lacks an auth dependency, outside an explicit public allow-list; `/admin`, `/platform` need `PlatformDep` (GET may use `PlatformStaffDep`) | `api/route_security.py`, `api/public_routes.py`, `tests/api/test_security_api.py` |
| T3 | Tampering | Malicious upload: wrong type, polyglot (JPEG+ZIP/HTML/PHP), decompression bomb, EXIF/GPS leak | magic-byte sniffing must match the declared type; structural checks (no bytes after EOI/IEND/RIFF, sane chunk chain, no markup in metadata); Pillow under a 40 MP budget with bomb warnings as errors; re-encode from pixels (EXIF/GPS/XMP/ICC/comments dropped, orientation applied); sanitised bytes overwrite the blob; previous blob versions expire after 1 day | `core/image_safety.py`, `services/upload_service.py`, `services/pipeline.py`, `services/template_service.py`, `infra/modules/storage.bicep` |
| T4 | Tampering | SAS misuse: overwrite, read others, long-lived URLs | user-delegation SAS (no account keys), one blob, upload SAS `create` only, read SAS `read` only, https, 10 min (max 60 enforced) | `adapters/blob_azure.py`, `core/config.py`, `core/runtime_guard.py` |
| T5 | Tampering | Concurrent scans overrun the trial/monthly cap | registration takes a row lock with `UPDATE usage_months SET used_cards = used_cards + 1` and re-evaluates the decision table under the lock; credits/grants are relative updates | `services/usage_service.py` |
| T6 | Tampering | CSV formula injection in exports | cells starting with `= + - @ \t \r` are prefixed with `'` (plain signed numbers kept); safe `Content-Disposition` | `services/csv_util.py`, `core/filenames.py` |
| T7 | Tampering | Mass assignment / oversized strings | all request models `extra="forbid"`, max lengths, enums, bounded ints | `api/schemas/*` |
| T8 | Tampering | Prompt injection via handwriting / template labels | fixed system prompt that declares all card text to be data; JSON-schema-constrained output (`strict`), temperature 0, no tools; output cleaned (control/bidi chars), clipped, positions 1..4, holes 1..18, duplicates refused; model output never becomes a URL, path, SQL or HTML | `adapters/vision_azure_openai.py`, `adapters/sidecars.py`, `core/llm_guard.py` |
| R1 | Repudiation | Admin actions without trace | audit log for role changes, invites, admin actions, webhooks, platform access and every authorisation failure (`security.access_denied`, written after rollback, ≤ 20/h/user) | `core/audit.py`, `api/deps.py` |
| R2 | Repudiation | Audit entries altered or deleted | ORM guard refuses updates/deletes of `AuditLog`; the runtime DB user is `DENY DELETE` on `audit_log`; only GDPR redaction updates `data` | `core/audit.py`, `infra/scripts/sql-grant-mi.sql` |
| I1 | Information disclosure | Stack traces / internals in errors | uniform error envelope; unhandled errors → `500 internal_error` without details; validation errors echo only `loc`/`type` | `api/errors.py` |
| I2 | Information disclosure | Tokens, SAS signatures, secrets, e-mails in logs | redaction filter on every root handler (Bearer/JWT, `sig=`/`skoid=`, `AccountKey=`, `whsec_…`, Stripe keys, sealed values; e-mails masked `a***@domain`); `DATABASE_ECHO` refused in Azure | `core/log_redaction.py`, `core/logging.py`, `core/runtime_guard.py` |
| I3 | Information disclosure | Webhook secrets readable from the database | AES-256-GCM envelope (`e1.<kid>.<…>`) with AAD = club + endpoint id; key ring from Key Vault (`WEBHOOK-SECRET-KEYS`); plaintext shown once on create/rotate | `core/secret_box.py`, `core/webhook_signing.py`, `services/webhook_service.py` |
| I4 | Information disclosure | Browser caches/leaks API responses; clickjacking; MIME sniffing | API: HSTS, `nosniff`, `X-Frame-Options: DENY`, CSP `default-src 'none'; frame-ancestors 'none'`, `Referrer-Policy: no-referrer`, `Permissions-Policy`, `Cache-Control: no-store`; SPA: strict CSP (no inline/eval scripts), Trusted Types (report-only), HSTS preload, `X-Frame-Options: DENY`, `camera=(self)` | `api/middleware.py`, `frontend/public/staticwebapp.config.json`, `infra/scripts/generate-swa-config.sh` |
| I5 | Information disclosure | Tokens stolen from `localStorage` by XSS | MSAL auth-code + PKCE, cache in `sessionStorage`; no `v-html` with user content (CI grep gate) | `frontend/src/auth/msal.ts`, `.github/workflows/ci.yml` |
| I6 | Information disclosure | Open redirect after sign-in / billing | redirect paths must be same-origin paths (no `//`, `\`, schemes, control chars); external navigation only to Stripe hosts or the own origin | `frontend/src/lib/safeRedirect.ts`, `frontend/src/lib/navigation.ts`, `frontend/src/auth/*`, `frontend/src/bootstrap.ts` |
| I7 | Information disclosure | SSRF through webhook URLs (IMDS 169.254.169.254, WireServer 168.63.129.16, private ranges, DNS rebinding) | https only, ports 443/8443, no credentials, ≤ 500 chars, internal hostnames refused, every resolved address globally routable (IPv4-mapped/NAT64/6to4/Teredo unwrapped) and outside platform endpoints, connect to the vetted IP (Host/SNI = name), re-vetted before each attempt, no redirects, 10 s timeout, ≤ 64 KB read | `core/ssrf.py`, `adapters/http_webhook_sender.py`, `services/webhook_service.py` |
| I8 | Information disclosure | Network exposure of data services | Entra-only SQL, `disableLocalAuth` on AI, RBAC Key Vault, no shared keys on Storage; optional private endpoints (ADR-0026) | `infra/modules/*.bicep` |
| D1 | Denial of service | Request floods, brute force | token buckets per user, per club and per IP: `api_ip`, `auth_fail_ip`, capture (user/club/IP), heavy, invite (user/club), feedback (user/club), export, club creation, platform admin, public/token/webhook IP | `core/rate_limit.py`, `api/deps.py` |
| D2 | Denial of service | Huge bodies / images | 10 MB body limit (streamed), 512 KB Stripe payloads, image pixel budget, JWKS size cap | `api/middleware.py`, `core/image_safety.py`, `core/jwks.py` |
| D3 | Denial of wallet | Trial farming, AI spend | club creation 5/day/user, usage cap reservation, budget alerts, rate-limit and auth-failure alerts | `core/rate_limit.py`, `services/usage_service.py`, `infra/modules/{budget,monitoring}.bicep` |
| E1 | Elevation of privilege | Staff acting as admin/owner | `require_role` per route + service-level owner checks (grant/revoke owner, last owner) | `api/deps.py`, `services/member_service.py` |
| E2 | Elevation of privilege | Insecure configuration in Azure | runtime guard refuses: dev auth, SQLite, non-azure backends, http/`*` CORS, AI keys or storage connection strings, missing `WEBHOOK_SECRET_KEYS`, disabled rate limiting or image validation, `DATABASE_ECHO`, SAS TTL > 60 min, DEBUG logs in prod | `core/runtime_guard.py` |
| E3 | Elevation of privilege | Over-privileged identities / supply chain | Function MI: Blob Data **Contributor** + Blob Delegator (was Owner), queue/table data roles, Key Vault Secrets User, Cognitive Services (OpenAI) User; SQL runtime user `db_datareader/db_datawriter` only; CI: `permissions: {}` + per-job minimum, OIDC only, actions pinned by SHA, gitleaks, pip-audit, npm audit, Checkov, CodeQL, SBOM | `infra/modules/rbac.bicep`, `infra/scripts/sql-grant-mi.sql`, `.github/workflows/*` |

## 4. Controls by layer

**API.** Middleware order: SecurityHeaders → RequestId → CORS (explicit origins, no credentials, never `*`) →
BodyLimit → app. Request ids are validated (`[A-Za-z0-9._-]{1,100}`) or generated. New routers inherit deny-by-default;
use `CurrentUserDep`, `StaffDep`/`AdminDep`/`OwnerDep`, `PlatformDep` (or `PlatformStaffDep` for GET) and a limit
dependency (`CaptureLimit`, `HeavyLimit`, `InviteLimit`, `FeedbackLimit`, `ExportLimit`, `ClubCreateLimit`,
`PublicLimit`, `TokenLimit`). Raise authorisation failures with `deps.deny_access(...)` so they are audited.
`PlatformDep` and `PlatformStaffDep` share the per-user `admin_user` bucket; cross-tenant platform reads (club
dashboard, competition mirrors, feedback inbox) are audited as `platform_admin_access` once per path and hour.

**Public routes (allow-list).** `GET /health`, `GET /health/ready`, `GET /meta/plans`, `POST /billing/webhook`,
`GET /invites/lookup`, `GET /public/leaderboards/{token}` (revocable 256-bit share token stored as SHA-256, optional
expiry ≤ 366 days, published competitions only, names and scores only, `no-store`/`noindex`/`no-referrer`) and,
with `BLOB_BACKEND=local` only, `/_local-blob/*` (HMAC-signed). Source of truth: `app/api/public_routes.py` and
`app/api/route_security.py`.

**Frontend.** CSP `script-src 'self'` (no `unsafe-inline`/`unsafe-eval`; `style-src 'unsafe-inline'` remains for Vue
style bindings), `object-src 'none'`, `frame-ancestors 'none'`, exact API/Blob/Entra origins filled at deploy (the
generator fails on placeholders or unsafe script sources). Trusted Types are report-only
(`require-trusted-types-for 'script'; trusted-types vue default`) until the service-worker registration and MSAL are
verified; then move the directive into the enforced CSP. Route guards keep `/admin` pages for platform staff
(`frontend/src/router/guards.ts`); the server enforces it regardless.

**Infrastructure.** Storage: TLS 1.2, https only, no shared keys, no public containers, versioning + soft delete
(7 days) with previous versions expiring after 1 day, optional Defender for Storage incl. malware scanning on upload.
Key Vault: RBAC, soft delete, purge protection (test/prod). SQL: Entra-only, TLS 1.2, auditing to Log Analytics
(auth success/failure, permission/role changes), optional Defender for SQL, firewall = Azure services only (none with
private networking). AI: `disableLocalAuth`, custom subdomains, network ACLs. Function App: https only, TLS 1.2,
FTPS/SCM basic auth off, remote debugging off. Diagnostics to Log Analytics for every resource that supports them;
alerts for 5xx, auth-failure spikes, authorisation-denial spikes, rate-limit spikes, poison queues, failed scans,
SQL CPU and budget. `CanNotDelete` locks on prod Storage, Key Vault, SQL database and Log Analytics.

**Optional upgrade.** Azure Front Door Premium + WAF (OWASP managed rules, bot protection, global per-IP rate limits)
in front of the API and the SPA (~EUR 300/month); the in-process limits stay as the second layer.

## 5. Residual risks

| Risk | Why accepted / next step |
|---|---|
| Rate limits are per instance (N instances ⇒ N× the rate) | Good enough for abuse and bugs; Front Door/WAF or Redis for global quotas |
| Storage blob endpoint stays public even with private networking | Browsers upload/download directly with SAS (ADR-0014); closing it requires proxying uploads through the API |
| SQL public endpoint stays enabled (firewall-closed) for CD migrations | Use a self-hosted runner in the VNet to disable it |
| Legacy webhook secrets created before ADR-0025 stay plaintext until rotated | Rotate via `POST /webhooks/{id}/rotate-secret`; a warning is logged on each use |
| `style-src 'unsafe-inline'`; Trusted Types only report-only | Vue style bindings; enforce TT after browser verification |
| E-mail binding of invites trusts the token's e-mail claim | Entra External ID verifies e-mail at sign-up (OTP); enable it for every user flow |
| In-memory per-user audit throttle may drop denial entries during floods | The request is still refused and a structured `authz_denied` log line + 403 alert remain |
| Action SHAs for CodeQL, lychee, Azure functions/SWA deploy actions not yet pinned | Marked `TODO(ADR-0025)`; pin on the next Dependabot cycle |
| Python lock generated in CD; no `package-lock.json` committed | See REVIEW.md; commit both to make audits and SBOMs reproducible |
| HEIC needs the optional `pillow-heif` plugin; without it HEIC uploads are refused | The PWA converts captures to JPEG before upload |
