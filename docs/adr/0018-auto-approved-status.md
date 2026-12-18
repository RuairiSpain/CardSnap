# ADR-0018: `auto_approved` is a distinct scan status

- Status: Accepted
- Date: 2026-12-18

## Context

The product needs to tell apart cards approved by a person from cards approved by the system, for trust and accuracy reporting.

## Decision

`ScanStatus` = `uploaded, processing, needs_review, auto_approved, approved, rejected, failed`. `auto_approved` is terminal-equivalent to `approved` (rounds created, webhooks sent) and can be reopened like approved. Filters that mean "done" use both values.

## Consequences

The status set is slightly larger, but reporting is clear and the rules are explicit (SPEC FR-5.6).
