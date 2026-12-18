## What and why

<!-- Summary of the change and the SPEC/API/ADR sections it implements. Link the issue. -->

## Type

- [ ] `feat` / `fix` / `refactor` / `chore` / `docs` (Conventional Commits)
- [ ] Contract change (API.md, DATA_MODEL.md, env vars, folder layout): ADR added and all three builders requested

## Definition of Done (IMPLEMENTATION_PLAN §4)

- [ ] Behaviour matches SPEC and API.md (or the docs are updated in this PR)
- [ ] CI green: lint, type check, tests with **100% coverage**, Bicep build/lint, CodeQL with no new high alerts
- [ ] New endpoints are in the API.md §14 inventory and covered by role-matrix and cross-tenant tests
- [ ] New UI strings exist in all 8 locale files; views are keyboard accessible
- [ ] DB changes have an Alembic migration (runs on SQLite, reviewed for mssql: filtered indexes, no cascades) and stay backward compatible with the previous app version
- [ ] Errors are logged with `request_id`/`club_id`; new pipeline steps emit a duration metric
- [ ] Tenant filter via repositories, no secrets in code, inputs validated
- [ ] Infra: new app settings are wired in `infra/main.bicep` and documented

## How it was tested

<!-- Commands run, screenshots for UI changes, what-if output for infra changes. -->
