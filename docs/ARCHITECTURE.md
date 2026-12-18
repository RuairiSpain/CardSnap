# CardSnap Golf: Architecture

## 1. Context

```mermaid
flowchart LR
  subgraph Client
    PWA[Vue 3 PWA<br/>Static Web App]
  end
  subgraph Azure["Azure (swedencentral; SWA in westeurope)"]
    FUNC[Function App - Flex Consumption<br/>FastAPI via AsgiFunctionApp<br/>+ process_scan / deliver_webhook queue triggers<br/>+ monthly_overage / retention_sweep timers]
    ST[(Storage<br/>blobs: scans, templates<br/>queues: scan-jobs, webhook-jobs)]
    SQL[(Azure SQL serverless)]
    DI[Document Intelligence<br/>prebuilt-read / prebuilt-layout]
    AOAI[Azure OpenAI<br/>vision deployment]
    KV[Key Vault]
    AI[App Insights + Log Analytics]
    ACS[Communication Services Email]
  end
  ENTRA[Entra External ID tenant]
  STRIPE[Stripe]
  CLUBSYS[Club systems<br/>webhook receivers]

  PWA -- MSAL login --> ENTRA
  PWA -- REST + Bearer JWT --> FUNC
  PWA -- PUT/GET via SAS --> ST
  FUNC -- JWKS --> ENTRA
  FUNC -- MI --> ST & SQL & DI & AOAI & KV & ACS
  FUNC -- secret key --> STRIPE
  STRIPE -- webhook --> FUNC
  FUNC -- HMAC webhooks --> CLUBSYS
  FUNC --> AI
```

## 2. Backend structure (hexagonal)

```
backend/
  function_app.py        # Azure Functions entry (v2 programming model)
  host.json
  local.settings.sample.json
  pyproject.toml          # deps (ranges), ruff, mypy, pytest, coverage config
  requirements.txt        # top-level runtime pins; CI uses it as constraints, CD compiles the hashed full lock
  alembic.ini
  alembic/env.py, alembic/versions/0001_initial.py
  app/
    main.py               # create_app() -> FastAPI
    worker.py             # handle_scan_job(msg: dict, container) / handle_webhook_job
    timers.py             # run_monthly_overage(now), run_retention_sweep(now)
    core/                 # config.py (Settings), container.py (DI), security.py (AuthContext, roles),
                          # errors.py (AppError + codes), audit.py, logging.py (OTel), clock.py, ssrf.py,
                          # rate_limit.py (token buckets), runtime_guard.py (no dev settings in Azure)
    domain/               # STDLIB ONLY: enums.py, whs.py, stableford.py, scoring.py, confidence.py, card.py,
                          # leaderboard.py, name_match.py, nicknames.py, template_geometry.py, pricing.py,
                          # usage.py, redaction.py (GDPR scrubbing), errors.py
    services/             # ports.py (Protocols) + use-case services (scan_service, pipeline, template_service,
                          # course_service, golfer_service, competition_service, leaderboard, billing_service,
                          # usage_service, invite_service, webhook_service, export_service, analytics_service,
                          # retention_service, auto_layout)
    adapters/             # blob_azure, blob_local, blob_memory, queue_azure, queue_inline, ocr_azure, ocr_fake,
                          # vision_azure_openai, vision_fake, aligner_opencv, billing_stripe, billing_fake,
                          # auth_entra, auth_dev, email_acs, email_console, http_webhook_sender
    api/                  # routers/*.py (one per API.md section), schemas/*.py (Pydantic), deps.py, errors.py
    db/                   # base.py (metadata naming convention), models.py, session.py, repositories/*.py
  scripts/                # seed_dev.py, evaluate.py (accuracy vs labelled fixtures), make_admin.py
  tests/                  # domain/ (stdlib, also run by tools/run_domain_tests.py), services/, adapters/, api/,
                          # fixtures/; conftest.py + stubs.py
  tools/                  # check_static.py, run_domain_tests.py (stdlib-only checks without pytest/ruff)
```

Dependency rule: `api → services → domain`, and `services → ports` (Protocols). Adapters implement ports and are wired
in `core/container.py` based on Settings. `domain` imports nothing outside the stdlib, which a test enforces by
parsing the AST of every module and checking against `sys.stdlib_module_names`.

### 2.1 Ports (`app/services/ports.py`)

```python
class BlobStore(Protocol):
    def create_upload_url(self, path: str, content_type: str, expires_in: timedelta) -> str: ...
    def create_read_url(self, path: str, expires_in: timedelta) -> str: ...
    def get_bytes(self, path: str) -> bytes: ...
    def put_bytes(self, path: str, data: bytes, content_type: str) -> None: ...
    def exists(self, path: str) -> tuple[bool, int]: ...          # (exists, size)
    def delete(self, path: str) -> None: ...                       # idempotent

class JobQueue(Protocol):
    def enqueue_scan(self, job: ScanJob) -> None: ...              # queue scan-jobs
    def enqueue_webhook(self, job: WebhookJob, delay: timedelta | None = None) -> None: ...  # webhook-jobs, visibility delay

class OcrEngine(Protocol):
    # source_path = blob path of the original upload; only the fakes use it (to find .ocr/.layout/.truth sidecars)
    def read(self, image: bytes, source_path: str | None = None) -> OcrResult: ...    # words: [OcrWord(text, polygon_norm, confidence)]
    def layout(self, image: bytes, source_path: str | None = None) -> LayoutResult: ... # tables: [Table(rows, cols, cells[r,c,text,box_norm])]

class VisionReader(Protocol):
    def read_card(self, image: bytes, template_summary: str, players_hint: int | None,
                  source_path: str | None = None) -> VisionResult | None: ...  # None = schema failure after retry

class ImageAligner(Protocol):
    def assess_quality(self, image: bytes) -> QualityReport: ...   # blur_score, glare_ratio, card_quad|None
    def deskew_card(self, image: bytes) -> DeskewResult | None: ...  # warped jpeg bytes, width, height; None = no card
    def align(self, photo: bytes, reference: bytes) -> Alignment | None: ...  # H (3x3, ref-norm -> photo-norm), inliers, aligned jpeg
    def phash(self, image: bytes) -> str: ...                      # 16 hex chars dHash
    def ink_ratio(self, image: bytes, polygon: list[tuple[float, float]]) -> float: ...

class Billing(Protocol):
    def create_checkout_session(self, *, club_id, customer_id, email, lookup_key, currency, success_url, cancel_url) -> str: ...
    def create_portal_session(self, *, customer_id, return_url) -> str: ...
    def parse_webhook(self, payload: bytes, signature: str) -> BillingEvent: ...
    def get_subscription(self, subscription_id: str) -> StripeSubscriptionInfo: ...  # re-fetch on every event
    def invoice_overage(self, *, customer_id, lookup_key, quantity, period, idempotency_key) -> str: ...

class Authenticator(Protocol):
    def authenticate(self, headers: Mapping[str, str]) -> Identity: ...  # raises AppError(unauthenticated|token_*)

class EmailSender(Protocol):
    def send(self, to: str, subject: str, html: str, text: str) -> None: ...

class WebhookSender(Protocol):
    def post(self, url: str, body: bytes, headers: dict[str, str], timeout_s: float) -> int: ...
```

The data classes (`ScanJob`, `OcrResult`, `VisionResult`, `QualityReport`, `Alignment`, `BillingEvent`, `Identity`, …)
are `@dataclass(frozen=True)` in `ports.py`.

## 3. Configuration (environment variables, `app/core/config.py`, pydantic-settings, no prefix)

| Variable | Default | Values / notes |
|---|---|---|
| `APP_ENV` | `local` | `local`, `ci`, `dev`, `test`, `prod` |
| `APP_VERSION` | `0.0.0` | set by CD |
| `APP_COMMIT` | `unknown` | optional, set by CD; returned by `/health` as `commit` |
| `LOG_LEVEL` | `INFO` | |
| `AUTH_MODE` | `entra` | `entra`, `dev`. `dev` is allowed only when APP_ENV ∈ {local, ci}; otherwise startup fails |
| `AUTH_ISSUER` | – | `https://<tenant-id>.ciamlogin.com/<tenant-id>/v2.0` |
| `AUTH_AUDIENCE` | – | API app registration client id (GUID) |
| `AUTH_JWKS_URL` | – | `https://<tenant-subdomain>.ciamlogin.com/<tenant-id>/discovery/v2.0/keys` |
| `AUTH_REQUIRED_SCOPE` | `access_as_user` | checked in the `scp` claim |
| `DATABASE_URL` | `sqlite:///./cardsnap.db` | Azure: `mssql+pyodbc://@<server>.database.windows.net:1433/<db>?driver=ODBC+Driver+18+for+SQL+Server&Encrypt=yes&TrustServerCertificate=no` |
| `DATABASE_AUTH` | `none` | `none` (sqlite or credentials in the URL), `entra_token` (DefaultAzureCredential token for `https://database.windows.net/.default`, injected via `attrs_before={1256: token_struct}`) |
| `DATABASE_ECHO` | `false` | |
| `BLOB_BACKEND` | `local` | `azure`, `local`, `memory` |
| `QUEUE_BACKEND` | `inline` | `azure`, `inline` (runs the job in a FastAPI background task / immediately in tests) |
| `OCR_BACKEND` | `fake` | `azure`, `fake` |
| `VISION_BACKEND` | `fake` | `azure_openai`, `fake` |
| `BILLING_BACKEND` | `fake` | `stripe`, `fake` |
| `EMAIL_BACKEND` | `console` | `acs`, `console` |
| `STORAGE_ACCOUNT_NAME` | – | used when `BLOB_BACKEND/QUEUE_BACKEND=azure` with managed identity |
| `STORAGE_CONNECTION_STRING` | – | optional (Azurite/local); overrides the account name |
| `BLOB_CONTAINER_SCANS` | `scans` | |
| `BLOB_CONTAINER_TEMPLATES` | `templates` | |
| `SCAN_QUEUE_NAME` | `scan-jobs` | the queue trigger binds `%SCAN_QUEUE_NAME%`, so producer and trigger always agree |
| `WEBHOOK_QUEUE_NAME` | `webhook-jobs` | trigger binds `%WEBHOOK_QUEUE_NAME%` |
| `LOCAL_BLOB_DIR` | `./.localblob` | for `BLOB_BACKEND=local` |
| `LOCAL_BLOB_SIGNING_KEY` | `dev-only-key` | HMAC for local SAS emulation |
| `PUBLIC_API_BASE_URL` | `http://localhost:8000` | used for local blob URLs |
| `APP_BASE_URL` | `http://localhost:5173` | frontend origin (invite links, Stripe redirects) |
| `CORS_ALLOWED_ORIGINS` | `http://localhost:5173` | comma-separated |
| `DOCINTEL_ENDPOINT` | – | `https://<name>.cognitiveservices.azure.com/` |
| `DOCINTEL_KEY` | – | optional; managed identity is preferred when empty |
| `DOCINTEL_READ_MODEL` | `prebuilt-read` | |
| `DOCINTEL_LAYOUT_MODEL` | `prebuilt-layout` | |
| `AZURE_OPENAI_ENDPOINT` | – | `https://<name>.openai.azure.com/` |
| `AZURE_OPENAI_DEPLOYMENT` | `vision` | deployment name (Bicep param) |
| `AZURE_OPENAI_API_VERSION` | `2024-10-21` | |
| `AZURE_OPENAI_API_KEY` | – | optional; managed identity is preferred |
| `AZURE_OPENAI_LOGPROBS` | `false` | request logprobs when the model supports them |
| `STRIPE_SECRET_KEY` | – | Key Vault reference in Azure |
| `STRIPE_WEBHOOK_SECRET` | – | Key Vault reference |
| `STRIPE_TAX_ENABLED` | `true` | `automatic_tax` on Checkout |
| `ACS_EMAIL_ENDPOINT` | – | `https://<acs>.communication.azure.com` |
| `EMAIL_SENDER_ADDRESS` | – | `DoNotReply@<domain>` |
| `CONFIDENCE_WEIGHTS` | – | JSON; overrides the defaults in SPEC §4.5 |
| `CONFIDENCE_GREEN_THRESHOLD` | `0.85` | |
| `CONFIDENCE_AMBER_THRESHOLD` | `0.60` | |
| `NAME_MATCH_AUTOLINK_THRESHOLD` | `0.92` | |
| `NAME_MATCH_AUTOLINK_MARGIN` | `0.05` | |
| `QUALITY_BLUR_REJECT` | `25` | |
| `QUALITY_BLUR_WARN` | `50` | |
| `QUALITY_GLARE_WARN` | `0.03` | |
| `QUALITY_GLARE_REJECT` | `0.15` | |
| `ALIGN_MIN_INLIERS` | `25` | |
| `ALIGN_WEAK_INLIERS` | `60` | |
| `DUPLICATE_HAMMING_MAX` | `6` | |
| `DUPLICATE_LOOKBACK_DAYS` | `30` | |
| `SCAN_MAX_ATTEMPTS` | `5` | must equal host.json `maxDequeueCount` |
| `SAS_UPLOAD_TTL_MINUTES` | `15` | |
| `SAS_READ_TTL_MINUTES` | `15` | |
| `RATE_LIMIT_ENABLED` | `true` | in-process token buckets (API.md §0.6, ADR-0024); `false` only for load tests |
| `APPLICATIONINSIGHTS_CONNECTION_STRING` | – | enables Azure Monitor OpenTelemetry |

Functions-runtime settings (Azure only): `AzureWebJobsStorage__accountName=<storage>` (identity-based with the
system-assigned identity; the queue triggers use `connection="AzureWebJobsStorage"`) and
`APPLICATIONINSIGHTS_CONNECTION_STRING`. On Flex Consumption `FUNCTIONS_EXTENSION_VERSION` and
`FUNCTIONS_WORKER_RUNTIME` must **not** be set: the runtime comes from `functionAppConfig.runtime` (python 3.12).
Locally, copy `local.settings.sample.json` (it sets `AzureWebJobsStorage=UseDevelopmentStorage=true` for Azurite and
the queue names) when running `func start`.

**Startup guard** (`core/runtime_guard.py`): when `APP_ENV` is `dev`, `test` or `prod`, building the runtime container
fails unless auth is Entra with issuer/audience/JWKS set, the database is not SQLite, blobs and queues are Azure,
`APP_BASE_URL` and every CORS origin are https (`http://localhost` only in dev) and, in prod, OCR/vision/billing/email
use the real adapters. Alembic and `scripts/make_admin.py` only need the database settings.

## 4. Function App (`backend/function_app.py`)

```python
import azure.functions as func
from app.main import create_app
from app.worker import handle_scan_job, handle_webhook_job
from app.timers import run_monthly_overage, run_platform_rollup, run_retention_sweep

app = func.AsgiFunctionApp(app=create_app(), http_auth_level=func.AuthLevel.ANONYMOUS)

@app.queue_trigger(arg_name="msg", queue_name="%SCAN_QUEUE_NAME%", connection="AzureWebJobsStorage")
def process_scan(msg: func.QueueMessage) -> None:
    handle_scan_job(msg.get_json(), dequeue_count=msg.dequeue_count)

@app.queue_trigger(arg_name="msg", queue_name="%WEBHOOK_QUEUE_NAME%", connection="AzureWebJobsStorage")
def deliver_webhook(msg: func.QueueMessage) -> None:
    handle_webhook_job(msg.get_json(), dequeue_count=msg.dequeue_count)

@app.timer_trigger(arg_name="timer", schedule="0 0 3 1 * *")      # 03:00 UTC on day 1
def monthly_overage(timer: func.TimerRequest) -> None:
    run_monthly_overage()

@app.timer_trigger(arg_name="timer", schedule="0 30 2 * * *")     # 02:30 UTC daily
def retention_sweep(timer: func.TimerRequest) -> None:
    run_retention_sweep()

@app.timer_trigger(arg_name="timer", schedule="0 15 1 * * *")     # 01:15 UTC daily (ADR-0027)
def platform_rollup(timer: func.TimerRequest) -> None:
    run_platform_rollup()   # (re)writes platform_daily_stats for the last 3 completed UTC days
```

All imports must come before `app = ...`, because the module-level name `app` shadows the `app` package after that
line.

`host.json`:
```json
{
  "version": "2.0",
  "extensions": {
    "http": {"routePrefix": ""},
    "queues": {"batchSize": 1, "newBatchThreshold": 0, "maxDequeueCount": 5, "visibilityTimeout": "00:00:30"}
  },
  "functionTimeout": "00:10:00",
  "logging": {"applicationInsights": {"samplingSettings": {"isEnabled": true, "excludedTypes": "Request"}}}
}
```
Since `routePrefix` is empty, FastAPI owns `/api/v1/...`. The worker functions are idempotent: if `scans.status` is
not in {`uploaded`, `processing`}, the message is acknowledged without doing anything.

Message schemas (JSON):
- `scan-jobs`: `{"scan_id": "uuid", "club_id": "uuid", "reason": "registered|reprocess|template_activated|metadata_changed", "enqueued_at": "iso"}`
- `webhook-jobs`: `{"delivery_id": "uuid", "club_id": "uuid"}`. Retries re-enqueue with `visibility_timeout` equal to
  the backoff.

## 5. Scan pipeline

### 5.1 Sequence

```mermaid
sequenceDiagram
  autonumber
  participant U as Staff (PWA)
  participant API as FastAPI (Function HTTP)
  participant B as Blob (scans)
  participant Q as Queue scan-jobs
  participant W as process_scan
  participant DI as Doc Intelligence
  participant OA as Azure OpenAI
  participant DB as Azure SQL

  U->>U: capture, resize ≤2000px, JPEG q0.85, blur/glare check
  U->>API: POST /uploads {purpose: scan}
  API->>DB: insert upload_intents
  API-->>U: upload_url (user-delegation SAS, write, 15 min)
  U->>B: PUT image (x-ms-blob-type: BlockBlob)
  U->>API: POST /scans {upload_id, course_id, competition_id, client_capture_id}
  API->>B: exists + size
  API->>DB: plan check (pricing.check_registration) + usage_events(+1) + scans(uploaded) [1 tx]
  API->>Q: enqueue {scan_id, club_id}
  API-->>U: 201 ScanSummary
  Q->>W: message
  W->>DB: status=processing, attempt_count++
  W->>B: get image
  W->>W: quality (blur, glare, card quad)
  alt severe quality failure
    W->>DB: status=rejected(quality_*), usage_events(-1 credit)
  else ok
    W->>DB: load course, tees, active template (or none)
    opt no active template
      W->>DI: prebuilt-layout (tables)
      W->>DB: insert draft template (auto_layout), warning template_draft_pending
    end
    W->>W: ORB+RANSAC align → H, aligned image; split grid → cell polygons
    par OCR and vision
      W->>DI: prebuilt-read(aligned) → words+polygons+confidence
      W->>OA: chat.completions(image, template summary, json_schema)
    end
    W->>W: merge, normalise, reconcile, confidence, name match, handicap, WHS/Stableford
    W->>W: signatures (ink ratio), dHash duplicate check
    W->>B: put {scan_id}.extraction.json
    W->>DB: scan_players, scan_cells, warnings, status=needs_review | auto_approved (+rounds)
  end
  U->>API: GET /scans/{id} (poll every 3 s while uploaded/processing)
  U->>API: PATCH cells / players …
  U->>API: POST /scans/{id}/approve
  API->>DB: rounds, aliases learned, cells_total/corrected, audit
  API->>Q: webhook-jobs (scan.approved)
```

The client polls `GET /scans/{id}`. No websockets are used in v1.

### 5.2 Failure handling
- Transient errors (HTTP 429/5xx from DI/AOAI, DB disconnects) raise. The message reappears after the visibility
  timeout, up to 5 dequeues. On `dequeue_count >= SCAN_MAX_ATTEMPTS` the worker catches the error and sets
  `failed` with `error_code`: `ocr_unavailable`, `vision_unavailable`, `alignment_error`, `internal_error` or
  `image_missing`. The poison queue `scan-jobs-poison` is monitored by an alert.
- Vision output that does not match the schema is retried once with `temperature=0`. If it still fails, the worker
  continues with OCR only (`vision_value=null`, so agreement is 0.5).

### 5.3 Vision reader contract (Azure OpenAI)

- Chat Completions with `response_format = {"type": "json_schema", "json_schema": {"name": "scorecard", "strict": true, "schema": <below>}}`.
- `temperature=0`, `max_tokens=2500`. The image is sent as base64 data URL with `detail: "high"`.
- The system prompt (in `adapters/vision_azure_openai.py`, versioned as `PROMPT_VERSION = "v1"`) says to transcribe
  exactly what is written, never compute or correct, return `""` for empty boxes, keep `NR`, `-` and `X` verbatim, and
  ignore circles and squares drawn around numbers.

```json
{
  "type": "object", "additionalProperties": false,
  "required": ["players", "marker_signature_present", "date", "competition_name"],
  "properties": {
    "date": {"type": ["string", "null"]},
    "competition_name": {"type": ["string", "null"]},
    "marker_signature_present": {"type": ["boolean", "null"]},
    "players": {"type": "array", "maxItems": 4, "items": {
      "type": "object", "additionalProperties": false,
      "required": ["position", "name", "handicap", "holes", "out", "in", "total", "points_out", "points_in", "points_total", "signature_present"],
      "properties": {
        "position": {"type": "integer"},
        "name": {"type": "string"},
        "handicap": {"type": ["string", "null"]},
        "holes": {"type": "array", "items": {"type": "object", "additionalProperties": false,
          "required": ["hole", "score", "points"],
          "properties": {"hole": {"type": "integer"}, "score": {"type": ["string", "null"]}, "points": {"type": ["string", "null"]}}}},
        "out": {"type": ["string", "null"]}, "in": {"type": ["string", "null"]}, "total": {"type": ["string", "null"]},
        "points_out": {"type": ["string", "null"]}, "points_in": {"type": ["string", "null"]}, "points_total": {"type": ["string", "null"]},
        "signature_present": {"type": ["boolean", "null"]}
      }}}
  }
}
```

The template summary sent to the model is plain text listing the grids, for example
`"Grid 1 (holes across): rows = hole numbers, par, SI, player 1 score, player 2 score…; columns = label, holes 1–9, OUT"`.

### 5.4 Fakes (local and tests)
- `vision_fake` returns deterministic values derived from `sha256(image)` and the template (scores par−1..par+2), with
  names drawn from seeded golfers. A sidecar override is also supported: if blob `<image path>.truth.json` exists
  (same schema as §5.3), it is returned verbatim, so tests can script outcomes.
- `ocr_fake` works the same way via `<image path>.ocr.json` (`{"words":[{"text","polygon","confidence"}]}`). With no
  sidecar it returns no words.
- `aligner_opencv` is real in tests (OpenCV runs in CI) on fixture images. Unit tests of services use an
  `AlignerStub` defined in `tests/`.

## 6. Security

- **AuthN**: Entra External ID (CIAM) issues the tokens. The frontend uses MSAL (`@azure/msal-browser`) with redirect
  flow and requests scope `api://<api-client-id>/access_as_user`. The backend validates the RS256 signature with the
  JWKS (cached 24 h, refetched on unknown `kid`), `iss == AUTH_ISSUER`, `aud == AUTH_AUDIENCE`, `exp`/`nbf` (60 s
  leeway) and that `scp` contains `AUTH_REQUIRED_SCOPE`. The identity is `oid`, and the email is taken from `email`,
  then `emails[0]`, then `preferred_username`.
- **AuthZ**: `require_role(min_role)` FastAPI dependency → `AuthContext(user, club_id, role, is_platform_admin)`.
  Missing `X-Club-Id` gives `400 club_header_required`. No membership gives `403 club_access_denied`, and a
  platform admin gets effective `owner` (audited once per request path per hour).
- **Tenant isolation**: `TenantRepository` filters on `club_id`, and every service receives the repository already
  bound to the club. Integration tests create two clubs and assert that every GET, PATCH and DELETE by id for the
  other club returns 404.
- **Blob access**: no public containers. User-delegation SAS is signed with the managed identity (the key is cached
  1 h). Upload SAS has permissions `cw` on the single blob path. Read SAS has `r` and is created only after the tenant
  check.
- **Secrets**: the Stripe keys are in Key Vault and referenced from app settings
  (`@Microsoft.KeyVault(SecretUri=...)`). There are no other secrets: Storage, SQL, DI, AOAI and ACS use managed
  identity.
- **Input hardening**: Pydantic `extra=forbid`, a 10 MB request body limit enforced on `Content-Length` and while
  streaming (`413 payload_too_large`), CSV import ≤ 2 MB, CSV exports neutralise formula prefixes (`=`, `+`, `-`, `@`,
  tab, CR; plain signed numbers stay numeric), and images decoded with OpenCV inside try/except, with dimension
  limits ≤ 8000 px.
- **Outbound webhooks (SSRF)**: https only, no credentials in the URL, every resolved address must be globally
  routable (private, loopback, link-local, CGNAT, reserved, multicast, NAT64/6to4/IPv4-mapped embeddings and Teredo
  are refused). The URL is checked on create/update and again at send time, and the sender connects to the **vetted
  IP** (Host header and TLS SNI keep the hostname), so DNS rebinding cannot redirect the request. Redirects are not
  followed, the timeout is 10 s and at most 64 KB of the response is read.
- **Rate limiting**: in-process token buckets per user/club/IP (API.md §0.6, ADR-0024), `429 rate_limited` with
  `Retry-After`. Limits are per instance; a global limit needs Front Door/APIM.
- **Stripe webhooks**: signature verified on the raw body (`Stripe-Signature`, 300 s tolerance); idempotency is
  insert-first on `stripe_events.id`, a concurrent duplicate gets `409` so Stripe retries it, and the event is marked
  processed in the same transaction as its effects.
- **GDPR erase**: the golfer row is anonymised (names, email, membership number, home club, HI), aliases and
  handicap history are deleted, card names are cleared from scan players, name cells and their corrections, the
  golfer is removed from other players' candidate lists, scan images are deleted, stored webhook payloads are
  scrubbed (`domain/redaction.py`) and the golfer's audit entries keep only the action (`data = {"redacted": true}`).
  Rounds stay (anonymised) for leaderboard consistency.
- **Headers**: the SWA `staticwebapp.config.json` sets HSTS, `Referrer-Policy: strict-origin-when-cross-origin`,
  `X-Frame-Options: DENY`, a camera-only `Permissions-Policy` and a CSP built from **placeholders filled at deploy**
  by `infra/scripts/generate-swa-config.sh` with the exact origins of the environment (no `*.azurewebsites.net` or
  `*.blob.core.windows.net` wildcards):
  `connect-src 'self' https://<api-host> https://<blob-host> https://<auth-host> [App Insights ingestion]`,
  `img-src 'self' blob: data: https://<blob-host> https://<api-host>`, `frame-src`/`form-action https://<auth-host>`,
  `frame-ancestors 'none'`, `object-src 'none'`. `<api-host>` is the Bicep output `apiBaseUrl` (Function App default
  hostname, which on new Flex apps is `<name>-<hash>.<region>-01.azurewebsites.net`, or the custom API domain),
  `<blob-host>` is `storageBlobEndpoint` (SAS PUT uploads and SAS image reads), `<auth-host>` is
  `ENTRA_KNOWN_AUTHORITY` (`<tenant>.ciamlogin.com` or a custom URL domain; `*.ciamlogin.com` if unset outside prod)
  and the ingestion origin comes from `IngestionEndpoint` of the App Insights connection string, when set. The script
  fails the deployment if a placeholder would remain.
- **CORS**: FastAPI `CORSMiddleware` with `CORS_ALLOWED_ORIGINS`, allowing the headers `Authorization`, `X-Club-Id`,
  `Content-Type`, `X-Request-Id`, `Idempotency-Key`, `X-Dev-User`, `X-Dev-Platform-Admin` and `x-ms-blob-type` (local
  blob emulation), and exposing `X-Request-Id`, `Content-Disposition` and `Retry-After`. CORS wraps the body-limit
  middleware, so 413/429 responses stay readable by the browser. Platform CORS on the Function App is left **empty**
  (ADR-0013). Blob service CORS allows `GET`, `HEAD`, `PUT` and `OPTIONS` with the headers `content-type` and `x-ms-*`
  from the SWA origin, `APP_BASE_URL` and `CORS_EXTRA_ORIGINS` (plus `http://localhost:5173` in dev).
- **Network**: Storage, Key Vault, SQL, Azure OpenAI and Document Intelligence keep public endpoints because Flex
  Consumption runs without VNet integration here and browsers upload directly to Blob. Every one of them is
  Entra-only: storage `allowSharedKeyAccess=false` in all environments, Cognitive Services `disableLocalAuth=true`,
  SQL `azureADOnlyAuthentication=true` (firewall: Azure services + a temporary CD runner rule), Key Vault RBAC mode.
  The Function App has FTP/SCM basic-auth publishing disabled.
- **Supply chain**: Dependabot, CodeQL (python, javascript-typescript) and pinned `requirements.txt`.

## 7. Multi-tenancy

- Shared database and shared schema, with a `club_id` column on every tenant row (ADR-0005).
- Tenant resolution: `X-Club-Id` header → membership lookup (cached per request) → `AuthContext`.
- The worker gets `club_id` from the queue message and verifies that it equals `scans.club_id`.
- Blob paths are prefixed with `club_id`, and the SAS is scoped to one blob.
- Per-tenant limits come from the plan (pricing.py) plus the `monthly_card_cap`.
- Cross-tenant reads exist only for platform staff (ADR-0027): the dashboard aggregates with grouped SQL joined to
  `clubs` (scope = region → country list, country, or club id; never an unbounded `IN` of club ids), and the
  read-only competition drill-down builds services with the club from the URL path and a STAFF-level actor. Platform
  support (`users.is_platform_support`) can use only GET routes depending on `require_platform_staff`
  (`app/api/platform_deps.py`); `route_security.py` rejects any platform write without `require_platform`.
- Public routes are listed explicitly in `app/api/public_routes.py` (`PUBLIC_ROUTES`); the only tenant data exposed
  publicly is a published leaderboard behind a revocable 256-bit share token (ADR-0029).

### 7.1 Platform dashboard data flow (ADR-0027)

```
             nightly 01:15 UTC                        GET /admin/dashboard/...
scans ─┐   run_platform_rollup ─► platform_daily_stats ─┐
cells ─┼─► live_daily(day) (grouped SQL per club & day) ├─► daily(start,end,scope,by=day|club)
feedback┘                                               │      stored rows for days with a NULL-club marker
                                                        └───── + live_daily() for the other days (always today)
```
Pure KPI arithmetic (lifecycle, MRR, NPS, buckets, windows) lives in `app/domain/platform_metrics.py`; the region
mapping in `app/domain/regions.py`; both are stdlib-only and 100 % covered by `tools/run_domain_tests.py`.

## 8. Azure resources (Bicep)

```
infra/
  main.bicep                 # targetScope = 'resourceGroup'
  modules/
    monitoring.bicep         # Log Analytics (PerGB2018, 30d) + App Insights (workspace-based)
    storage.bicep            # StorageV2 Standard_LRS (ZRS in prod); containers scans, templates, app-package;
                             # queues scan-jobs, webhook-jobs; lifecycle rule delete scans/* > 400 days;
                             # blob CORS; allowSharedKeyAccess=false (all envs), minTLS 1.2
    functionapp.bicep        # Flex Consumption plan (FC1) + site (python 3.12, instanceMemoryMB 2048,
                             # maximumInstanceCount param), system-assigned MI, app settings, deployment storage
                             # (blob container app-package, MI auth)
    staticwebapp.bicep       # SWA Free (dev/test) / Standard (prod), location westeurope
    keyvault.bicep           # RBAC mode, soft delete, purge protection (prod)
    sql.bicep                # server (Entra-only auth, admin = group param), DB GP_S_Gen5_2 serverless,
                             # autoPauseDelay 60, minCapacity 0.5, useFreeLimit (dev/test) with
                             # freeLimitExhaustionBehavior AutoPause; firewall: AllowAllWindowsAzureIps
    openai.bicep             # kind OpenAI S0; deployment name/model/version/sku/capacity params
    docintel.bicep           # kind FormRecognizer, sku param (F0 dev, S0 test/prod)
    communication.bicep      # ACS + Email Service + Azure-managed domain
    rbac.bicep               # role assignments for the function MI
    budget.bicep             # Microsoft.Consumption/budgets (RG scope), 80%/100% actual, 100% forecast
  env/
    dev.bicepparam
    test.bicepparam
    prod.bicepparam
```

**main.bicep parameters**:

| Param | Type | Default |
|---|---|---|
| environmentName | string (`dev\|test\|prod`) | – |
| location | string | `swedencentral` |
| staticWebAppLocation | string | `westeurope` |
| namePrefix | string | `cardsnap` |
| openAiDeploymentName | string | `vision` |
| openAiModelName | string | `gpt-4.1-mini` |
| openAiModelVersion | string | `2025-04-14` |
| openAiSkuName | string | `DataZoneStandard` |
| openAiCapacity | int | 30 (dev 10, prod 50 per SPEC NFR-3; in 1K TPM units) |
| docIntelSku | string | `S0` (dev param `F0`) |
| sqlUseFreeLimit | bool | `false` (dev/test `true`; only applied to `GP_S_*` serverless SKUs ≤ 32 GB) |
| sqlAdminGroupObjectId | string | – |
| sqlAdminGroupName | string | – |
| functionMaxInstances | int | 40 (dev 10) |
| corsAllowedOrigins | array | `[]` (the SWA hostname is added automatically) |
| appBaseUrl | string | `''` (defaults to `https://<swa default hostname>`) |
| authIssuer / authAudience / authJwksUrl | string | – |
| budgetAmount | int | 50 (dev 30, prod 150), EUR |
| budgetContactEmails | array | – |
| tags | object | `{app: 'cardsnap', env: environmentName}` |

**Naming**: `<abbr>-<namePrefix>-<env>-<suffix>`, where `suffix = substring(uniqueString(resourceGroup().id), 0, 5)`.
Examples: `func-cardsnap-prod-ab12c`, `sql-cardsnap-prod-ab12c`, `kv-cardsnap-prod-ab12c`,
`oai-cardsnap-prod-ab12c`, `di-cardsnap-prod-ab12c`, `swa-cardsnap-prod-ab12c`, `log-…`, `appi-…`, `acs-…`. The
storage account is `stcardsnap<env><suffix>` (no dashes, ≤ 24 chars). The database is `sqldb-cardsnap`.

**Outputs**: `functionAppName`, `functionAppId`, `functionAppHostname`, `functionAppPrincipalId`, `apiBaseUrl`,
`staticWebAppName`, `staticWebAppHostname`, `appBaseUrl`, `storageAccountName`, `storageBlobEndpoint`,
`sqlServerName`, `sqlServerFqdn`, `sqlDatabaseName`, `keyVaultName`, `appInsightsConnectionString`, `openAiEndpoint`,
`docIntelEndpoint` and `budgetName`. `deploy.yml` reads every one it needs from the deployment outputs.

**RBAC for the Function MI**:

| Role | Scope |
|---|---|
| Storage Blob Data Owner | storage account |
| Storage Queue Data Contributor | storage account |
| Storage Queue Data Message Processor | storage account |
| Storage Table Data Contributor | storage account |
| Cognitive Services User | Document Intelligence |
| Cognitive Services OpenAI User | Azure OpenAI |
| Key Vault Secrets User | Key Vault |
| Communication and Email Service Owner (or a custom send-only role) | ACS |

SQL access is granted by the CD script (`CREATE USER [<func name>] FROM EXTERNAL PROVIDER; ALTER ROLE db_datareader / db_datawriter ADD MEMBER`).

**App settings set by Bicep**: every Azure-relevant variable in §3, with `AUTH_MODE=entra`, `BLOB_BACKEND=azure`,
`QUEUE_BACKEND=azure`, `OCR_BACKEND=azure`, `VISION_BACKEND=azure_openai`, `BILLING_BACKEND=stripe`,
`EMAIL_BACKEND=acs`, `DATABASE_AUTH=entra_token`, and the Key Vault references for `STRIPE_SECRET_KEY` and
`STRIPE_WEBHOOK_SECRET` (Key Vault secret names `STRIPE-SECRET-KEY` and `STRIPE-WEBHOOK-SECRET`, created empty by ops; the app returns
`503 billing_not_configured` when they are empty).

**Manual prerequisites** (documented in README):
1. Create the Entra External ID tenant and its two app registrations (SPA + API with scope `access_as_user`) and the
   user flow.
2. Create a GitHub OIDC federated credential per environment.
3. Create the SQL admin Entra group containing the deploy service principal.
4. Get the Stripe account and products/prices with the lookup keys from PRICING.md §5. The script
   `backend/scripts/stripe_bootstrap.py` creates them idempotently.

## 9. Frontend architecture

```
frontend/
  index.html, vite.config.ts, vitest.config.ts (or inside vite.config), tsconfig*.json, eslint.config.js, package.json
  public/config.json          # runtime config (local defaults); replaced per environment at deploy (ADR-0012)
  public/staticwebapp.config.json, public/icons/*
  src/
    main.ts, App.vue, config.ts (loadConfig(): fetch('/config.json'))
    api/        client.ts (fetch wrapper: base URL, bearer, X-Club-Id, error → ApiError{code,status,details}),
                types.ts (TS mirrors of API.md schemas and enums), endpoints/*.ts (one module per API section)
    auth/       msal.ts, devAuth.ts, index.ts (AuthProvider interface: login, logout, getToken, account)
    stores/     auth.ts, club.ts, scans.ts, validation.ts, courses.ts, templates.ts, golfers.ts,
                competitions.ts, billing.ts, offlineQueue.ts, ui.ts, feedback.ts, platformDashboard.ts
    router/     index.ts (routes per SPEC §6, guards: auth, club membership, role)
    views/      *View.vue (SPEC §6)
    components/ AppShell, NavBar, UsageMeter, StatusChip, BandIcon, ScanImageOverlay (konva),
                ScoreGrid, CellZoom, GolferPicker, TemplateCanvas (konva), GridRoleEditor, TeeTable,
                HolesTable, LeaderboardTable, HandicapChart (SVG, no chart lib), ConfirmDialog,
                KpiCard, TrendChart (SVG), RegionTable, ClubDrilldown, Breadcrumbs, DateRangeFilter,
                DashboardKpis, FeedbackDialog, FeedbackPrompt, FeedbackList, LeaderboardPanel,
                ScorecardGrid, ScorecardPanel, SharePanel, ...
    composables/ useCamera.ts, useImageQuality.ts, useKeyboardGrid.ts, usePolling.ts, useLocaleFormat.ts,
                useOnline.ts
    lib/        image.ts (resize/encode), quality.ts (laplacianVariance, glareRatio – pure functions),
                idb.ts (offline store), csv.ts, units.ts, handicap.ts (format +x.x),
                dashboard.ts (ranges, breadcrumbs, formula-safe CSV), trend.ts (SVG geometry), regions.ts,
                feedbackPrompt.ts (20 scans / 60 days rule), scorecard.ts, competitionFilters.ts, leaderboard.ts
    i18n/       index.ts, locales/{en,es,fr,de,it,pt,nl,sv}.json
  tests/        unit/** mirrors src/**, setup.ts (fake IndexedDB, mocked fetch, konva canvas mock)
```

**Runtime `config.json`**:
```json
{"apiBaseUrl": "http://localhost:8000", "authMode": "dev", "entraClientId": "", "entraAuthority": "",
 "entraKnownAuthority": "", "entraApiScope": "", "appInsightsConnectionString": "", "environment": "local"}
```
`authMode` is `entra` or `dev`.

The PWA uses `vite-plugin-pwa` (`registerType: 'autoUpdate'`), with a manifest named "CardSnap Golf", theme colour
`#1B5E20`, and icons at 192 and 512 px (plus maskable). The service worker precaches the app shell. API calls go
network-only, and `config.json` is network-first.

## 10. Observability

- Backend: `azure-monitor-opentelemetry` `configure_azure_monitor()` when the connection string is set. FastAPI is
  instrumented, and SQLAlchemy and httpx spans are recorded.
- Custom metrics: `scans.registered`, `scans.completed{status}`, `pipeline.step.duration_ms{step}` and
  `confidence.band.count{band}`.
- Log fields: `request_id`, `club_id`, `user_id` and `scan_id`.
- Alerts (Bicep, monitoring module): Function 5xx > 2% over 15 min, poison queue length > 0, failed scans > 5% per
  hour (log query), and SQL CPU > 80%.
- Frontend: `appInsightsConnectionString` is reserved for the App Insights JS SDK (page views and exceptions, no
  PII). The SDK is not wired in v1; when the key is set the CSP already allows its ingestion origin.
