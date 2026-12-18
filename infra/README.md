# CardSnap Golf: infrastructure and delivery

This folder holds the Azure infrastructure (Bicep) for one environment per resource group (`rg-cardsnap-{dev,test,prod}`).
The CI/CD pipelines that use it are in `.github/workflows/`. The design is described in
[ARCHITECTURE §8](../docs/ARCHITECTURE.md), [IMPLEMENTATION_PLAN §2.3–2.4](../docs/IMPLEMENTATION_PLAN.md) and the
[ADRs](../docs/adr/README.md).

```
infra/
├── main.bicep              # targetScope = resourceGroup; wires every module and the Function App settings
├── bicepconfig.json        # linter rules (errors)
├── modules/                # monitoring, storage, functionapp, staticwebapp, keyvault, sql, openai, docintel,
│                           #   communication, rbac, budget, network, privateendpoint, locks
├── env/                    # dev / test / prod .bicepparam (tenant-specific values come from env vars)
├── scripts/
│   ├── bootstrap.sh        # one-time: RGs, deploy identity + OIDC credentials, SQL admin group, GitHub vars
│   ├── install-sql-tools.sh# ODBC Driver 18 + go-sqlcmd on Ubuntu runners
│   ├── sql-run.sh          # run T-SQL with an Entra token (go-sqlcmd, falls back to pyodbc), with retries
│   ├── sql-grant-mi.sql    # idempotent: contained user for the Function MI + db_datareader/db_datawriter
│   ├── sql-grant-mi.sh     # wrapper: resolves the MI client id, runs sql-grant-mi.sql
│   ├── generate-swa-config.sh # writes the SPA runtime /config.json per environment (ADR-0012) and fills the CSP
│   └── smoke-test.sh       # post-deploy checks
└── placeholder/            # health-only API + static page, deployed until backend/ and frontend/ exist
```

## 1. What gets deployed

| Resource | Name (suffix = 5 chars of `uniqueString(rg id)`) | dev | test | prod |
|---|---|---|---|---|
| Log Analytics + App Insights (workspace-based) | `log-/appi-cardsnap-<env>-<suffix>` | 30 d, 1 GB/day cap | 30 d, 2 GB/day cap | 30 d |
| Action group + alerts (API 5xx > 2 %, poison queue, failed scans > 5 %, SQL CPU > 80 %) | `ag-…`, `alert-…` | ✓ | ✓ | ✓ |
| Storage (blobs `scans`, `templates`, `app-package`; queues `scan-jobs`, `webhook-jobs` + `-poison`) | `stcardsnap<env><suffix>` | LRS, Entra-only | LRS, Entra-only | ZRS, Entra-only |
| Function App, Flex Consumption FC1, Python 3.12, 2048 MB, system-assigned MI | `func-…` / `asp-…` | max 10 | max 40 | max 40, 1 always-ready HTTP |
| Static Web App (westeurope) | `swa-…` | Free | Free | Standard |
| Key Vault (RBAC, soft delete) | `kv-…` | 7 d | 7 d | 90 d + purge protection |
| Azure SQL (Entra-only) + `sqldb-cardsnap` GP_S_Gen5_2 serverless, min 0.5 vCore, auto-pause 60 min | `sql-…` | free offer, AutoPause | free offer, AutoPause | paid, Geo backups, auditing |
| Azure OpenAI + deployment `vision` (gpt-4.1-mini 2025-04-14, DataZoneStandard) | `oai-…` | 10K TPM | 30K TPM | 50K TPM |
| Document Intelligence | `di-…` | F0 | S0 | S0 |
| Communication Services + Email (Azure-managed domain) | `acs-…`, `ecs-…` | ✓ | ✓ | ✓ (+ optional custom domain) |
| Consumption budget (80 %/100 % actual, 100 % forecast) | `budget-…` | 30 | 50 | 150 |

**Function managed identity roles** (least privilege, ADR-0025): Storage Blob Data Contributor, Storage Blob Delegator
(user-delegation SAS), Storage Queue Data Contributor, Storage Queue Data Message Processor and Storage Table Data
Contributor (storage account), Cognitive Services User (Document
Intelligence), Cognitive Services OpenAI User (Azure OpenAI), Key Vault Secrets User and Communication and Email
Service Owner (ACS). SQL access (`db_datareader`, `db_datawriter`) is granted inside the database by CD.

**App settings**: every Azure-relevant variable from ARCHITECTURE §3 is set (see `baseAppSettings` in
`main.bicep`). `STRIPE_SECRET_KEY` and `STRIPE_WEBHOOK_SECRET` are Key Vault references. Tuning values (such as
`CONFIDENCE_*` and `QUALITY_*`) can be overridden with the `appSettingsOverrides` parameter or changed in the portal
without a deployment, but the next deployment resets them unless they're in the param file.

**Outputs** (used by `deploy.yml`): `functionAppName`, `functionAppId`, `functionAppHostname`,
`functionAppPrincipalId`, `apiBaseUrl`, `staticWebAppName`, `staticWebAppHostname`, `appBaseUrl`, `storageAccountName`,
`sqlServerName`, `sqlServerFqdn`, `sqlDatabaseName`, `keyVaultName`, `appInsightsConnectionString`, `openAiEndpoint`,
`docIntelEndpoint` and `budgetName`.

## 2. One-time setup

Do these steps once per tenant/subscription and environment, in order.

### 2.1 Entra External ID (CIAM) tenant and app registrations (ADR-0006)

This setup isn't managed by Bicep.

1. In the Entra admin center, create an **External ID tenant** (for example `cardsnapid`). Note the tenant id and
   subdomain.
2. Register the **API** app (`CardSnap API <env>`, or one shared app):
   - Under *Expose an API*, set the Application ID URI to `api://<api-client-id>` and add the scope
     `access_as_user` (admins and users can consent).
   - Set the manifest `accessTokenAcceptedVersion` (`requestedAccessTokenVersion`) to `2`.
3. Register the **SPA** app (`CardSnap Web <env>`):
   - Platform: *Single-page application*, with redirect URIs `https://<swa-hostname>/` (plus the custom domain in
     prod and `http://localhost:5173/` for dev).
   - Under *API permissions*, add `api://<api-client-id>/access_as_user` and grant admin consent.
4. Create a **sign-up and sign-in user flow** (email + password, and social providers if needed) and add the SPA
   app to it.
5. Set these values as GitHub Environment variables (§3):

   | Variable | Value |
   |---|---|
   | `AUTH_ISSUER` | `https://<tenant-id>.ciamlogin.com/<tenant-id>/v2.0` |
   | `AUTH_AUDIENCE` | API app client id |
   | `AUTH_JWKS_URL` | `https://<tenant-subdomain>.ciamlogin.com/<tenant-id>/discovery/v2.0/keys` |
   | `ENTRA_CLIENT_ID` | SPA app client id |
   | `ENTRA_AUTHORITY` | `https://<tenant-subdomain>.ciamlogin.com/<tenant-id>` |
   | `ENTRA_KNOWN_AUTHORITY` | `<tenant-subdomain>.ciamlogin.com` |
   | `ENTRA_API_SCOPE` | `api://<api-client-id>/access_as_user` |

The SWA hostname is only known after the first deployment. Add it to the SPA redirect URIs once dev is up.

### 2.2 Azure: resource groups, deploy identity, OIDC and SQL admin group

Run this as a subscription Owner who can also create app registrations and groups:

```bash
az login
az account set --subscription <subscription-id>
gh auth login        # optional: lets the script create the GitHub Environments and write their variables
bash infra/scripts/bootstrap.sh <github-owner>/<repo>          # or: ... <owner>/<repo> dev
```

For each environment, the script:

- Creates `rg-cardsnap-<env>` in `swedencentral`.
- Creates the app registration and service principal `gh-cardsnap-deploy-<env>`, with a **federated credential**:
  issuer `https://token.actions.githubusercontent.com`, subject `repo:<owner>/<repo>:environment:<env>` and audience
  `api://AzureADTokenExchange`. No client secret exists.
- Assigns **Contributor** and **User Access Administrator** on the resource group. User Access Administrator is
  needed because Bicep creates the Function MI role assignments. To harden this, you can replace it with *Role Based
  Access Control Administrator*, constrained to the 8 role definition ids in `modules/rbac.bicep`.
- Creates the Entra group `sg-cardsnap-sql-admins-<env>` with the deploy service principal as a member. Set
  `ALSO_ADD_USER_OBJECT_ID=<your object id>` to add yourself as well. This group is the SQL server's Entra admin,
  and CD runs Alembic with it (ADR-0017).
- Registers the resource providers.

To create the federated credential by hand instead (portal: *App registration → Certificates & secrets →
Federated credentials → GitHub Actions deploying Azure resources*), use entity type **Environment** with the
environment name `dev`, `test` or `prod`.

### 2.3 Stripe (ADR-0011, PRICING §5)

1. Create the Stripe account. Use test mode for dev and test, and live mode for prod.
2. Create the products and the 24 recurring prices plus 3 overage prices with lookup keys
   `cardsnap_{plan}_{interval}_{currency}` and `cardsnap_overage_{currency}`:

   ```bash
   cd backend && STRIPE_SECRET_KEY=sk_test_... python scripts/stripe_bootstrap.py   # idempotent
   ```

3. Configure the Customer Portal (plan switching between the 4 plans × 2 intervals, cancellation at period end,
   invoices and payment methods) and enable Stripe Tax.
4. Add a webhook endpoint `https://<api-host>/api/v1/billing/webhook` (API.md §10.4) for the events
   `checkout.session.completed`, `customer.subscription.created`, `customer.subscription.updated`,
   `customer.subscription.deleted`, `invoice.paid` and `invoice.payment_failed`. Copy its signing secret.

### 2.4 Key Vault secrets (after the first deployment of each environment)

Bicep never writes these secrets, so redeployments can't overwrite them. Create both secrets right after the first
deployment. Use empty values if the Stripe keys don't exist yet: the app answers `503 billing_not_configured` while
they're empty, whereas a missing secret leaves an unresolved reference in the app setting. Fill in the real values
later:

```bash
KV=$(az deployment group show -g rg-cardsnap-<env> -n <last deployment name> --query properties.outputs.keyVaultName.value -o tsv)
# or: KV=$(az keyvault list -g rg-cardsnap-<env> --query [0].name -o tsv)
az role assignment create --assignee "$(az ad signed-in-user show --query id -o tsv)" \
  --role "Key Vault Secrets Officer" --scope "$(az keyvault show -n "$KV" --query id -o tsv)"
az keyvault secret set --vault-name "$KV" --name STRIPE-SECRET-KEY     --value ""   # later: "sk_test_..." / "sk_live_..."
az keyvault secret set --vault-name "$KV" --name STRIPE-WEBHOOK-SECRET --value ""   # later: "whsec_..."
```

`WEBHOOK-SECRET-KEYS` (AES-256-GCM key ring for webhook signing secrets at rest, ADR-0025) is created by `deploy.yml`
on the first deployment (`k1:<random 32 bytes>`); the Function App refuses to start without it. To create it by hand
or to **rotate** the key: prepend a new key and keep the old one until every endpoint secret has been rotated
(`POST /webhooks/{id}/rotate-secret`), then drop the old key:

```bash
az keyvault secret set --vault-name "$KV" --name WEBHOOK-SECRET-KEYS --value "k2:$(openssl rand -base64 32),k1:<old key>"
```

Never delete a key that still seals secrets: those endpoints fail with "signing secret unavailable" until rotated.

App Service caches Key Vault references for up to 24 hours. After you change a secret, restart the Function App or
call `az rest --method post --url "<functionAppId>/config/configreferences/appsettings/refresh?api-version=2022-03-01"`.

### 2.5 Email (ADR-0021)

Dev and test send from the Azure-managed domain (`DoNotReply@<guid>.azurecomm.net`). For a prod custom domain:

1. Set the prod environment var `EMAIL_CUSTOM_DOMAIN=mail.example.com` and deploy. This creates the
   customer-managed domain.
2. In the portal, open *Email Communication Service → Provision domains*, add the shown TXT, SPF, DKIM and DKIM2
   records to DNS, and verify the domain.
3. Set `EMAIL_USE_CUSTOM_DOMAIN=true` and deploy again. This links the domain and switches `EMAIL_SENDER_ADDRESS`.

### 2.6 One-time clean-ups after the security hardening (ADR-0025)

- Bicep never removes role assignments. Delete the Function identity's former **Storage Blob Data Owner** assignment:
  `az role assignment delete --assignee <functionAppPrincipalId> --role "Storage Blob Data Owner" --scope <storage id>`.
  If the Functions host ever reports blob lease errors, deploy with `storageBlobDataOwnerFallback=true` (rbac module).
- Rotate webhook secrets created before ADR-0025 (they are still plaintext until rotated).
- Assign the Entra app role `CardSnap.PlatformAdmin` (API app registration → App roles) to platform operators, or
  list their object ids in `PLATFORM_ADMIN_SUBJECTS`.
- Resource locks (prod): to delete a locked resource, remove `lock-no-delete` deliberately first.

## 3. GitHub configuration

### 3.1 Environments and approvals

In *Settings → Environments*, create `dev`, `test` and `prod` (`bootstrap.sh` creates them when `gh` is logged in):

| Environment | Protection rules |
|---|---|
| `dev` | Deployment branches: `main` only. No reviewers: deploys automatically on every merge. |
| `test` | Deployment branches: `main`. **Required reviewers**: at least 1 (QA or ops). |
| `prod` | Deployment branches: `main`. **Required reviewers**: at least 1 (product owner + ops), with *Prevent self-review* on. Optional wait timer. |

The OIDC federated credentials of the deploy identity are scoped to `environment:<env>`, so only jobs running in a
protected environment can obtain Azure tokens. CI and CD declare `permissions: {}` at the top and grant each job the
minimum (`contents: read`, plus `id-token: write` for deployments and `security-events: write` for SARIF uploads).

`cd.yml` builds once and then calls `deploy.yml` for dev → test → prod in the same run, so test and prod deploy
exactly the artifacts that passed dev. When an older run is still waiting for approval after a newer one has
deployed, reject the older run. Each environment deploys serially (`concurrency: deploy-<env>`).

In *Settings → Branches*, protect `main`: require a PR, 1 review, and the status checks `Backend (Python 3.12)`,
`Frontend (Node 22)`, `Infra (Bicep + scripts)`, `Security scans`, `Docs links` and `Analyze (python)` / `Analyze
(javascript-typescript)`.

### 3.2 Environment variables

No GitHub **secrets** are needed: Azure access uses OIDC. Set these as **variables** on each environment:

| Variable | Required | Used by | Example / note |
|---|---|---|---|
| `AZURE_CLIENT_ID` | ✓ | azure/login | deploy app registration client id (bootstrap) |
| `AZURE_TENANT_ID` | ✓ | azure/login | Azure (workforce) tenant id |
| `AZURE_SUBSCRIPTION_ID` | ✓ | azure/login | |
| `AZURE_RESOURCE_GROUP` | ✓ | deploy | `rg-cardsnap-dev` |
| `SQL_ADMIN_GROUP_OBJECT_ID` | ✓ | Bicep | bootstrap output |
| `SQL_ADMIN_GROUP_NAME` | ✓ | Bicep | `sg-cardsnap-sql-admins-dev` |
| `AUTH_ISSUER` | ✓ | Bicep → app settings | §2.1 |
| `AUTH_AUDIENCE` | ✓ | Bicep → app settings | §2.1 |
| `AUTH_JWKS_URL` | ✓ | Bicep → app settings | §2.1 |
| `ENTRA_CLIENT_ID` | ✓ (prod enforced) | config.json | §2.1 |
| `ENTRA_AUTHORITY` | ✓ (prod enforced) | config.json | §2.1 |
| `ENTRA_KNOWN_AUTHORITY` | ✓ (prod enforced) | config.json | §2.1 |
| `ENTRA_API_SCOPE` | ✓ (prod enforced) | config.json | §2.1 |
| `ALERT_EMAILS` | recommended | budget + alerts | `ops@example.com,cto@example.com` |
| `API_BASE_URL` | optional | config.json, `PUBLIC_API_BASE_URL` | custom API domain; default `https://<func hostname>` |
| `APP_BASE_URL` | optional | `APP_BASE_URL`, CORS | custom web domain; default `https://<swa hostname>` |
| `CORS_EXTRA_ORIGINS` | optional | FastAPI + blob CORS | comma-separated extra origins |
| `APPINSIGHTS_CONNECTION_STRING` | optional | config.json | default: the environment's App Insights |
| `EMAIL_CUSTOM_DOMAIN`, `EMAIL_USE_CUSTOM_DOMAIN` | optional (prod) | Bicep | §2.5 |
| `ENABLE_PRIVATE_NETWORKING` | optional (recommended prod) | Bicep | `true` = VNet + private endpoints (ADR-0026); create `WEBHOOK-SECRET-KEYS` first |
| `ENABLE_DEFENDER` | optional | Bicep | Defender for Storage + SQL; default `true` in prod, `false` in dev/test |
| `PLATFORM_ADMIN_SUBJECTS` | optional | Bicep → app settings | comma-separated Entra object ids of platform admins |

### 3.3 Optional PR what-if

`ci.yml` can run `az deployment group what-if` against dev for PRs from branches in this repository (forks never
get credentials):

1. Create a GitHub Environment `dev-whatif` (no reviewers, any branch) with the same variables as `dev`.
2. Use a **separate** app registration for it, with a federated credential subject `repo:<owner>/<repo>:environment:dev-whatif`.
   Give it **Reader** on `rg-cardsnap-dev` plus a custom role allowing `Microsoft.Resources/deployments/validate/action`
   and `Microsoft.Resources/deployments/whatIf/action`. Don't reuse the dev deploy identity: PR code runs under it.
3. Set the repository variable `WHATIF_ENABLED=true`.

## 4. How a deployment works (`deploy.yml`)

1. `azure/login` uses OIDC with the environment's `AZURE_*` variables.
2. `az deployment group what-if` runs first and its output goes to the job summary. Then `az deployment group create
   -f infra/main.bicep -p infra/env/<env>.bicepparam` runs, and its outputs are captured.
3. Database (ADR-0017):
   1. A temporary firewall rule is added for the runner IP.
   2. `SELECT 1` runs with retries, because an auto-paused serverless DB needs about a minute to resume.
   3. `alembic upgrade head` runs from the deployed `backend.zip`, with its Linux `.python_packages`,
      `DATABASE_AUTH=entra_token` and the az CLI identity. That identity is a member of the SQL admin group.
   4. `sql-grant-mi.sh` runs (idempotent).
   5. The firewall rule is removed (`if: always()`).
4. `Azure/functions-action` deploys `backend.zip` with `sku: flexconsumption` and `remote-build: false`.
5. `generate-swa-config.sh` writes `config.json` and fills the CSP placeholders of `staticwebapp.config.json`
   (`<api-host>` from `apiBaseUrl`, `<blob-host>` from `storageBlobEndpoint`, `<auth-host>` from
   `ENTRA_KNOWN_AUTHORITY`, App Insights ingestion from the connection string); it fails if a placeholder remains. Then
   `Azure/static-web-apps-deploy` uploads the site with a token from `az staticwebapp secrets list`.
6. `smoke-test.sh` checks `GET /api/v1/health`, `/api/v1/health/ready` (with retries), `/config.json` on the SWA, and
   that `/api/v1/meta/plans` returns 5 plans.

Until `backend/function_app.py` and `frontend/package.json` exist, CD deploys the artifacts in `placeholder/` and
skips the migrations and the `/meta/plans` check (IMPLEMENTATION_PLAN §0).

### Managed identity database user

`sql-grant-mi.sql` creates the user from the MI's **client id** (`CREATE USER [func-…] WITH SID = <client id>, TYPE = E`).
The client id is read from ARM (`<site id>/providers/Microsoft.ManagedIdentity/identities/default`), so the SQL server
doesn't need Microsoft Graph permissions. If the client id can't be resolved, the script falls back to
`CREATE USER … FROM EXTERNAL PROVIDER`. That fallback needs the SQL server's system-assigned identity (created by
Bicep) to hold the Entra **Directory Readers** role.

### Running steps manually

```bash
az login
bash infra/scripts/install-sql-tools.sh                     # Ubuntu; elsewhere install go-sqlcmd or msodbcsql18 + pyodbc
export SQL_ADMIN_GROUP_OBJECT_ID=... SQL_ADMIN_GROUP_NAME=... AUTH_ISSUER=... AUTH_AUDIENCE=... AUTH_JWKS_URL=...
az deployment group what-if -g rg-cardsnap-dev -f infra/main.bicep -p infra/env/dev.bicepparam
bash infra/scripts/sql-grant-mi.sh <sql fqdn> sqldb-cardsnap <func name> <func resource id>
```

You need a firewall rule for your IP, and your user must be in the SQL admin group.

## 5. Cost notes (SPEC NFR-10, PRICING §2)

- **dev and test aim for ≈ €0 idle.** They use the SQL Database free offer (100,000 vCore-seconds and 32 GB per
  month per database, up to 10 per subscription). `freeLimitExhaustionBehavior=AutoPause` means the database pauses
  for the rest of the month instead of billing. Dev also uses Document Intelligence F0 (500 pages per month, and only
  one F0 per subscription and region, so test uses S0) and SWA Free. Flex Consumption scales to zero.
  Log Analytics has a daily cap.
- **prod baseline is about €40/month at under 20 clubs.** It's made up of SQL serverless (min 0.5 vCore,
  auto-pause 60 min), one always-ready Flex instance for the HTTP group (about €10), SWA Standard (about €9),
  ZRS storage, Log Analytics ingestion and Key Vault. Azure OpenAI and Document Intelligence are pay-per-use, about
  €0.006 per card.
- Budgets alert at 80% and 100% of actual spend and 100% of forecast spend, and the Owners of the resource group are
  always notified. The amounts are in the billing currency.
- Keep SQL warm during the day only if latency requires it: `sqlAutoPauseDelay=-1` disables auto-pause (costs at
  least 0.5 vCore × 24 h).
- **Security options (ADR-0025/0026).** `enablePrivateNetworking=true` adds 7 private endpoints (~€7/month each, about
  €50/month) plus 7 private DNS zones (~€0.45/month each) and a VNet (free); a NAT gateway for a static egress IP would
  add about €30/month. Defender for Storage is about $10/account/month plus $0.15/GB scanned on upload (capped by
  `defenderMalwareScanCapGb`); Defender for SQL about $15/server/month. SQL auditing to Log Analytics and the extra
  diagnostic settings add a few hundred MB of ingestion per month at today's volume. Azure Front Door Premium + WAF
  (optional upgrade for global rate limits and OWASP rules) starts at about €300/month.
- Watch `pipeline.step.duration_ms`, Azure OpenAI token usage and the poison-queue alert. Azure OpenAI capacity
  (DataZoneStandard quota) is the main scaling limit (IMPLEMENTATION_PLAN R4).

## 6. Decisions and deviations from the docs

| Topic | Choice | Reason |
|---|---|---|
| `FUNCTIONS_EXTENSION_VERSION=~4` (ARCHITECTURE §3) | not set | Flex Consumption rejects it (and `FUNCTIONS_WORKER_RUNTIME`). The runtime is set in `functionAppConfig.runtime` (python 3.12) and is always Functions v4. |
| Azure OpenAI prod capacity | 50K TPM | SPEC NFR-3 takes precedence over the ARCHITECTURE §8 table (100). |
| Node version in CI/CD | 22 | Node 20 is end-of-life. README allows "Node 20+". |
| Poison queue alert | log alert on the host's "moved to …-poison" trace | Azure Monitor has no per-queue length metric. Poison queues are pre-created so they're visible. |
| Extra env vars for Bicep params | `SQL_ADMIN_GROUP_*`, `AUTH_*`, `ALERT_EMAILS`, `API_BASE_URL`, `APP_BASE_URL`, `CORS_EXTRA_ORIGINS`, `EMAIL_*` | These keep tenant-specific ids out of the repo. They're read by `readEnvironmentVariable()` in the `.bicepparam` files. |
| Extra outputs | `functionAppId`, `functionAppPrincipalId`, `apiBaseUrl`, `appBaseUrl`, `storageBlobEndpoint`, `budgetName` | Needed by the MI grant, the smoke tests, the CSP and the environment URL. |
| Network exposure | public endpoints by default (Entra/SAS-only), `enablePrivateNetworking` for prod | Blob stays public for browser SAS uploads; SQL keeps a firewall-closed public endpoint for CD migrations (ADR-0026). |
| Storage versioning | on, previous versions deleted after 1 day | Protects against accidental overwrite/delete without keeping personal data (EXIF-stripped overwrite, retention) around. |
| Storage shared key | disabled in every environment | Nothing needs it (host, deployment storage and SAS use Entra). Use Storage Explorer with Entra sign-in. |
| SQL free offer | `useFreeLimit` only applied to `GP_S_*` SKUs ≤ 32 GB | The API rejects the flag on other SKUs, so a SKU change in a param file can't break the deployment. |
| Basic-auth publishing | FTP and SCM disabled on the Function App | CD deploys with the OIDC identity (`Azure/functions-action` + `az login`). |
| Queue trigger names | `%SCAN_QUEUE_NAME%` / `%WEBHOOK_QUEUE_NAME%` binding expressions | The trigger and the producer read the same app settings. |
| `backend/host.json` extension bundle | must include an `extensionBundle` in `backend/host.json` | Python queue triggers need the bundle `[4.*, 5.0.0)`, and the ARCHITECTURE §4 sample omits it. This is flagged for the backend team, and the placeholder host.json includes it. |
