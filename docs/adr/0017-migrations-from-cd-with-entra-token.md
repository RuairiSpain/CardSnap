# ADR-0017: Database migrations run from CD with an Entra token

- Status: Accepted
- Date: 2026-12-18

## Context

Alembic must run before new code serves traffic. The Function App shouldn't run DDL at startup, because concurrent instances would race.

## Decision

In each deploy job, CD adds a temporary SQL firewall rule for the runner IP, runs `alembic upgrade head` with `DATABASE_AUTH=entra_token` (the deploy SP is in the SQL admin Entra group), runs an idempotent `sqlcmd` script granting the Function MI `db_datareader` and `db_datawriter`, then removes the firewall rule (`if: always()`). Migrations must be backward compatible with the previous app version (expand/contract).

## Consequences

The runtime identity has no DDL rights. A failed migration stops the deploy before the app swap.
