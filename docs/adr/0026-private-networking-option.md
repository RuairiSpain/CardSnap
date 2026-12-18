# ADR-0026: Optional private networking

- Status: Accepted
- Date: 2026-12-18

## Context

All data services are reachable on public endpoints, protected by Entra ID only. Private endpoints remove that
exposure but cost money (~EUR 7/month each plus DNS zones) and complicate operations, which conflicts with the
low-cost goal for dev/test (SPEC NFR-10). Browsers upload to Blob Storage directly with SAS (ADR-0014), so the blob
endpoint must stay reachable from the internet in any case, and CD runs migrations from GitHub-hosted runners.

## Decision

`main.bicep` gets `enablePrivateNetworking` (default `false`; dev/test keep it off; recommended `true` for prod via the
GitHub Environment variable `ENABLE_PRIVATE_NETWORKING`). When enabled:

- a VNet with `snet-func` (delegated to `Microsoft.App/environments`, Flex Consumption VNet integration, default
  outbound access kept for Stripe/ACS/webhooks) and `snet-pe`;
- private endpoints + private DNS zones for Storage (blob, queue, table), SQL, Key Vault, Azure OpenAI and Document
  Intelligence (7 endpoints, ~EUR 50/month);
- Key Vault, Azure OpenAI and Document Intelligence: `publicNetworkAccess = Disabled`, network ACL default `Deny`;
- SQL: the "Allow Azure services" rule is removed; the public endpoint stays enabled but closed, so CD can add its
  temporary per-runner firewall rule for migrations;
- Storage: the account stays public for browser SAS traffic; the Function App uses the private endpoints.

## Consequences

- Create `WEBHOOK-SECRET-KEYS` (first deployment does it) **before** enabling the option: the CD runner cannot reach a
  private Key Vault.
- Fully private SQL needs a self-hosted runner in the VNet; fully private Storage needs uploads proxied by the API.
- A NAT gateway (~EUR 30/month) can replace default outbound access when a static egress IP is required.
