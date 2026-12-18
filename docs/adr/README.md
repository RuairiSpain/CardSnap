# Architecture Decision Records

| ADR | Title |
|---|---|
| [0001](0001-record-architecture-decisions.md) | Record architecture decisions |
| [0002](0002-azure-functions-flex-single-app.md) | One Function App (Flex Consumption) hosting the FastAPI ASGI app, queue triggers and timers |
| [0003](0003-hexagonal-architecture-stdlib-domain.md) | Hexagonal architecture with a stdlib-only domain package |
| [0004](0004-azure-sql-serverless-and-sqlite.md) | Azure SQL serverless in Azure, SQLite locally, portable schema rules |
| [0005](0005-multi-tenancy-shared-schema.md) | Shared-schema multi-tenancy with `club_id` and the `X-Club-Id` header |
| [0006](0006-entra-external-id-and-dev-auth.md) | Microsoft Entra External ID for authentication, with a dev header mode |
| [0007](0007-hybrid-extraction-ocr-plus-vision-llm.md) | Hybrid extraction: Document Intelligence Read plus an Azure OpenAI vision model |
| [0008](0008-templates-normalized-coordinates-homography.md) | Templates use normalized coordinates on a de-skewed reference, with ORB/RANSAC alignment |
| [0009](0009-confidence-weighted-signals.md) | Confidence as a weighted combination of independent signals with caps |
| [0010](0010-usage-metering-and-overage-invoicing.md) | Usage metered per calendar month at registration; overage invoiced by our timer |
| [0011](0011-stripe-checkout-portal-lookup-keys.md) | Stripe Checkout and Customer Portal, with prices resolved by lookup key |
| [0012](0012-frontend-runtime-config.md) | The frontend is built once and configured at runtime with `/config.json` |
| [0013](0013-cors-instead-of-swa-linked-backend.md) | Call the Function App directly with CORS instead of a SWA linked backend |
| [0014](0014-direct-to-blob-upload-user-delegation-sas.md) | Direct-to-blob uploads with short-lived user-delegation SAS |
| [0015](0015-retention-sweep-and-lifecycle.md) | Scan image retention through a daily sweep, with a lifecycle safety net |
| [0016](0016-whs-rounding-and-nine-hole.md) | WHS rounding conventions and 9-hole handling |
| [0017](0017-migrations-from-cd-with-entra-token.md) | Database migrations run from CD with an Entra token |
| [0018](0018-auto-approved-status.md) | `auto_approved` is a distinct scan status |
| [0019](0019-outbound-webhooks.md) | Outbound webhooks signed with HMAC, delivered via a queue |
| [0020](0020-aoai-datazone-eu.md) | Azure OpenAI in swedencentral with DataZone (EU) deployment |
| [0021](0021-email-via-acs.md) | Transactional email through Azure Communication Services |
| [0022](0022-card-handicap-meaning.md) | How the handicap written on a card is interpreted |
| [0023](0023-full-coverage-gates.md) | 100% coverage gates on backend and frontend |
| [0024](0024-in-process-rate-limiting.md) | In-process rate limiting and body limits in the API |
| [0025](0025-security-hardening.md) | Security hardening from a STRIDE threat model |
| [0026](0026-private-networking-option.md) | Optional private networking (VNet, private endpoints) |
| [0027](0027-platform-dashboard-and-rollups.md) | Platform owner dashboard with daily rollups and a read-only support role |
| [0028](0028-club-feedback.md) | In-app club feedback (CSAT, NPS) with a platform triage inbox |
| [0029](0029-leaderboards-and-public-share.md) | Scratch/handicap leaderboards, scorecards and public share links |
