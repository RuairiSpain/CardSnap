# ADR-0014: Direct-to-blob uploads with short-lived user-delegation SAS

- Status: Accepted
- Date: 2026-12-18

## Context

Images are 0.5–3 MB, and proxying them through Functions wastes time and money and hits request size limits.

## Decision

`POST /uploads` creates an `upload_intents` row and returns a write-only (`cw`) user-delegation SAS for one blob path, valid 15 minutes and signed with the Function's managed identity (no account keys; `allowSharedKeyAccess=false` in test/prod). `POST /scans` verifies the intent, the club, existence and size. Reads use 15-minute read SAS issued after the tenant check. Locally, `BLOB_BACKEND=local` emulates this with HMAC-signed `/_local-blob` URLs.

## Consequences

There are no keys to rotate. The client needs blob CORS. Orphan uploads are cleaned up by `retention_sweep` after 24 h.
