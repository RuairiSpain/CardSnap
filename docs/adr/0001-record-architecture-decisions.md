# ADR-0001: Record architecture decisions

- Status: Accepted
- Date: 2026-12-18

## Context

Three engineers build backend, frontend and infra in parallel from documents only. They need the reasons behind each decision so they don't relitigate it or drift from it.

## Decision

We use lightweight ADRs (this format) in `docs/adr/NNNN-kebab-title.md` with the statuses Proposed, Accepted and Superseded. Any decision that changes a contract (API, data model, env vars, folder layout) needs an ADR plus updates to the affected docs in the same PR.

## Consequences

There's a small overhead per decision. Newcomers can read the history, and superseded ADRs remain for context.
