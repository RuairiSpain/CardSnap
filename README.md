# CardSnap Golf

Golf club staff photograph paper scorecards. CardSnap reads the names, handicaps and hole-by-hole scores for 1–4
players, flags doubtful cells by confidence, matches golfers, and computes WHS, Stableford and par/bogey results.
Staff validate and approve the cards, and competitions get leaderboards with count-back, CSV exports and printable
results.

The product is a multi-tenant SaaS on Azure: a Vue 3 PWA, Python FastAPI on Azure Functions Flex Consumption,
Azure SQL, Document Intelligence and Azure OpenAI, with billing through Stripe.

## Documentation

| Doc | Purpose |
|---|---|
| [docs/SPEC.md](docs/SPEC.md) | Product, functional and non-functional spec, domain rules |
| [docs/API.md](docs/API.md) | **REST contract** (`/api/v1`): endpoints, JSON, errors, enums, route inventory. Highest precedence |
| [docs/DATA_MODEL.md](docs/DATA_MODEL.md) | Tables, columns, types, keys, indexes |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Components, env vars, pipeline sequence, Azure resources, security |
| [docs/PRICING.md](docs/PRICING.md) | Plans, unit economics, Stripe setup |
| [docs/IMPLEMENTATION_PLAN.md](docs/IMPLEMENTATION_PLAN.md) | Phases, work breakdown, DoD, test strategy, risks |
| [docs/adr/](docs/adr/README.md) | Architecture decision records |
| [docs/REVIEW.md](docs/REVIEW.md) | Senior review: findings, fixes and remaining risks |
| [docs/SECURITY.md](docs/SECURITY.md) | Threat model (STRIDE), controls mapped to code/infra, residual risks; [SECURITY.md](SECURITY.md) = disclosure policy |

## Repository layout

This layout is canonical and matches the repository.

```
cardsnap/
├── README.md
├── docs/                         # specs + ADRs
├── backend/
│   ├── function_app.py           # Azure Functions entry: AsgiFunctionApp + queue/timer triggers
│   ├── host.json
│   ├── local.settings.sample.json # copy to local.settings.json for `func start` (Azurite)
│   ├── pyproject.toml            # deps (ranges) + ruff/mypy/pytest/coverage config
│   ├── requirements.txt          # top-level runtime pins: CI constraints; CD compiles the hashed full lock
│   ├── alembic.ini
│   ├── alembic/                  # env.py, versions/
│   ├── app/
│   │   ├── main.py               # create_app()
│   │   ├── worker.py             # scan/webhook job handlers
│   │   ├── timers.py             # monthly_overage, retention_sweep
│   │   ├── api/                  # routers/, schemas/, deps.py, errors.py
│   │   ├── domain/               # STDLIB ONLY: enums, whs, stableford, scoring, card, confidence, leaderboard,
│   │   │                         #   name_match, nicknames, template_geometry, pricing, usage, redaction
│   │   ├── services/             # ports.py (Protocols) + use-case services, pipeline, auto_layout
│   │   ├── adapters/             # azure/stripe/opencv/acs implementations + fakes
│   │   ├── db/                   # base.py, models.py, session.py, repositories/
│   │   └── core/                 # config, container (DI), security, errors, audit, logging, ssrf,
│   │                             #   rate_limit, runtime_guard
│   ├── scripts/                  # seed_dev.py, evaluate.py, stripe_bootstrap.py, make_admin.py
│   ├── tools/                    # check_static.py, run_domain_tests.py (stdlib-only gates)
│   └── tests/                    # domain/, services/, adapters/, api/, fixtures/, conftest.py, stubs.py
├── frontend/
│   ├── index.html, package.json, vite.config.ts, tsconfig.json, eslint.config.js
│   ├── public/                   # config.json (runtime config), staticwebapp.config.json, icons/
│   ├── src/
│   │   ├── main.ts, App.vue, config.ts
│   │   ├── api/                  # client.ts, types.ts, endpoints/
│   │   ├── auth/                 # msal.ts, devAuth.ts
│   │   ├── stores/               # Pinia stores
│   │   ├── router/               # index.ts + guards
│   │   ├── views/                # *View.vue (one per screen, SPEC §6)
│   │   ├── components/           # reusable components (konva overlays, grid, pickers…)
│   │   ├── composables/          # useCamera, useImageQuality, useKeyboardGrid, usePolling…
│   │   ├── lib/                  # pure helpers: image, quality, idb, csv, units, handicap
│   │   └── i18n/                 # index.ts, locales/{en,es,fr,de,it,pt,nl,sv}.json
│   ├── scripts/                  # check-locales.mjs, node-test/ (dependency-free lib test runner)
│   ├── tests/                    # unit/ mirroring src/, fixtures.ts, helpers.ts, setup.ts
│   └── e2e/                      # Playwright (not in coverage)
├── infra/
│   ├── main.bicep
│   ├── bicepconfig.json
│   ├── modules/                  # monitoring, storage, functionapp, staticwebapp, keyvault, sql,
│   │                             #   openai, docintel, communication, rbac, budget
│   ├── env/                      # dev.bicepparam, test.bicepparam, prod.bicepparam
│   ├── placeholder/              # minimal API/site deployed before the real apps exist
│   └── scripts/                  # bootstrap.sh, generate-swa-config.sh (config.json + CSP), sql-*.sh, smoke-test.sh
└── .github/
    ├── workflows/                # ci.yml, cd.yml (build once), deploy.yml (reusable per env), codeql.yml
    └── dependabot.yml
```

## Local development quickstart

Prerequisites: Python 3.12, Node 22+ (`test:lib-node` uses `--experimental-strip-types`), and optionally Azure Functions Core Tools v4 and Azurite.

### Backend (no cloud needed)

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -c requirements.txt -e ".[dev]"
cp .env.example .env            # defaults: APP_ENV=local AUTH_MODE=dev DATABASE_URL=sqlite:///./cardsnap.db
                                # BLOB_BACKEND=local QUEUE_BACKEND=inline OCR_BACKEND=fake VISION_BACKEND=fake
                                # BILLING_BACKEND=fake EMAIL_BACKEND=console
alembic upgrade head
python scripts/seed_dev.py      # Demo Golf Club, owner@demo.test / staff@demo.test
uvicorn app.main:create_app --factory --reload --port 8000
# API docs: http://localhost:8000/api/v1/docs
```

Dev auth works by sending `X-Dev-User: owner@demo.test` (plus `X-Club-Id`). For example:

```bash
curl -H "X-Dev-User: owner@demo.test" http://localhost:8000/api/v1/me
```

To run the real Functions host locally, use Azurite plus `func start`: copy `local.settings.sample.json` to
`local.settings.json` (it already sets `QUEUE_BACKEND=azure`, `AzureWebJobsStorage=UseDevelopmentStorage=true` and the
queue names the triggers bind to), and start `azurite` first.

To use real AI services from a laptop, set `OCR_BACKEND=azure`, `VISION_BACKEND=azure_openai`, `DOCINTEL_ENDPOINT`,
`AZURE_OPENAI_ENDPOINT` and `AZURE_OPENAI_DEPLOYMENT`, then `az login`. DefaultAzureCredential is used, so your
user needs the *Cognitive Services User* and *Cognitive Services OpenAI User* roles.

### Frontend

```bash
cd frontend
npm ci               # or `npm install` until package-lock.json is committed (docs/REVIEW.md)
npm run dev          # http://localhost:5173 using public/config.json → apiBaseUrl http://localhost:8000, authMode dev
```

### Quality gates (same as CI)

```bash
# backend
ruff check . && ruff format --check . && mypy app function_app.py && \
python tools/run_domain_tests.py --fail-under 100 && \
pytest --cov=app --cov=function_app --cov-branch --cov-fail-under=100
# backend without third-party packages (stdlib only): static checks + domain/core suites with line coverage
python tools/check_static.py && python tools/run_domain_tests.py --extra tests/services/test_stdlib_core.py \
  tests/adapters/test_stdlib_adapters.py
# security modules (stdlib + PyJWT/cryptography/Pillow): JWT, JWKS, SSRF, crypto, images, redaction, 100% lines
python tools/run_security_tests.py --fail-under 100
# frontend
npm run lint && npm run typecheck && npm run check:locales && npm run test:lib-node && npm run test:coverage
# infra
az bicep build --file infra/main.bicep && az bicep lint --file infra/main.bicep
```

## Environments and deployment

- `dev` deploys automatically on each merge to `main`. `test` and `prod` are promoted through GitHub Environment
  approvals in the same `cd.yml` run, using the same artifacts (build once).
- Azure region is `swedencentral` (the Static Web App is in `westeurope`). Resource groups are `rg-cardsnap-{env}`.
- One-time manual setup: the Entra External ID tenant and app registrations, GitHub OIDC credentials, the SQL admin
  group, Stripe products (`backend/scripts/stripe_bootstrap.py`) and Key Vault secrets `STRIPE-SECRET-KEY` and
  `STRIPE-WEBHOOK-SECRET`. See ARCHITECTURE §8.

## Licence

Proprietary. © CardSnap Golf.
