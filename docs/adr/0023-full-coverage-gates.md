# ADR-0023: 100% coverage gates on backend and frontend

- Status: Accepted
- Date: 2026-12-18

## Context

Correctness of scoring and tenancy is critical, and parallel builders need fast feedback that nothing is untested.

## Decision

CI enforces 100% line and branch coverage (`pytest --cov-branch --cov-fail-under=100`, Vitest v8 thresholds 100 for lines, branches, functions and statements). `pragma: no cover` and `v8 ignore` are forbidden, except for the coverage config `exclude_also` patterns (`if TYPE_CHECKING:`, Protocol `...`, `@overload`). `scripts/`, `e2e/` and load tests are outside the coverage scope.

## Consequences

Writing tests takes more effort up front. Design pressure keeps UI logic in composables and stores, and keeps cloud SDK calls thin and mockable.
