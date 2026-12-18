# ADR-0004: Azure SQL serverless in Azure, SQLite locally, portable schema rules

- Status: Accepted
- Date: 2026-12-18

## Context

We need a relational store with low idle cost, and dev/test must be free where possible. Local development and CI must not need Docker or SQL Server.

## Decision

Azure SQL Database serverless `GP_S_Gen5_2` (min 0.5 vCore, auto-pause 60 min). Dev and test use `useFreeLimit=true` with `freeLimitExhaustionBehavior=AutoPause`. Local and tests use SQLite. Portability rules (DATA_MODEL §0): `native_enum=False`, `sa.Uuid`, `DateTime(timezone=True)`, `JSON` as text, **no cascades** (SQL Server multiple cascade paths), and **filtered unique indexes** for nullable unique columns. The driver is `pyodbc` with ODBC Driver 18 and an Entra token via `DefaultAzureCredential` (`DATABASE_AUTH=entra_token`). If ODBC 18 is unavailable on the Flex image, the fallback is `pymssql` with `azure-identity` token as password, which is verified in the P0 smoke test.

## Consequences

A Python-side UUID generator and JSON stored as text mean no JSON indexing (not needed). Auto-pause gives a cold DB about 1 minute to resume, which `/health/ready` and the FE retry banner cover.
