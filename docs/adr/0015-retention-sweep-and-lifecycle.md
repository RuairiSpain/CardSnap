# ADR-0015: Scan image retention through a daily sweep, with a lifecycle safety net

- Status: Accepted
- Date: 2026-12-18

## Context

Retention is configurable per club (7–365 days). Blob lifecycle rules can't express per-tenant settings without tags on client-uploaded blobs.

## Decision

The daily `retention_sweep` timer deletes each scan's image and extraction JSON when `created_at < now − clubs.retention_days`, and sets `scans.image_deleted_at`. It also deletes blobs of upload intents unconsumed after 24 h. A storage lifecycle rule deletes anything in container `scans` older than 400 days as a safety net. Template reference images are retained.

## Consequences

The sweep must be idempotent and paginated (1,000 scans per batch). Changing retention applies on the next sweep.
