# ADR-0020: Azure OpenAI in swedencentral with DataZone (EU) deployment

- Status: Accepted
- Date: 2026-12-18

## Context

Scorecard images contain personal data (names, signatures). EU clubs expect EU processing.

## Decision

The Azure OpenAI account is in `swedencentral` with deployment SKU `DataZoneStandard`, so processing stays in the EU data zone. The model, version, SKU and capacity are Bicep params, and the deployment name is `AZURE_OPENAI_DEPLOYMENT` (default `vision`). Document Intelligence is in the same region.

## Consequences

DataZone has slightly lower quota than GlobalStandard, so capacity is monitored. Non-EU expansion would add a regional deployment and a per-club routing setting (future).
