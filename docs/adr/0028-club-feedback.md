# ADR-0028: In-app club feedback (CSAT, NPS) with a platform triage inbox

- Status: Accepted
- Date: 2026-12-18

## Context

The owner wants to know how clubs feel about CardSnap and to collect bugs and feature requests where they happen,
without a third-party survey tool (cost, another processor of personal data, CSP changes).

## Decision

- A `feedback` table (tenant-scoped) with rating 1–5 (CSAT), optional NPS answer 0–10, category
  (`bug|feature_request|accuracy|billing|other`), a plain-text comment ≤ 2000 characters, and automatic context: route
  *name* (never a path with ids), app version, UI locale and the user id. No screenshots, no e-mail, no free-form
  metadata. Status workflow `new → triaged → planned → done | wont_fix` plus an internal `admin_note` that clubs never
  see.
- Validation and sanitising are stdlib domain rules (`app/domain/feedback.py`): NFC, control characters removed,
  blank-line runs collapsed, length checked after cleaning. HTML is not stripped but always escaped on output (Vue text
  interpolation, never `v-html`; CSV export prefixes formula-like cells).
- `POST /feedback` uses the per-user and per-club `FeedbackLimit`. Staff list their own submissions, club admins the
  club's. Platform staff read an inbox filtered by region/country/club/rating/category/status/date; only platform
  admins triage (`feedback.triaged` audit entry).
- A gentle prompt (frontend `src/lib/feedbackPrompt.ts`) appears after the user's 20th approved scan in the club and at
  most once per 60 days, using the server's last submission time and a per-device "last prompted" timestamp; it is
  dismissible and never blocks work.
- CSAT (mean and share of 4–5) and NPS (% promoters − % detractors) are aggregated in the dashboard rollup and shown
  on every drill level.

## Consequences

- Feedback rows hold a user id (and free text the user typed): any user data export or erasure procedure must include
  the `feedback` table.
- Prompt frequency is per device for "dismissed"; a user on two devices may see it twice within 60 days, which is
  acceptable for an optional prompt.
