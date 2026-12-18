# CardSnap Golf: Implementation Plan

Three builders work in parallel: **Backend (BE)**, **Frontend (FE)** and **Infra + CI/CD (OPS)**. The contract
between them is [API.md](API.md) (precedence #1), [DATA_MODEL.md](DATA_MODEL.md) and the env vars in
[ARCHITECTURE.md §3](ARCHITECTURE.md#3-configuration-environment-variables-appcoreconfigpy-pydantic-settings-no-prefix).
Nobody changes a contract alone. Contract changes go through a PR that touches API.md and is approved by all three
builders.

## 0. Ground rules

- The folder layout is fixed by [README.md](../README.md#repository-layout). Branches are named `be/*`, `fe/*` and
  `ops/*`, and PRs go to `main` with CI green and one review.
- Conventional Commits. CI enforces the 100% coverage gates from day 1, so nothing is "added later".
- FE does not wait for BE. It develops against **MSW** (Mock Service Worker) handlers in `frontend/src/api/mocks/`,
  written from API.md examples. The mocks are used by tests and by `npm run dev:mock`. They are excluded from the
  production bundle but included in coverage, because tests import them.
  *Status (review 2026-12-18): not built. The unit tests stub the endpoint modules with `vi.spyOn` instead, and there
  is no `dev:mock` script; run the backend with fakes (`AUTH_MODE=dev`, `*_BACKEND=fake`) for a cloud-free UI.*
- BE does not wait for OPS. Local runs use SQLite and the fake adapters (`*_BACKEND=fake|local|inline`).
- OPS does not wait for BE or FE. It deploys a placeholder `function_app.py` (health only) and a placeholder
  `index.html` until the real artifacts exist.

## 1. Phases and milestones

| Phase | Weeks | Milestone (demo) |
|---|---|---|
| P0 Foundations | 1 | Repo, CI green on empty skeletons, dev infra deployed, `/api/v1/health` live in dev, FE shell on SWA |
| P1 Core data | 2–3 | Sign-in (Entra + dev), create club, club picker, team invites, courses/tees, golfers CRUD + import |
| P2 Scan pipeline | 4–6 | Template editor + auto-layout, capture → upload → pipeline (real DI/AOAI in dev) → validation → approve |
| P3 Competitions & billing | 7–8 | Competitions + leaderboard + CSV/print, Stripe checkout/portal/webhook, usage meter, trial 402, overage timer |
| P4 Extras & hardening | 9–10 | Webhooks, accuracy dashboard, audit log, offline queue, duplicates, signatures, i18n complete, E2E, load test |
| P5 Launch | 11 | test → prod promotion, runbooks, pilot clubs (3) |

## 2. Work breakdown

### 2.1 Backend (BE)

| ID | Phase | Task | Output / notes |
|---|---|---|---|
| BE-01 | P0 | Scaffold `pyproject.toml` (Python 3.12). Runtime deps: fastapi, azure-functions, sqlalchemy>=2, alembic, pydantic>=2, pydantic-settings, pyodbc, azure-identity, azure-storage-blob, azure-storage-queue, azure-ai-documentintelligence, openai, opencv-python-headless, numpy, stripe, pyjwt[crypto], httpx, azure-communication-email, python-multipart, azure-monitor-opentelemetry. Dev deps: pytest, pytest-cov, hypothesis, ruff, mypy, uvicorn[standard], pip-tools, types-*. | ruff (`select = ["E","F","I","B","UP","S","SIM","RUF","TID"]`, line 110), mypy `strict = true`, pytest/coverage config |
| BE-02 | P0 | `core/config.py` Settings (all ARCHITECTURE §3 vars) with startup validation (AUTH_MODE guard) | |
| BE-03 | P0 | `main.py` create_app: request-id middleware, error handlers (AppError → §0.5 envelope, RequestValidationError → 422 `validation_error`), CORS, routers, `/health`, `/health/ready`; `function_app.py`, `host.json` | |
| BE-04 | P0 | `domain/enums.py` with every enum from API.md §12 | |
| BE-05 | P1 | `domain/whs.py`, `stableford.py`, `scoring.py` (SPEC §4.1–4.4) with table-driven and hypothesis tests | stdlib-only test (AST) |
| BE-06 | P1 | `domain/name_match.py` + `nicknames.py`, `confidence.py`, `template_geometry.py`, `pricing.py`, `usage.py` | |
| BE-07 | P1 | `db/` models for all DATA_MODEL tables, naming convention, `alembic/versions/0001_initial.py` (hand-checked for mssql filtered indexes), `session.py` (sqlite / mssql + token) | Migration test: upgrade/downgrade on SQLite. Smoke test against Azure SQL in the CD dev deploy |
| BE-08 | P1 | Auth: `adapters/auth_entra.py` (JWKS cache, claims), `auth_dev.py`; `core/security.py` (`AuthContext`, `require_role`, platform admin); JIT user provisioning | |
| BE-09 | P1 | Tenancy: `TenantRepository`, cross-tenant 404 test fixture `two_clubs` | |
| BE-10 | P1 | Routers: me, clubs, club, members, invites (+ EmailSender console/ACS), courses/tees, golfers (+ import, match, export, erase), audit-log | |
| BE-11 | P2 | Ports + adapters: blob (azure user-delegation SAS, local HMAC, memory), queue (azure, inline), ocr (azure DI read/layout, fake), vision (AOAI json_schema, fake), aligner (OpenCV: quality, deskew, ORB/RANSAC, dHash, ink ratio) | Azure adapters are unit-tested with mocked SDK clients |
| BE-12 | P2 | `/uploads`, `/_local-blob`, `POST /scans` (usage + plan check + enqueue, idempotency) | |
| BE-13 | P2 | `services/pipeline.py` (SPEC §3.5, steps 1–14), `worker.py`, failure handling | Golden tests with fixture cards and `.truth.json`/`.ocr.json` sidecars |
| BE-14 | P2 | Templates: CRUD, de-skew on create, validation, activate/clone, `services/auto_layout.py` | |
| BE-15 | P2 | Scan review endpoints: detail, PATCH meta, cells, players, approve, reject, reprocess, reopen, delete, counts | |
| BE-16 | P3 | Competitions + leaderboard (count-back) + results.csv + rounds.csv | |
| BE-17 | P3 | Billing: Stripe adapter, checkout, portal, webhook (idempotent), `/billing`, `/usage/history`, `/meta/plans`, `monthly_overage` timer, `scripts/stripe_bootstrap.py` | |
| BE-18 | P4 | Webhooks (endpoints, deliveries, `deliver_webhook` queue function, SSRF guard), analytics/accuracy, admin endpoints + evaluation dataset, `retention_sweep` timer | |
| BE-19 | P4 | `scripts/evaluate.py` (cell accuracy on `tests/fixtures/eval/` labelled cards, real adapters, manual run), `scripts/seed_dev.py`, `scripts/make_admin.py` | Not part of the coverage scope (`scripts/` is excluded; it is not in `app/`) |
| BE-20 | P4 | Performance: N+1 checks (scan detail ≤ 6 queries), load test with Locust script in `backend/tests/load/` (manual) | |

### 2.2 Frontend (FE)

| ID | Phase | Task |
|---|---|---|
| FE-01 | P0 | Vite + Vue 3 + TS scaffold. Deps: pinia, vue-router, vue-i18n, vue-konva + konva, @azure/msal-browser, idb, vite-plugin-pwa. Dev deps: vitest, @vitest/coverage-v8, @vue/test-utils, jsdom, msw, fake-indexeddb, eslint (flat config, `eslint-plugin-vue`, `typescript-eslint`), vue-tsc, prettier. Scripts: `dev`, `dev:mock`, `build`, `preview`, `lint`, `typecheck`, `test`, `test:coverage` |
| FE-02 | P0 | `config.ts` runtime config, `api/client.ts` (ApiError, headers, 401 → re-login, 402 → upgrade dialog), `api/types.ts` (all API.md schemas/enums), MSW mocks |
| FE-03 | P0 | i18n setup with 8 locale files (en is complete and the others start as machine-translated placeholders), locale-key parity test, `useLocaleFormat` (Intl dates/numbers, units, `+x.x` handicap) |
| FE-04 | P1 | Auth (MSAL redirect + dev mode), router guards, `SignInView`, `ClubPickerView`, `ClubCreateView`, `InviteAcceptView`, `AppShell`/nav by role |
| FE-05 | P1 | `CoursesView`, `CourseEditorView` (holes and tees tables with validation), `GolfersView` (search, import), `GolferDetailView` (aliases, history, rounds, SVG handicap chart, export/erase), `TeamView`, `SettingsView` |
| FE-06 | P2 | `CaptureView`: `useCamera`, guide frame, `lib/image.ts` resize/encode, `lib/quality.ts` (Laplacian variance, glare ratio: pure and unit-tested on synthetic ImageData), upload flow, `offlineQueue` store (IndexedDB) |
| FE-07 | P2 | `TemplateEditorView`: konva canvas, grid tool, dividers, role chips, fields, undo/redo, versions, auto-layout banner, debounced save, server validation errors |
| FE-08 | P2 | `ScanQueueView` (filters, polling), `ValidationView`: `ScanImageOverlay` (polygons by band + icons), `ScoreGrid` (`useKeyboardGrid`), `CellZoom`, `GolferPicker`, totals and reconciliation display, approve/override/reject/reopen |
| FE-09 | P3 | `CompetitionsView`, `CompetitionDetailView` (settings, divisions, leaderboard tabs, CSV download, close/publish), `CompetitionPrintView` (print CSS) |
| FE-10 | P3 | `BillingView` (plans from `/meta/plans`, currency/interval selector, checkout redirect, portal, usage history), `DashboardView` (`UsageMeter`, counts, recent, open competitions), 402 upgrade dialog |
| FE-11 | P4 | `IntegrationsView` (webhooks, secret shown once, deliveries, CSV exports), `AccuracyView`, `AuditLogView`, `PlatformAdminView` |
| FE-12 | P4 | PWA manifest and icons, install prompt, offline banner, a11y pass (axe in tests for key views), full translations reviewed by native speakers for es, fr, de, it, pt, nl and sv |
| FE-13 | P4 | Playwright E2E (`frontend/e2e/`, not in coverage): sign-in (dev), create club, course, template (fixture), scan with fake adapters, validate, approve, leaderboard |

### 2.3 Infra (OPS)

| ID | Phase | Task |
|---|---|---|
| OPS-01 | P0 | `infra/main.bicep` + all modules (ARCHITECTURE §8), `env/{dev,test,prod}.bicepparam`, `bicepconfig.json` (linter rules as errors) |
| OPS-02 | P0 | Resource groups `rg-cardsnap-{env}` (created by the bootstrap script `infra/scripts/bootstrap.sh`), GitHub OIDC federated credentials, Contributor + User Access Administrator (RBAC assignments) on each RG for the deploy SP, SQL admin group |
| OPS-03 | P0 | Key Vault secrets placeholders, Entra External ID tenant + app registrations (documented manual runbook `infra/README.md`) |
| OPS-04 | P1 | Function app settings wiring (all env vars), Key Vault references, blob CORS, lifecycle rule, SWA config + `staticwebapp.config.json` CSP |
| OPS-05 | P3 | Budget alerts, monitoring alerts (ARCHITECTURE §10), ACS email domain |
| OPS-06 | P4 | Prod hardening: storage `allowSharedKeyAccess=false`, KV purge protection, SQL auditing to Log Analytics, ZRS storage, `functionMaxInstances` tuning |

### 2.4 CI/CD (OPS)

`.github/workflows/`:

**`ci.yml`** runs on `pull_request` and on `push` to non-main branches. Its jobs run in parallel:

| Job | Steps |
|---|---|
| `backend` (ubuntu-latest, python 3.12, working-directory `backend`) | `pip install -e ".[dev]"` → `ruff check .` → `ruff format --check .` → `mypy app function_app.py` → `pytest --cov=app --cov=function_app --cov-branch --cov-report=xml --cov-report=term-missing --cov-fail-under=100` → `alembic upgrade head && alembic downgrade base` (SQLite) |
| `frontend` (node 20, working-directory `frontend`) | `npm ci` → `npm run lint` → `npm run typecheck` (vue-tsc --noEmit) → `npm run test:coverage` (thresholds 100) → `npm run build` |
| `infra` | `az bicep build --file infra/main.bicep` → `az bicep lint --file infra/main.bicep` → build each `.bicepparam` (`az bicep build-params`) |
| `docs` | markdown link check on `docs/` and `README.md` (lychee, offline mode) |

**`cd.yml`** runs on `push` to `main` and on `workflow_dispatch`. Permissions are `id-token: write` and
`contents: read`.
1. `build`: build once and upload the artifacts.
   - `backend.zip`: contents of `backend/` minus tests, plus `.python_packages/lib/site-packages` from
     `pip install -r requirements.txt --target`.
   - `frontend-dist.zip`: `npm run build` output, without `config.json`.
   - `alembic` is included in `backend.zip`.
2. `deploy-dev` (environment `dev`, automatic), then `deploy-test` (environment `test`, required reviewers), then
   `deploy-prod` (environment `prod`, required reviewers + `main` only). Each deploy job:
   1. `azure/login@v2` (OIDC: `vars.AZURE_CLIENT_ID`, `vars.AZURE_TENANT_ID`, `vars.AZURE_SUBSCRIPTION_ID`)
   2. `az deployment group create -g ${{ vars.AZURE_RESOURCE_GROUP }} -f infra/main.bicep -p infra/env/<env>.bicepparam`,
      which captures the outputs
   3. DB migration: add a temporary firewall rule for the runner IP, then `DATABASE_AUTH=entra_token alembic upgrade head`
      (AzureCliCredential through DefaultAzureCredential), run the idempotent `sqlcmd` script creating the
      function MI user and roles, and remove the firewall rule (`if: always()`)
   4. `Azure/functions-action@v1` with `sku: flexconsumption`, `package: backend.zip` and `remote-build: false`
   5. Write `config.json` from environment `vars` (`API_BASE_URL`, `ENTRA_CLIENT_ID`, `ENTRA_AUTHORITY`,
      `ENTRA_KNOWN_AUTHORITY`, `ENTRA_API_SCOPE`, `APPINSIGHTS_CONNECTION_STRING`), then
      `Azure/static-web-apps-deploy@v1` (`skip_app_build: true`) with the deployment token fetched via
      `az staticwebapp secrets list`
   6. Smoke tests: `curl -f $API/api/v1/health/ready` (5 retries, 10 s), `curl -f https://<swa>/config.json`, and
      `GET /api/v1/meta/plans` returns 5 plans

**`codeql.yml`** runs on PR, on push to main, and weekly, for python and javascript-typescript.

**`.github/dependabot.yml`** updates pip (`/backend`), npm (`/frontend`) and github-actions (`/`) weekly, grouped
minor/patch.

GitHub Environments `dev`, `test` and `prod` each hold the vars `AZURE_CLIENT_ID`, `AZURE_TENANT_ID`,
`AZURE_SUBSCRIPTION_ID`, `AZURE_RESOURCE_GROUP`, `API_BASE_URL`, `ENTRA_CLIENT_ID`, `ENTRA_AUTHORITY`,
`ENTRA_KNOWN_AUTHORITY`, `ENTRA_API_SCOPE` and `APPINSIGHTS_CONNECTION_STRING`. No secrets are needed (OIDC).

## 3. Test strategy

### 3.1 Coverage gates (blocking)
- Backend: **100% line and branch** for `app/` and `function_app.py`. Allowed exclusions are only in
  `[tool.coverage.report] exclude_also = ["if TYPE_CHECKING:", "^\\s*\\.\\.\\.$", "@overload"]`. A `# pragma: no cover`
  is forbidden, which CI checks with `! grep -rn "pragma: no cover" app function_app.py`.
- Frontend: Vitest `coverage.provider = 'v8'`, `include = ['src/**/*.{ts,vue}']`,
  `exclude = ['src/**/*.d.ts', 'src/i18n/locales/**']`,
  `thresholds = { lines: 100, branches: 100, functions: 100, statements: 100 }`. A `v8 ignore` comment is forbidden,
  checked in CI with grep.

### 3.2 Backend test layers
| Layer | Location | What |
|---|---|---|
| Domain unit | `tests/unit/domain/` | Table-driven WHS cases. Expected values come from the official WHS examples (CH for HI 12.4, slope 131, CR 72.1, par 72 → 15; plus handicaps; 9-hole). Stableford, NDB, count-back permutations, name match (diacritics: "José Müller" ≈ "Jose Muller"; nicknames), confidence weights/caps/bands, geometry (homography identity/translation/perspective), pricing decision table. Hypothesis properties: points ≥ 0, AGS ≤ gross sum, sum of strokes received == PH |
| Stdlib guard | `tests/unit/domain/test_stdlib_only.py` | AST import scan against `sys.stdlib_module_names` |
| Services | `tests/unit/services/` | Pipeline with fake ports (every branch: quality reject, auto-layout, alignment weak/fail, vision schema failure, duplicate, signatures, auto-approve on/off), approve/reopen, usage/credit, overage timer, retention, webhooks with backoff |
| Adapters | `tests/unit/adapters/` | Azure SDK clients mocked (`unittest.mock`); Stripe via `stripe` objects mocked; OpenCV aligner on real fixture images (`tests/fixtures/cards/*.jpg`, synthetic perspective-warped copies generated in the test) |
| API | `tests/api/` | FastAPI `TestClient`, SQLite in-memory (StaticPool), `AUTH_MODE=dev`. Every endpoint: happy path, role matrix (staff/admin/owner/non-member/platform admin), validation errors, cross-tenant 404, error envelope shape |
| Contract | `tests/api/test_route_inventory.py` | The set of `(method, path)` in the FastAPI app == API.md §14 inventory (copied list) |
| Migrations | `tests/integration/test_migrations.py` | Alembic upgrade → models metadata diff is empty (`alembic check`), downgrade base |
| Functions | `tests/unit/test_function_app.py` | Import `function_app`, invoke the trigger functions with fake `QueueMessage`/`TimerRequest` |

### 3.3 Frontend test layers
- Pure libs (`lib/*`) with exhaustive cases: synthetic ImageData for blur/glare, resize maths, CSV and units.
- Stores with MSW handlers, covering success, error codes, 402 dialog and the offline queue (fake-indexeddb).
- Components and views with `@vue/test-utils` mounted with router, pinia and i18n. Konva is stubbed with `vue-konva`
  global stubs, while the geometry and editor state logic live in testable composables (`useTemplateEditor.ts`).
- The i18n parity test checks that every locale has exactly the key set of `en.json`, and that every error code in
  API.md §13 has an `errors.<code>` key.
- a11y: `axe-core` assertions on `ValidationView`, `CaptureView` and `DashboardView`.

### 3.4 Other
- E2E with Playwright against the local stack (fakes), run nightly and on release (non-blocking for PRs in P0–P3,
  blocking from P4).
- Accuracy evaluation: `scripts/evaluate.py` on ≥ 100 labelled real cards from pilot clubs (anonymised). The release
  gate is cell accuracy ≥ 98.5% after merge, green-band precision ≥ 99.7%, and red-band recall of errors ≥ 90%.
- Load: Locust simulating 30 registrations/min for 10 min in `test`, with pipeline p95 ≤ 45 s.

## 4. Definition of Done (every PR)

1. Behaviour matches SPEC and API (or the docs are updated in the same PR, with all-builders approval for contract
   changes).
2. CI green: lint, type check, tests with **100% coverage**, Bicep build/lint, CodeQL with no new high alerts.
3. New endpoints are listed in the API.md §14 inventory, documented with request/response/errors, and covered by the
   role-matrix and cross-tenant tests.
4. New UI strings exist in all 8 locale files, there are no hard-coded user-facing strings (eslint
   `vue/no-bare-strings-in-template`), and the views are keyboard accessible.
5. DB changes have an Alembic migration that runs on SQLite and is reviewed for mssql (filtered indexes, no cascades).
6. Observability: errors are logged with `request_id`/`club_id`, and new pipeline steps emit a duration metric.
7. Security: tenant filter via repositories, no secrets in code, and inputs validated.
8. Deployed to dev automatically and smoke tests pass.

**Milestone DoD** adds a demo in dev, the updated README quickstart, and an ADR for any new significant decision.

## 5. Risks and mitigations

| # | Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|---|
| R1 | Handwriting accuracy is below target (messy pencil, rain-soaked cards) | M | H | Hybrid OCR + vision with agreement signal, reconciliation against written totals, staff review of amber/red cells, evaluation set from pilots, optional red-cell escalation model |
| R2 | Alignment fails on folded or curled cards | M | M | Card-quad de-skew before ORB, RANSAC thresholds tuned, vision-only fallback with `course_unknown`/no polygons, capture guide frame |
| R3 | AI cost per card above plan (bigger model needed) | L | H | Sensitivity in PRICING §3.1, per-card cost KPI, model is a Bicep param, red-cell-only escalation |
| R4 | Azure OpenAI quota or regional capacity in swedencentral | M | M | DataZoneStandard deployment, capacity param, retry with backoff on 429, queue smooths peaks |
| R5 | Flex Consumption cold start makes the API sluggish in the morning | M | L | `alwaysReady` 1 instance for the `http` group in prod (≈ €10/month, budgeted), lightweight imports (lazy-import OpenCV/OpenAI in worker paths only) |
| R6 | pyodbc / ODBC Driver 18 availability on Flex Python image | L | H | P0 smoke test against Azure SQL from the dev Function App, with a fallback to `mssql+pymssql` documented in ADR-0004 |
| R7 | Azure SQL serverless auto-pause causes a first-request delay (~1 min resume) | M | L | `/health/ready` used by the FE retry banner; prod `autoPauseDelay` = 60 min with min capacity 0.5; connection retry (3×) in session |
| R8 | Tenant data leakage bug | L | H | Repository-enforced filter, cross-tenant test fixture on every endpoint, code review checklist |
| R9 | WHS rule misinterpretation (rounding, 9-hole) | M | M | Domain tests with official examples, ADR-0016, club-configurable allowance; we don't submit to the authority in v1 |
| R10 | Parallel builders diverge | M | M | API.md precedence, route inventory test, MSW mocks from API.md, weekly contract sync |
| R11 | GDPR (images contain names and signatures) | M | M | Retention sweep, EU residency, erase flow, DPA template for clubs |
| R12 | Stripe webhook ordering/duplication | M | M | `stripe_events` idempotency, always re-fetch the subscription from the Stripe API on subscription events |
