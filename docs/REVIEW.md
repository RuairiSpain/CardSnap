# Senior review (2026-12-18)

Scope: backend, frontend, infra, workflows and docs, checked against API.md > DATA_MODEL.md > SPEC.md. All findings
below were fixed in this change unless listed under "Remaining risks".

## Findings and fixes

| Sev. | Finding | Fix |
|---|---|---|
| High | Webhook SSRF: URL re-resolved by httpx after the check (DNS rebinding); CGNAT, IPv4-mapped, NAT64/6to4 and Teredo addresses not blocked | `core/ssrf.py` requires globally routable addresses (embedded IPv4 checked); the sender connects to the vetted IP with Host/SNI = hostname, reads ≤ 64 KB |
| High | No rate limiting anywhere (`rate_limited` unused) | `core/rate_limit.py` token buckets per user/club/IP on capture, heavy, invite, token and public endpoints; `429` + `Retry-After` (API.md §0.6, ADR-0024) |
| High | Only `AUTH_MODE=dev` was guarded: local/memory blobs with the default signing key, inline queue, fakes, SQLite or http CORS could run in Azure | `core/runtime_guard.py` refuses to build the container in dev/test/prod with such settings |
| High | GDPR erase left personal data in audit entries, stored webhook payloads, name-cell corrections, other players' candidate lists and the golfer's HI | `GolferService.erase` scrubs all of them (`domain/redaction.py`) |
| High | CSP hard-coded `*.azurewebsites.net` (wrong for a custom API domain) and wildcard Blob/CIAM hosts; the generator's `<api-host>` placeholder never existed | CSP placeholders filled at deploy with exact API, Blob, Entra and App Insights origins; deploy fails if one remains (CORS approach of ADR-0013 kept, no SWA linked backend) |
| High | CI/CD: `npm ci` without a lock file; tests ran on unpinned versions while CD shipped other pins; transitive deps unpinned | CI installs with `-c requirements.txt`; CD compiles a hashed lock and installs with `--require-hashes`; npm falls back to `npm install` until a lock is committed |
| High | Leaderboard: a stroke round without a total ranked as 0, i.e. first | Unranked (NR) when the total is missing |
| High | Frontend reconciliation flagged written `NR`/`-`/`X`/unreadable totals as mismatches and treated `0` as a score; the server treats them as n/a | `parseWrittenTotal` and `sumSegment` mirror `scoring.written_total` / `card._hole_result` |
| Med | Body limit only on `Content-Length`, answered `400`, and sat outside CORS | Streaming check, `413 payload_too_large` (also for the 2 MB CSV import), CORS outermost |
| Med | Stripe idempotency was check-then-insert (duplicate delivery → 500) | Insert-first on `stripe_events.id`; a concurrent duplicate gets `409` so Stripe retries |
| Med | Competition division ids from the client were inserted as-is (PK clash → 500, cross-tenant id probe) | Reused only for the competition's own divisions |
| Med | Trial was 30 days in code/docs; owner decision is 10 cards valid 1 month | One calendar month (`pricing.trial_end`), `Plan.trial_months` in API/frontend, docs aligned |
| Med | Queue trigger names hard-coded; two divergent `local.settings.*` files | `%SCAN_QUEUE_NAME%`/`%WEBHOOK_QUEUE_NAME%` bindings; one `local.settings.sample.json` |
| Med | Infra: storage shared key on in dev, `*` blob CORS headers, FTP/SCM basic auth on, `useFreeLimit` on any SKU, no Blob endpoint output for the CSP | Shared key off everywhere, CORS `content-type`/`x-ms-*`, basic auth off, free offer only for `GP_S_*` ≤ 32 GB, `storageBlobEndpoint` output |
| Med | CSV export escaped `=+-@` but not tab/CR, and `float()` let `-1e5`/`+inf` through | OWASP prefixes incl. tab/CR; only plain signed decimals stay numeric |
| Med | Console e-mail adapter logged invite links at INFO; audit IP used the spoofable left-most `X-Forwarded-For` | Body at DEBUG (console refused in prod); right-most entry |
| Low | User-delegation SAS allowed http; local-blob CORS lacked `x-ms-blob-type`; deleted-club invite returned `not_found` | `protocol=https`; header allowed; `invite_invalid` |
| Low | Frontend: 429/5xx failed queued captures permanently; admin/accuracy/export types not nullable; `AdminClubDetail` missing; dead `trialDuration` | `ApiError.isTransient`/`retryAfter`, captures stay queued; types fixed; dead code removed |
| Low | Template editor canvas was mouse-only | `BoxEditor` (element picker, x/y/w/h in %, add without drawing) + arrow-key nudge/resize on the focused canvas, 8 locales |
| Low | Response shapes only in prose | Pydantic response models (`api/schemas/responses.py`) in OpenAPI + contract tests (`extra="forbid"`) |
| Low | Doc/config drift: README layout and `dev:mock`, `FUNCTIONS_EXTENSION_VERSION` on Flex, outputs list, prod AOAI capacity, coverage excludes vs ADR-0023, an import-order (ruff I001) error | Docs, pyproject and imports corrected |

Golf rules (`app/domain`) were re-derived: course/playing handicap, 9-hole CH with CR9/Slope9, plus-handicap stroke
allocation from SI 18 upward, NDB/AGS, differential with PCC (PCC/2 for 9 holes), Stableford, par/bogey and count-back
(last 9/6/3/1, fractional net) match SPEC §4; no other defects found.

## Verification run here (no pip/npm installs available)

- `python tools/check_static.py`: 161 files, 0 problems; rough ruff-isort check: clean.
- `python tools/run_domain_tests.py --extra tests/services/test_stdlib_core.py tests/adapters/test_stdlib_adapters.py --cover …`:
  109 passed, 100.0% line coverage of `app/domain` plus `core/rate_limit`, `core/runtime_guard`, `core/ssrf`,
  `services/csv_util`, `core/errors` (2,106 lines).
- Frontend: `npm run test:lib-node` 151/151 passed; `check-locales` OK (8 locales × 816 keys); TypeScript 5.8.3 strict on
  `src/lib`, `src/api`, `src/i18n`, `src/config.ts`: 0 errors.
- `generate-swa-config.sh` run for prod (custom domains + App Insights), dev (defaults) and an injection attempt (refused).

## Security hardening (2026-12-18, ADR-0025/0026)

A STRIDE pass ([SECURITY.md](SECURITY.md)) closed the earlier security risks: webhook secrets are sealed with
AES-256-GCM (Key Vault key ring), private networking is an option (`enablePrivateNetworking`), the usage cap is
reserved under a row lock, actions are SHA-pinned where verified, and JWT validation, uploads, invites, headers, CORS,
logging, rate limits, audit and infra roles were tightened. Verified here: `tools/check_static.py`,
`tools/run_domain_tests.py`, `tools/run_security_tests.py` (100% line coverage of the security modules),
`npm run test:lib-node`; not executable here: pytest (`tests/api/test_security_api.py` etc.), Vitest, Bicep build.

## Remaining risks (need a real CI run)

- Not executed here: pytest (incl. `tests/api/test_security_api.py`, `tests/services/test_review_hardening.py`),
  ruff, mypy, eslint/prettier, vue-tsc, Vitest coverage, `az bicep build/lint`, gitleaks/Checkov/pip-audit/npm audit.
  The 100% coverage gates are unverified for code that needs FastAPI/SQLAlchemy.
- Keep the `ruff format --check` gate: the first follow-up PR must be the one-time `ruff format .` commit. Commit a
  `package-lock.json` (`npm install`) so `npm ci`, `npm audit` and the SBOM are reproducible; then consider committing
  the hashed Python lock that CD generates so CI and CD share transitive versions.
- Rate limits are per instance (N instances ⇒ up to N× the rate); Front Door Premium + WAF is the documented upgrade.
- Webhook secrets created before ADR-0025 stay plaintext until rotated (warning logged on use).
- With private networking the Blob endpoint (browser SAS uploads) and the firewall-closed SQL endpoint (CD migrations)
  stay public; without it, all data services are public with Entra-only auth (ADR-0026).
- The Function identity's old `Storage Blob Data Owner` assignment must be removed by hand once (infra/README.md §2.6).
- Some actions are still tag-pinned (`TODO(ADR-0025)` comments); Trusted Types run report-only; `style-src
  'unsafe-inline'` remains for Vue style bindings.
- 9-hole score differentials follow ADR-0016 (no 18-hole expected-score conversion of WHS 2024); confirm with the owner.
- The App Insights browser SDK is not wired although `appInsightsConnectionString` is published in `config.json`.

## Review 2 — security hardening, dashboard, feedback, leaderboards (2026-12-18)

Scope: the parallel security-hardening and feature changes (route policy, rate limits, platform dashboard and support
role, feedback, scratch/handicap leaderboards, scorecards, admin mirrors, public share links, migration 0002, Bicep
private networking, workflows). Security first: tenancy/IDOR, the public route, the read-only support role, then
correctness and integration between the two changes. All findings below are fixed unless listed under "Remaining risks".

### Findings and fixes

| Sev. | Area / file | Finding | Fix |
|---|---|---|---|
| High | `infra/main.bicep` | The private-endpoint module loop iterated over an array built from module **outputs** (`storage.outputs.id`, …): Bicep BCP178 (a for-expression must be computable at deployment start), so `enablePrivateNetworking` could not compile | Targets use `resourceId()` over the deterministic names, `dependsOn` the target modules; loop is `enablePrivateNetworking ? targets : []` (also removes the multi-line ternary) |
| High | `services/platform_dashboard_service.py` (`summary`) | Daily statistics were read for one span `min(from, today-364) … max(to, today)`: an old `from` (e.g. 1990) passed the 731-day range check but made every summary/region/country call group decades of live SQL (cheap DoS by any platform staff session) | Two bounded reads: the selected range (≤ 731 days) and the fixed 12-month card windows; test with a 1990 range |
| Med | `api/platform_deps.py` | `PlatformStaffDep` (all dashboard, inbox and mirror GETs) had **no rate limit**; only `PlatformDep` did | Same per-user `admin_user` bucket via the new public `deps.rate_limit`; test |
| Med | `api/routers/feedback.py` | Cross-tenant inbox reads (club users' comments, user ids) by admins/support were not audited, unlike the club dashboard and mirrors | `audit_platform_read` (platform-level entry, so an unknown `club_id` filter can't dangle an FK), once per path and hour; test |
| Med | `services/share_service.py` | Share expiry unbounded (year 9999 accepted); view counter was a read-modify-write on the ORM row (lost updates under concurrent public views) | `expires_at` must be in (now, now + 366 days] → else `422`; atomic `UPDATE … view_count + 1`; `hmac.compare_digest` re-check after the indexed hash lookup; test for far expiry, expiry → `404`, cross-tenant `404` on shares/leaderboard/scorecard |
| Med | `domain/leaderboard.py` | Live tie grouping was not transitive: three entries on the same score, two finished (split by count-back) and one in progress, showed "1, T2, T2" — the in-progress card visibly level with the "sole" leader | Every entry on a score shared with a card in progress ties (count-back applies once no card on that score is still out); ADR-0029/SPEC FR-14.2 updated; domain tests |
| Med | `frontend/src/stores/competitions.ts` | The one-time share URL (secret token) in `lastShare` survived navigation and was shown on **another competition's** share panel; the token/url were also copied into the `shares` list | `open()` of another competition clears current/leaderboard/shares/lastShare; `loadShares()` drops a foreign `lastShare`; list entries go through `lib/share.withoutSecret`; Vitest |
| Med | `frontend/src/components/SharePanel.vue` | No way to set the expiry the API supports; expired links were labelled "Revoked" | Expiry select (never/7/30/90/365 days, `lib/share.ts`), "Expires …" and an Expired badge; 5 keys × 8 locales; Vitest + node tests |
| Low | `frontend/src/api/endpoints/{platform,competitions}.ts` | Route-param ids were interpolated raw into API paths (client-side path traversal from a crafted link, e.g. `/admin/clubs/x%2F..%2F…`) | `encodeURIComponent`, and `.`/`..` (dot segments even when percent-encoded) become an invalid id; test |
| Low | `frontend/public/staticwebapp.config.json` | Public share pages had the app's default referrer/caching headers | `/p/*`: `Cache-Control: no-store`, `Referrer-Policy: no-referrer`, `X-Robots-Tag: noindex, nofollow` (the API already sends these) |
| Low | `frontend/src/lib/dashboard.ts`, `stores/platformDashboard.ts` | Custom ranges > 731 days were only refused by the API; the club drill-down showed the previous club's figures while the next loaded | `validRange` enforces `MAX_RANGE_DAYS`; `loadClub` clears a different club first; tests |
| Low | `alembic/versions/0002_…py` | Downgrade dropped `users.is_platform_support` with its server default still attached (fails on SQL Server) | `drop_column(..., mssql_drop_default=True)` |
| Low | `.github/workflows/cd.yml` | A manual run from any branch was promoted to **test** (only prod checked the ref) | `deploy-test` runs on `main` only; dev still deployable from a branch |
| Low | `app/domain/leaderboard.py` | Import order (ruff I001); count-back rules for 10th-tee/shotgun starts undocumented | Imports sorted; docstring: card hole numbers (R&A/CONGU guidance), net fractions 1/2, 1/3, 1/6, 1/18 pro rata for 9 holes |
| Info | repo root | Stray `scratch/cov` (V8 coverage dumps from an earlier run) | Removed |

Checked and found correct (no change): tenancy of feedback (own vs. admin view), shares, scorecard (round → competition
→ club through the tenant repository, cross-club `404`), admin mirrors (club from the path, STAFF actor, read-only
service paths, audited before the read) and dashboard club detail; support role is GET-only (`route_security`
rejects any non-GET `/admin` route without `PlatformDep`; PATCH feedback, extend-trial, grant-cards need `PlatformDep`;
support never gets club access via `X-Club-Id`); public payload has names/scores only (no ids, membership numbers,
HI, scan or image references), 256-bit `token_urlsafe`, SHA-256 at rest, revocable, published competitions and live
clubs only, `PublicLimit`, `no-store`; KPI formulas (MRR with annual/12, ARR, conversion cohort, auto-approve,
confidence, correction rate, CSAT, NPS, gross margin vs. 30-day AI cost) and grouped SQL (no N+1); CSV exports neutralise
formula prefixes (backend `csv_util`, frontend `csvField`); feedback bounds (rating 1–5, NPS 0–10, comment 2,000
chars after NFC/control-char cleaning, route/app-version allow-lists, `FeedbackLimit`), no `v-html`; prompt rule
(≥ 20 approved scans, 60 days since last submission and last prompt); Stableford/par-bogey gross vs. net, NR/DQ
ordering, "T" labels, 9-hole count-back segments; migration ↔ models (columns, check/unique/index names via the naming
convention); audit actions in `AUDIT_ACTIONS`; rate-limit policy names; public allow-list = actual unauthenticated
routes; timer registration; `WEBHOOK_SECRET_KEYS`/`PLATFORM_ADMIN_SUBJECTS` app settings; routes ↔ API.md; dynamic
and static i18n keys; router guards. Role GUIDs verified: Blob Data Contributor `ba92f5b4-…`, Blob Delegator
`db58b8e5-…`, Key Vault Secrets User `4633458b-…`, Key Vault Secrets Officer `b86a8fe4-44ce-4948-aee5-eccb2c155cd7`
(confirmed against the published built-in role), Cognitive Services OpenAI User `5e0bd9bd-…`, Cognitive Services User
`a97b65f3-…`, Communication and Email Service Owner `09976791-…` (confirmed).

### Verification run here

- `tools/check_static.py`: 196 files, 0 problems. `tools/run_domain_tests.py`: 111 passed, 100% of `app/domain`
  (2,175 lines); with the stdlib service/adapter suites: 129 passed. `tools/run_security_tests.py`: 46 passed, 100%.
- Frontend: `npm run test:lib-node` 185/185; `check-locales` OK (8 × 999 keys); TypeScript 5.8.3 strict on `src/lib`,
  `src/api` and (with minimal vue/pinia stubs) the competitions, platform-dashboard and feedback stores: 0 errors;
  `tests/unit/api/endpoints-platform.test.ts` (22 tests, incl. the new encoding test) run under the node shim.
- Bicep cross-check script (module params, param files): no errors; workflows parse as YAML.

### Remaining risks (updated)

- Still not executable here: pytest (new tests in `tests/api/test_leaderboards.py`, `test_platform_dashboard.py`),
  Vitest (`SharePanel`, store tests), vue-tsc on `.vue` files, ruff/mypy, `az bicep build`, Checkov/gitleaks.
- Platform support staff see scorecard image SAS URLs in the audited admin mirror; drop `image` for `support` if the
  owner wants least privilege there.
- The ACS role (`Communication and Email Service Owner`) includes `ListKeys`; a custom send-only role would be tighter.
- `Azure/functions-action` and `Azure/static-web-apps-deploy` are still tag-pinned (no network here to resolve SHAs).
- A public share GET writes one row update per view (atomic, rate limited per IP and instance); a CDN/Front Door cache
  or batching would be needed for very high traffic. The dashboard still issues ~8–12 grouped queries per drill
  request (bounded, no N+1); the nightly rollup keeps them cheap.
- A scorecard request ranks the competition twice (scratch and handicap positions); fine for club-sized fields.
- Earlier items remain: per-instance rate limits, legacy plaintext webhook secrets until rotated, Trusted Types
  report-only, `style-src 'unsafe-inline'`, ADR-0016 9-hole differentials, App Insights browser SDK not wired.
