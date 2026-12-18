# CardSnap Golf: Product & Functional Specification

Status: **Authoritative v1.0** (2026-12-18). Companion documents: [API.md](API.md) (REST contract),
[DATA_MODEL.md](DATA_MODEL.md) (tables), [ARCHITECTURE.md](ARCHITECTURE.md) (components and Azure),
[PRICING.md](PRICING.md) (plans), [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md) (delivery), [adr/](adr/) (decisions).

If two documents disagree, this order of precedence applies: **API.md > DATA_MODEL.md > SPEC.md > ARCHITECTURE.md > others**.
A builder who finds a conflict implements the higher-precedence version and opens a doc PR.

---

## 1. Product summary

CardSnap Golf is a multi-tenant SaaS for golf clubs. Staff photograph paper scorecards with a phone or tablet. The
system reads each card (1–4 players, 9 or 18 holes) and extracts the golfer names, handicaps and per-hole scores
(gross strokes and/or Stableford points). It scores each value's confidence, matches names to the club's golfer list
and computes WHS and Stableford results. Staff then validate and approve the card, and the system produces
competition leaderboards and golfer score histories.

Before a club scans played cards, staff photograph a **blank card** for each course. They mark up its layout (or
accept an automatic draft) so the system knows where every cell is, and they enter course data (holes, par, stroke
index, tees with ratings and yardages).

### 1.1 Personas

| Persona | Role (`role` enum) | Goals |
|---|---|---|
| Club owner / secretary | `owner` | Subscribe, pay, manage everything |
| Competition secretary / pro shop manager | `admin` | Set up courses, templates, competitions and staff; publish results |
| Pro shop / desk staff | `staff` | Capture cards quickly, fix flagged cells, approve |
| CardSnap operator | platform super-admin (`users.is_platform_admin`) | Support clubs, monitor accuracy, extend trials |

### 1.2 Load and scale targets

- A typical club processes **~400 cards/week** (about 1,733/month, with summer peaks around 2,600/month).
- Design target for v1: 500 clubs, 1M cards/year, peak 30 cards/minute per club after a shotgun competition.
- Per-card pipeline latency target: p50 ≤ 20 s and p95 ≤ 45 s from `POST /scans` to `needs_review`.

---

## 2. Scope

### 2.1 In scope (v1)

Core (requested):
1. Club sign-up with a trial, plus multi-club membership for users and a club picker.
2. Team management: email invites by token, and the roles owner, admin and staff.
3. Courses: holes (par, stroke index), multiple tees (name, colour, gender, ratings, per-hole length).
4. Scorecard templates: a web editor on a blank-card photo, versioned per course, plus a draft from auto-layout.
5. Scan capture (PWA camera) with client-side resize and blur/glare checks, and direct-to-blob upload.
6. A scan pipeline that runs quality checks, alignment, OCR plus a vision LLM, a merge, confidence scoring, name
   matching and WHS/Stableford computation.
7. A validation screen with coloured cell overlays, an editable grid, keyboard navigation, a zoomed crop, a golfer
   picker, reconciliation gating, and approval or rejection.
8. Golfers: a club-scoped list, aliases (some learned from corrections), handicap history, round history and a chart.
9. Competitions in stroke, Stableford and par/bogey formats with an allowance %, divisions by handicap range, a
   leaderboard with count-back, CSV export and printable results.
10. Billing: plans, Stripe Checkout and Customer Portal, usage metering, overage, and the trial hard-stop (HTTP 402).
11. i18n in en, es, fr, de, it, pt, nl and sv, with localized dates and numbers, yards/metres, and API error codes.
12. GDPR: export and erase a golfer, and configurable retention for scan images.

**Additional in-scope features** (decided here; each one is built in v1):

| # | Feature | Summary |
|---|---|---|
| X1 | **Signature presence check** | Template fields of type `signature` (marker, and players 1–4) are checked for ink density. Missing signatures raise warnings `marker_signature_missing` / `player_signature_missing`. Auto-approve is blocked when a signature is missing. |
| X2 | **Duplicate card detection** | A 64-bit dHash of the aligned card plus a SHA-256 of the upload, compared with the club's scans from the last 30 days. Hamming distance ≤ 6 or an equal SHA raises `duplicate_suspected` and sets `duplicate_of_scan_id`. |
| X3 | **Offline capture queue (PWA)** | Captured photos are stored in IndexedDB with a `client_capture_id` and uploaded when online. `POST /scans` is idempotent on `client_capture_id`. |
| X4 | **Audit log** | Every mutating action by a user or the system is written to `audit_log` and viewable by admins. |
| X5 | **Outbound webhooks** | Admin-configured HTTPS endpoints receive `scan.approved`, `scan.rejected` and `competition.published` events with HMAC-SHA256 signatures and retries (Pro and Premier plans). |
| X6 | **CSV exports to club systems** | Rounds CSV (date range) and competition results CSV, both in a stable column order. |
| X7 | **Accuracy dashboard** | Cell-level accuracy from staff corrections by band, cell kind, template version and week. Platform admins can export the anonymised evaluation dataset as JSONL. |
| X8 | **Golfer CSV import** | Bulk create or update golfers, including aliases. |
| X9 | **Reopen approved scan** | Return an approved scan to `needs_review` when its competition is not yet published. Its rounds are removed and recreated on re-approval. |
| X10 | **Handicap mismatch warning** | Raised when the card's handicap disagrees with the value computed from the golfer record. |
| X11 | **Monthly card cap** | An optional per-club safety cap on billable cards, enforced alongside the platform overage cap (3× included). |
| X12 | **Dashboard** | Usage meter, queue counts by status, recent scans and open competitions. |

### 2.2 Out of scope (v1)

- Submitting scores to national handicap systems (England Golf, RFEG, etc.). The webhook and CSV features support
  integration only.
- Computing a Handicap Index from score history (we store differentials, but the official HI comes from the authority).
- Match play draws, team formats (fourball better-ball, Texas scramble), and Greensomes/foursomes allowances.
  Allowance % is configurable, but team scoring is not implemented.
- Native mobile apps (the PWA covers this), SSO for clubs (Entra External ID local accounts plus Google/Microsoft
  social sign-in only), and live scoring.

---

## 3. Functional requirements

Requirement IDs (`FR-x.y`) are referenced by tests and the implementation plan.

### 3.1 Accounts, clubs, tenancy

- FR-1.1 Users authenticate with Microsoft Entra External ID (email + password or social). The API validates JWTs
  (see ARCHITECTURE §6). The first API call creates the `users` row (just-in-time provisioning).
- FR-1.2 Any authenticated user can create a club (`POST /clubs`). The creator becomes `owner`, and the club gets a
  `trial` subscription: 10 cards, valid 1 calendar month, 2 members (product owner decision, PRICING.md §1.1).
- FR-1.3 A user can belong to many clubs. Every tenant-scoped request carries the `X-Club-Id` header. The server
  checks the membership and resolves the role. Platform admins can access any club with effective role `owner`,
  and every such access is audited with `platform_admin_access`.
- FR-1.4 Role permissions (cumulative: owner ⊇ admin ⊇ staff):
  - **staff**: capture/register scans, view and validate scans, approve/reject, create golfers, view courses,
    competitions and leaderboards, view the dashboard and usage.
  - **admin**: everything staff can do, plus courses, tees, templates, competitions (create/edit/close/publish),
    golfer edit/import/erase/export, team (invite staff/admin, change roles except owner), settings, webhooks, exports,
    accuracy dashboard and audit log.
  - **owner**: everything, plus billing (checkout, portal) and granting/revoking `owner`. A club must keep ≥ 1 owner.
- FR-1.5 Invites: an admin invites by email with a role. The server stores a SHA-256 hash of a 32-byte random token,
  and the invite expires after 7 days. An email is sent with the link `{APP_BASE_URL}/invite/{token}`. Accepting
  requires an authenticated user. The invite email does not need to match the user's email, but the invite is
  single-use. Invites count toward the plan's member limit while pending.

### 3.2 Courses and tees

- FR-2.1 A course has a `name`, `holes_count` (9 or 18) and default holes with `par` (3–6) and `stroke_index`. Stroke
  indexes are a permutation of 1..holes_count; for 9-hole courses played twice, use an 18-hole course.
- FR-2.2 A tee has `name`, `colour` (hex `#RRGGBB`), `gender` (`male|female|any`), `course_rating` (decimal 1 dp),
  `slope_rating` (55–155), optional `front9_course_rating`, `front9_slope_rating`, `back9_course_rating` and
  `back9_slope_rating`, a `length_unit` (`yards|metres`, defaulting to the club's units), and per-hole `length`, with
  optional per-hole `par_override` and `stroke_index_override` (for example, ladies' SI). The tee's `par` is the sum
  of the effective hole pars.
- FR-2.3 A tee cannot be deleted once rounds reference it (`409 tee_in_use`). Courses are archived, not deleted.

### 3.3 Templates (card layout)

- FR-3.1 Staff upload a blank card photo (`purpose=template_reference`). The server detects the card quadrilateral,
  warps it to a fronto-parallel **reference image** (longest side 2000 px), and stores it as
  `templates/{club_id}/{course_id}/{template_id}/reference.jpg`. All template coordinates are normalized 0..1 relative
  to this reference image (x to the right, y downward, origin top-left).
- FR-3.2 A template definition (JSON, `schema_version: 1`) contains **fields** and **grids**. The exact schema is in
  API.md §8.1.
  - Field types: `text`, `int`, `signature`, `date`. Field keys: `date`, `competition_name`, `marker_name`,
    `marker_signature`, `player_signature:<n>`, `player_name:<n>`, `hcp:<n>`, `custom:<slug>`.
  - A grid has a `box`, an `orientation` (`holes_across`: lines are rows and positions are columns, which is the
    default; `holes_down`: lines are columns and positions are rows), `row_dividers` and `col_dividers` (relative to the
    grid box, from 0 to 1, strictly increasing), and roles.
  - **Line roles** (rows in `holes_across`): `hole`, `par`, `si`, `yards:<tee_id|unassigned>`, `player_name:<n>`,
    `hcp:<n>`, `score:<n>`, `points:<n>`, `ignore`, where `<n>` is 1–4.
  - **Position roles** (columns in `holes_across`): `h1`..`h18`, `out`, `in`, `total`, `label`, `hcp`, `net`, `blank`.
  - Name and handicap resolution: player n's name comes from the `player_name:<n>` field or line. Otherwise it comes
    from the `label` position of line `score:<n>`. Handicap works the same way through `hcp:<n>` or the `hcp`
    position. In auto-layout, line `score:<n>` / position `label` holds the name.
  - A card may have several grids (for example, front nine and back nine printed separately). Each hole number may
    appear in at most one score cell per player across grids.
- FR-3.3 Templates are versioned per course with integer `version` starting at 1 and status `draft|active|archived`.
  Exactly one `active` template per course is allowed. Activating a draft archives the previous active version.
  Only drafts are editable, so to change an active template you clone it into a new draft.
- FR-3.4 **Auto-layout** builds a draft template from an image using Document Intelligence Layout tables. It runs
  explicitly (`POST /courses/{id}/templates/auto-layout`) or automatically when a scan arrives for a course with no
  active template. Heuristics: pick the largest table, detect the hole-number line (≥ 9 consecutive integers 1..18),
  and the par line (values 3–6 summing to 27–37 per nine). The SI line is a permutation, and lines whose label cell
  matches a known tee name or colour become `yards:<tee_id>`. Up to 4 subsequent mostly-empty or handwritten lines
  become `score:1..4`, and columns are labelled `Out`/`In`/`Total`/`Tot`/`Net`/`Hcp`. Unrecognised lines become
  `ignore`. The result is `source=auto_layout`, `status=draft`, and staff must confirm (activate) it.
- FR-3.5 The template editor validates the definition server-side (`422 template_definition_invalid` with `details.errors[]`).
  Boxes must lie within [0,1]. Every `score:<n>` line must have ≥ 9 hole positions. At most 4 players are allowed,
  and a hole number may not repeat for the same player.

### 3.4 Scan capture and upload

- FR-4.1 The capture screen uses the rear camera (`getUserMedia`) with a guide frame at card aspect 1.6:1 (adjustable),
  and falls back to `<input type=file accept="image/*" capture="environment">`.
- FR-4.2 Client pre-processing: the image is resized so its longest side is at most 2000 px and encoded as JPEG at
  quality 0.85. Two checks run:
  - Blur: the variance of the Laplacian on a grayscale copy downscaled to 512 px longest side. A value `< 60` shows a
    blur warning (the user can retake or continue).
  - Glare: a fraction of pixels with luminance ≥ 250 greater than `0.02` shows a glare warning.
- FR-4.3 Upload flow: `POST /uploads` (purpose `scan`) returns a write-only SAS URL valid for 15 minutes. The client
  does a `PUT` of the JPEG directly to Blob, then calls `POST /scans` with the `upload_id` and optional
  `course_id`, `tee_id`, `competition_id`, `played_on`, `score_mode` and `client_capture_id`.
- FR-4.4 Registration checks the plan (trial limit, subscription state, monthly cap), records usage (+1), creates the
  scan in `uploaded` status, and enqueues `{scan_id, club_id}` on `scan-jobs`. If the plan check fails, the response is
  402 and no scan is created.
- FR-4.5 Offline queue (X3): when offline, the capture is stored in IndexedDB (`cardsnap-offline` DB, store `captures`)
  with metadata. Captures are flushed in FIFO order on the `online` event and at app start. The queue view shows
  pending items with retry and delete actions.

### 3.5 Processing pipeline (worker `process_scan`)

Steps (ARCHITECTURE §5 has the sequence diagram):

1. Load the scan and set `processing`, with `processing_started_at` and `attempt_count += 1`.
2. **Quality**: blur (Laplacian variance at 1000 px longest side), glare ratio, and card quadrilateral detection.
   - Severe failures reject the scan with `rejected_reason` and credit usage (−1): `quality_blur` (blur < 25),
     `quality_glare` (glare ratio > 0.15), and `quality_no_card` (no quadrilateral and alignment failed).
   - Moderate issues add warnings instead: `blur_moderate` (blur 25–50) and `glare_moderate` (0.03–0.15).
3. **Template resolution**: if `course_id` is set and the course has an active template, use it. If the course has
   none, run auto-layout on this image, create a draft template, and add warning `template_draft_pending`. If there is
   no course, try to match all active club templates by ORB alignment (best inlier count ≥ 40), otherwise add
   warning `course_unknown` and continue vision-only (no cell polygons; cells have `polygon: null`).
4. **Alignment** (ImageAligner): ORB (5000 features) between the photo and the template reference, ratio test 0.75,
   then RANSAC homography (reprojection threshold 5 px). It requires ≥ 25 inliers, with the warning `alignment_weak`
   below 60. The output is the 3×3 homography H mapping reference-normalized coordinates to photo-normalized
   coordinates, plus the warped (aligned) image.
5. **Cell crop**: domain `template_geometry` splits the grids into cells and maps the corners with H to photo polygons.
6. **OCR** (Document Intelligence Read) on the aligned image returns words with polygons and confidence. Words are
   assigned to cells by centre-point-in-box with IoU ≥ 0.3.
7. **Vision reader** (Azure OpenAI vision, structured JSON output, schema in ARCHITECTURE §5.3) receives the aligned
   image and a textual template summary, and returns values as strings.
8. **Merge**: per cell, `ocr_value` and `vision_value` are normalized (§4.6). If they are equal, the cell takes that
   value. Otherwise the candidate that maximizes plausibility, then row reconciliation, then OCR confidence wins;
   remaining ties go to the vision value.
9. **Score mode**: the scan's `score_mode` is used if given. Otherwise it is `gross` when any `score:<n>` line exists
   with values, else `stableford_points` when only `points:<n>` lines have values.
10. **Confidence** per cell (§4.5) and band.
11. **Name match** per player against the club golfers and aliases (§4.7) gives `golfer_candidates` (top 5). The best
    candidate is auto-linked if its score is ≥ 0.92 with a margin of ≥ 0.05 over the second, or exactly 1.0
    (alias or membership number).
12. **Handicap resolution** (§4.2) and **WHS/Stableford computation** (§4.1) give per-player totals, `reconciles` and
    warnings.
13. **Signatures** (X1), **duplicate check** (X2) and **extraction JSON** stored to blob
    `scans/{club_id}/{yyyy}/{mm}/{scan_id}.extraction.json`.
14. **Final status**: `auto_approved` if every auto-approve condition holds (FR-5.6). Otherwise `needs_review`.
    Unhandled exceptions set `failed` with `error_code` on the 5th dequeue; earlier attempts are retried.

### 3.6 Validation and approval

- FR-5.1 The validation screen (desktop ≥ 1024 px: photo left 55% and grid right 45%; tablet/phone: stacked with a
  toggle) draws each cell polygon with a fill colour by band: green `#2E7D32` at 25% alpha, amber `#F9A825` at 35%
  and red `#C62828` at 40%. Clicking a polygon focuses the grid cell, and vice versa.
- FR-5.2 Grid navigation: Tab/Shift-Tab moves along holes, Enter moves down to the next player at the same hole,
  arrow keys move in the grid, Esc restores the server value, and typing replaces. On focus, a zoomed crop of the cell
  (polygon bounding box + 30% padding, 3× zoom) is shown above the grid. Accepted inputs: integers 1–20, `NR`, `-`,
  `X`, or empty (pickup).
- FR-5.3 Edits are sent in batches (`PATCH /scans/{id}/cells`) when a cell loses focus, debounced 400 ms. The server
  returns the recomputed scan, and the client renders the server-computed totals. Each changed value logs one
  `corrections` row against the pipeline's original value.
- FR-5.4 Golfer picker per player: the top 5 candidates with scores, a search (`GET /golfers/match`), and "create
  golfer" inline. Linking is `PATCH /scans/{id}/players/{position}`.
- FR-5.5 **Approve** is enabled only when every player with `status=ok` is linked to a golfer and either `reconciles`
  is true or an override reason (≥ 3 chars) is given for that player. The course and tee must also be known. The
  server re-checks: `409 totals_not_reconciled`, `409 golfer_not_linked` and `409 course_required`/`tee_required`.
- FR-5.6 **Auto-approve** happens when all of these hold:
  - The club setting `auto_approve_enabled` is on.
  - Every score, points and total cell is green, and every name is green and auto-linked.
  - All players reconcile.
  - There are no warnings.
  - The template is `active` (not a draft), and the course and tee are known.
  - The competition (if any) is `open`.
- FR-5.7 Approval creates one `rounds` row per player with `status` `ok`, `no_return` or `disqualified` (the last two
  are stored with null totals where not computable). It also learns aliases (the normalized `name_text` differs from
  the golfer's names and aliases, giving `source=learned`), stores `cells_total`/`cells_corrected`, emits
  `scan.approved` webhooks and writes audit entries.
- FR-5.8 Reject: `POST /scans/{id}/reject` with reason `illegible|duplicate|not_a_scorecard|other`. Usage is credited
  only for pipeline quality rejections (`quality_*`). Manual rejections still count as billable cards.
- FR-5.9 Reopen (X9): approved or auto_approved scans whose competition is not `published` return to `needs_review`,
  and their rounds are deleted.

### 3.7 Golfers

- FR-6.1 Fields: `display_name` (required), `first_name`, `last_name`, `membership_number` (unique per club when set),
  `gender` (`male|female|unspecified`), `handicap_index` (−10.0..54.0; negative means a plus handicap, shown as `+x.x`),
  `home_club_name`, `email`, `active`.
- FR-6.2 Aliases (manual, learned or import). The handicap history (`effective_date`, `handicap_index`, `source`) and
  the current HI equal the latest history entry with `effective_date` ≤ today.
- FR-6.3 Detail shows round history (date, course, tee, gross, net, points, AGS, differential, competition) and a
  handicap chart (HI history line plus differential points).
- FR-6.4 GDPR export (`GET /golfers/{id}/export`) returns JSON with the golfer, aliases, history, rounds, and scan
  references (ids and dates).
- FR-6.5 GDPR erase (`POST /golfers/{id}/erase`, admin):
  - Set `display_name="Erased golfer"` and clear first/last/membership/email/home club.
  - Delete aliases and handicap history.
  - Set `scan_players.name_text=NULL` for linked players, and delete scan images and extraction JSON of scans
    containing the golfer.
  - Keep rounds (anonymised) so leaderboards stay consistent, and set `erased_at`.
  - This is irreversible.

### 3.8 Competitions

- FR-7.1 Fields: `name`, `played_on`, `course_id`, `tee_ids[]` (≥ 1), `format` (`stroke|stableford|par_bogey`),
  `scoring_basis` (`net|gross`), `allowance_pct` (0–100, default from club setting `default_allowance_pct`, which
  defaults to 95), `holes` (9|18), `nine` (`front|back`, required when holes=9 on an 18-hole course), `pcc` (−1..3,
  default 0), `divisions[]` (`name`, `min_handicap_index`, `max_handicap_index`, inclusive, by HI at time of play),
  and `status` (`open|closed|published`).
- FR-7.2 The leaderboard is computed from approved rounds with `competition_id`, and is ranked like this:
  - **stroke net**: by net total ascending. A `no_return` round shows as NR at the bottom. Net = gross − playing
    handicap, and a pickup in stroke play means `no_return`.
  - **stroke gross**: by gross ascending.
  - **stableford**: by points descending (the gross basis uses 0 strokes).
  - **par_bogey**: per hole +1 if net < par, 0 if equal and −1 if greater (a pickup counts −1), by the sum descending.
  - Count-back is applied for ties (§4.4). If players are still tied after the last hole, they share the position,
    which is shown as `T3`.
- FR-7.3 CSV export (`GET /competitions/{id}/results.csv`, header row, UTF-8 with BOM, comma, column order fixed in
  API.md §10.6). The printable view is a print-CSS route `/c/:clubId/competitions/:id/print`.
- FR-7.4 Publish freezes results. Scans can no longer be reopened, `competition.published` is emitted, and the
  status is `published`. Closed competitions reject new scans (`409 competition_closed`), but existing
  `needs_review` scans can still be approved.

### 3.9 Billing and usage

- FR-8.1 Plans, limits and prices are in PRICING.md and are implemented in `backend/app/domain/pricing.py`
  (single source; `GET /meta/plans` exposes them).
- FR-8.2 Usage is metered per club per **calendar month (UTC)** on scan registration: `usage_events` +1, with the key
  `period = YYYY-MM` of `registered_at`. A pipeline quality rejection inserts a −1 credit in the same period as the
  original.
- FR-8.3 Trial:
  - Hard stop at 10 counted cards → `402 trial_limit_reached`.
  - After 1 calendar month (`trial_ends_at` = creation + 1 month, clamped to the month's last day) → `402 trial_expired`.
  - In both cases `details` carries `{plan_code, included_cards, used_cards, upgrade_url}`.
- FR-8.4 Paid plans allow overage at the plan's overage price, up to the lower of the club's `monthly_card_cap` (if
  set) and 3× included. Beyond that the response is `402 monthly_cap_reached`. Subscriptions in status `canceled`,
  `unpaid` or `incomplete_expired` return `402 subscription_inactive` on registration. Reads remain allowed.
- FR-8.5 Overage is invoiced on the 1st of each month for the previous month by the `monthly_overage` timer, using a
  Stripe invoice item and an immediately finalised invoice (ADR-0010).
- FR-8.6 Upgrades and downgrades happen in the Stripe Customer Portal or Checkout. Plan changes apply immediately,
  with no proration (`proration_behavior=none`). The included allowance for the current calendar month is that of the
  plan active at registration time of each card (pricing.py `is_overage`).

### 3.10 Settings (club)

`name`, `country` (ISO 3166-1 alpha-2), `timezone` (IANA), `default_locale` (enum Locale), `units` (`yards|metres`),
`currency` (`EUR|GBP|USD`, set at first checkout and immutable afterwards), `auto_approve_enabled` (default false),
`retention_days` (one of 7, 30, 60, 90, 180, 365; default 90), `default_allowance_pct` (default 95),
`card_handicap_meaning` (`playing_handicap|course_handicap|handicap_index`, default `playing_handicap`), and
`monthly_card_cap` (nullable int).

User settings: `locale` (overrides the club default in the UI).

### 3.11 Retention and GDPR

- Scan images and extraction JSON are deleted after `retention_days` by the daily `retention_sweep` timer, which sets
  `scans.image_deleted_at`. A Blob lifecycle rule deletes anything in `scans` older than 400 days as a safety net.
  Data rows (scans, cells, rounds) persist.
- Unconsumed uploads are deleted after 24 h.
- Template reference images are kept (no personal data).
- The privacy notice states the processing purposes, and Azure OpenAI is deployed as DataZone EU (ADR-0020).

### 3.12 Platform owner dashboard (ADR-0027)

For the SaaS owner and his staff. Two server-side platform roles: **platform admin** (`users.is_platform_admin`, read
+ write) and **platform support** (`users.is_platform_support`, read-only). Neither can be granted from the client.

- FR-12.1 Global KPIs for a date range (default 30 days): clubs (total/active/trial/paid/churned/new), staff users,
  cards scanned (today, 7 d, 30 d, month to date, 12 months, in range), scans by status, auto-approve rate, average
  extraction confidence, correction rate, MRR/ARR per currency and plan (plus an indicative EUR total), trial → paid
  conversion, AI cost estimate (€0.006/card) vs revenue (gross margin), CSAT, NPS and open feedback.
- FR-12.2 Time series per day/week/month of cards scanned, approvals and new clubs; plan mix; top 10 clubs by cards.
- FR-12.3 Drill-down Global → Region (UK & Ireland, Europe, North America, Latin America, Asia-Pacific, Middle East &
  Africa, Other) → Country (ISO-2; a country can also be entered directly) → Club (profile, plan, usage vs included
  cards, scans trend, accuracy, members, golfers, competitions, latest feedback, last activity). Breadcrumbs, a date
  range filter and CSV export of every table (formula-safe).
- FR-12.4 Club → Competitions → Leaderboard → Scorecard is available to platform staff read-only under `/admin/...`;
  every club-level read is audited.
- FR-12.5 Performance: completed days come from a nightly rollup (`platform_daily_stats`); today is computed live with
  grouped SQL, so the numbers are always complete.

### 3.13 Club feedback and satisfaction (ADR-0028)

- FR-13.1 A "Feedback" button in the app shell opens an accessible modal (focus trap, Esc, labelled controls):
  1–5 star satisfaction (required), optional 0–10 "how likely to recommend", category (bug, feature request,
  accuracy, billing, other) and a comment up to 2000 characters. The current route name, app version, UI language and
  the user id are attached automatically — no screenshot and no other personal data.
- FR-13.2 A gentle prompt appears after the user's 20th approved scan in the club and at most once per 60 days per
  user (based on the last submission on the server and the last prompt on the device); it can be dismissed.
- FR-13.3 Staff see their own submissions; club admins see the club's. Submissions are rate limited per user and club.
- FR-13.4 Platform staff get an inbox filtered by region, country, club, rating, category, status and date range;
  platform admins triage (status `new → triaged → planned → done | wont_fix`, internal note). Every submission and
  triage is audited. CSAT/NPS aggregates appear at every dashboard drill level.
- FR-13.5 Comments are plain text and always rendered escaped (never `v-html`), also in CSV exports.

### 3.14 Competition leaderboards and scorecards (ADR-0029)

- FR-14.1 Every competition has a **Scratch** (gross) and a **Handicap** (net) leaderboard. Stableford: gross points vs
  net points; medal: gross vs net strokes; par/bogey likewise. The default tab follows the competition's scoring basis.
- FR-14.2 Ties use the existing count-back (last 9/6/3/1, §4.4); only rows still equal after count-back show `T3`.
  NR/DQ rows are listed last. Cards in progress (competition open, fewer holes recorded than the competition's holes)
  show "thru N"; in stroke play the board then ranks live on score to par and in-progress cards are never separated by
  count-back: all entries on the same score as a card in progress share the place until that card is finished. Finished cards show "F". Division chips filter the board when divisions exist.
- FR-14.3 Competitions list: current / upcoming / previous (computed with the club's local date), season (year)
  filter and name search.
- FR-14.4 Clicking a golfer opens the scorecard: hole, par, stroke index, length for the tee played, gross, net,
  Stableford points (net and gross), strokes received as dots, OUT/IN/TOTAL, handicap index, course and playing
  handicap, positions on both boards, the scanned card image (while within retention) with a link to the overlay
  validation view, and a link to the golfer profile with score history.
- FR-14.5 Club admins can create revocable (optionally expiring) public links to a **published** leaderboard. The link
  is unguessable (256-bit), shown once, stored hashed, and exposes names and scores only. Public route:
  `/p/leaderboards/:token` (frontend) → `GET /api/v1/public/leaderboards/{token}` (API).

---

## 4. Domain rules (implemented in `backend/app/domain/`, stdlib only)

### 4.1 WHS and scoring

Definitions (all integer maths via `int`/`Decimal`/`Fraction`; no floats in domain results):

- `round_half_up(x)`: round to the nearest integer, with .5 **away from zero** (`+2.5 → 3`, `−2.5 → −3`), using `Decimal`
  (ADR-0016).
- **Course Handicap (18)**: `CH = round_half_up(HI × Slope / 113 + (CR − Par))`, where Par is the tee's 18-hole par.
- **Course Handicap (9-hole round)**: `CH9 = round_half_up((HI / 2) × Slope9 / 113 + (CR9 − Par9))`. Slope9 and CR9
  are the tee's `front9_*`/`back9_*` values. If they are missing, CR9 = CR/2 (1 dp, half-up) and Slope9 = Slope.
- **Playing Handicap**: `PH = round_half_up(CH × allowance_pct / 100)`. The allowance comes from the competition, or
  the club `default_allowance_pct` for non-competition rounds.
- **Strokes received** for a hole: let `n` be the holes played (9 or 18), and `rank` the 1-based rank of the hole's
  effective SI among holes played (for 18 holes, rank = SI).
  - `PH ≥ 0`: `base = PH // n`, `rem = PH % n`, `strokes = base + (1 if rank ≤ rem else 0)`.
  - `PH < 0` (plus): `p = −PH`, `base = p // n`, `rem = p % n`, `strokes = −(base + (1 if rank > n − rem else 0))`.
    A plus handicap therefore gives strokes back starting from the highest rank (SI 18) upward.
- **Pickup tokens**: an empty value, `NR`, `-` or `X` (case-insensitive, after trimming). Such a hole is
  `pickup=true` with gross `null`.
- **Net double bogey (NDB)** = `par + 2 + strokes`.
- **Adjusted gross score (AGS)** = Σ over holes of `min(gross, NDB)`, with a pickup counting as NDB. AGS is only
  computed if the golfer's HI is known. If it is not, `ags=null`. (When no HI exists, WHS uses par+5; we don't, since
  every golfer in a club list should have an HI, and we warn with `handicap_missing`.)
- **Stableford points** per hole = `max(0, 2 + par − (gross − strokes))`, with a pickup scoring 0.
- **Stableford-only cards** (`score_mode=stableford_points`): the written points p give the derived gross
  `par + 2 + strokes − p` for p > 0. For p = 0, the hole is a pickup.
- **Score differential** = `(113 / Slope) × (AGS − CR − PCC)`, rounded half-up to 1 dp. For 9-hole rounds, it uses
  Slope9/CR9 and AGS9 with PCC/2 and is stored with `holes_played=9`. No conversion to an 18-hole expected score
  (ADR-0016).
- **Net total** = gross total − PH (stroke play, only when no pickup). Otherwise the round is `no_return`.
- **Par/bogey** per hole: net = gross − strokes. The result is `+1` if net < par, `0` if equal and `−1` if greater or
  a pickup.

### 4.2 Handicap resolution per player (on scan)

1. If the golfer is linked and has an HI effective on `played_on`, use HI (`handicap_source=golfer_record`) and
   compute CH and PH. If the card shows a handicap and it differs from the value implied by
   `card_handicap_meaning` (PH, CH or HI), add warning `handicap_mismatch`.
2. Otherwise, use the card value as per `card_handicap_meaning`:
   - `handicap_index` gives HI, CH and PH.
   - `course_handicap` gives CH and PH (HI null).
   - `playing_handicap` gives PH (HI and CH null).
   - In all these cases `handicap_source=card`.
3. A staff edit through `PATCH .../players/{n}` with `handicap_index` sets `handicap_source=manual`.
4. If no handicap is known, PH is 0, and the warning is `handicap_missing` (blocks auto-approve, not manual approval).

### 4.3 Totals reconciliation (`scoring.py`)

For each player and each written total that is present (`out`, `in`, `total`, `points_total`, and also
`points_out`/`points_in` if mapped):

- `out` = Σ holes 1–9, and `in` = Σ holes 10–18. `total` = Σ of all holes played. If both `out` and `in` were written
  and `total` was too, `out + in` must also equal `total`.
- A segment that contains a pickup counts as `n/a` (not a mismatch).
- `reconciles = true` if no present segment mismatches. Issues are reported as `out_mismatch`, `in_mismatch`,
  `total_mismatch`, `points_total_mismatch`, `points_out_mismatch` and `points_in_mismatch`.
- If no totals are written, `reconciles = true` and the cell signal `reconciliation = 0.5`.

### 4.4 Count-back

The tie-break sequence is the last 9, 6, 3 and 1 holes by **card hole numbers**. For 18 holes these are holes 10–18,
13–18, 16–18 and 18, whatever the starting tee (shotgun). For 9-hole competitions they are the last 6, 3 and 1 holes
of the nine played (for the front nine: 4–9, 7–9 and 9; for the back nine: 13–18, 16–18 and 18).

Values compared at each step:
- **stroke net**: gross over those holes − PH × k / n (an exact `Fraction`), lower is better.
- **stroke gross**: gross over those holes.
- **stableford**: points over those holes, higher is better.
- **par_bogey**: result sum, higher is better.

If players are still tied after the last step, the result is a tie (shared position).

### 4.5 Confidence (`confidence.py`)

Signals per numeric cell (each 0..1 or `None` = unavailable):

| Signal key | Definition | Default weight |
|---|---|---|
| `agreement` | 1 if normalized OCR == vision; 0 if both present and different; 0.5 if only one present | 0.35 |
| `ocr_confidence` | min word confidence of the OCR words in the cell; None if no words | 0.20 |
| `model_logprob` | exp(sum of token logprobs of the value), if available | 0.10 |
| `reconciliation` | 1 if all segments containing the cell reconcile; 0 if a containing segment mismatches; 0.5 if no written total covers it | 0.15 |
| `stableford_agreement` | 1 if written points == computed points from gross; 0 if not; None if no points line or no handicap | 0.10 |
| `plausibility` | gross: 1 if 1 ≤ v ≤ par+5 or pickup token; 0.5 if par+6 ≤ v ≤ par+8; 0 otherwise. Points: 1 if 0 ≤ v ≤ 6, else 0. Totals: 1 if within [holes×1, holes×(par+8)] | 0.10 |

- `score = Σ(w_i × s_i) / Σ(w_i)` over the available signals (renormalised), rounded to 3 dp.
- Caps: if `plausibility == 0`, `score = min(score, 0.59)`. If `agreement == 0`, `score = min(score, 0.84)`.
- Bands: `green` if score ≥ `CONFIDENCE_GREEN_THRESHOLD` (0.85), `amber` if ≥ `CONFIDENCE_AMBER_THRESHOLD` (0.60),
  else `red`.
- The weights are configurable with `CONFIDENCE_WEIGHTS` (JSON object with the keys above), validated so they sum to
  > 0.
- A cell edited by staff gets `confidence=1.0`, `band=green` and `corrected=true`.
- Name cells: `confidence = best candidate match score`. The band is green if ≥ 0.92 and the margin is ≥ 0.05, amber if
  ≥ 0.75, else red. The handicap cell uses the numeric signals without `stableford_agreement`, with plausibility
  1 if −10 ≤ v ≤ 54.

### 4.6 Value normalisation

The rules are applied to both OCR and vision values:
- Trim, uppercase, and map `O→0`, `l/I→1`, `S→5` only when the whole token is otherwise digits.
- Strip `.` in integers, except in the `hcp` cell, which allows one decimal and a leading `+` meaning negative
  (internally `+2.3 → −2.3`).
- `—`, `–` and `_` map to `-`.
- Circled or squared marks are ignored by the model prompt.

### 4.7 Name matching (`name_match.py`)

- `normalize(s)`: NFKD, then drop combining marks (diacritic folding), lowercase, replace `[^a-z ]` with a space,
  collapse spaces, then apply the per-token nickname canonicalisation from `NICKNAMES` (for example
  bill/billy/will/willy → william, bob/rob/robbie → robert, jim/jimmy → james, mike → michael, tom → thomas,
  dave → david, steve → stephen, chris → christopher, pepe → jose, paco → francisco, nacho → ignacio,
  manu → manuel; ≥ 60 entries in `domain/nicknames.py`).
- The components are computed on the normalized strings:
  - `jw`: Jaro-Winkler (p = 0.1, max prefix 4).
  - `lev`: 1 − Levenshtein / max(len).
  - `ts`: `lev` of the space-joined sorted tokens.
- `score(a, b) = max(0.4·jw + 0.3·lev + 0.3·ts, initial_rule)`, where `initial_rule = 0.9` if the last tokens are
  equal and the first token of one is a single letter equal to the first letter of the other's first token
  ("J Smith" ~ "John Smith"), else 0.
- A golfer's match score is the max over its display name and aliases. An exact normalized alias, or a membership
  number equal to the digits in the name cell, scores 1.0.
- `match(name, golfers) → top 5` sorted by score desc, then display_name.

### 4.8 Template geometry (`template_geometry.py`)

- `Box(x, y, w, h)` normalized; `iou(a, b)`, `overlap(a, b)`, `contains_point`.
- `split_grid(grid) → list[Cell(line_role, position_role, box)]`.
- `apply_homography(H, (x, y))` with a 3×3 row-major matrix list and perspective divide; `box_to_polygon(H, box)`
  gives 4 points in the order TL, TR, BR, BL.
- `validate_definition(defn) → list[str]` gives the error codes used in `template_definition_invalid.details.errors`:
  `box_out_of_bounds`, `dividers_invalid`, `role_unknown`, `player_out_of_range`, `duplicate_hole`, `too_few_holes`,
  `roles_count_mismatch` and `fields_overlap`.

### 4.9 Pricing and usage (`pricing.py`, `usage.py`)

- `PLANS: dict[PlanCode, Plan]` holds `included_cards`, `max_members` (None = unlimited), `max_courses`,
  `overage_allowed`, `webhooks_enabled`, `trial_months`, and `prices[currency][interval]` in minor units.
- `check_registration(plan, subscription_status, used_cards, trial_started_at, now, monthly_card_cap) → Decision`
  (`allowed: bool`, `error_code: str|None`, `is_overage: bool`).
- `usage.period_of(dt) → "YYYY-MM"`, `usage.summarize(events, plan) → UsageSummary(used, included, overage, remaining)`.

---

## 5. Non-functional requirements

| ID | Area | Requirement |
|---|---|---|
| NFR-1 | Performance | API p95 < 300 ms for reads and < 800 ms for writes (excluding Function cold start). The pipeline meets §1.2. The validation screen becomes interactive in < 2 s on a 4G tablet. |
| NFR-2 | Availability | 99.5% monthly for the API (single region). Queue-based retries cover transient AI failures. |
| NFR-3 | Scalability | Flex Consumption max instance count 40 (prod). Each worker processes one scan at a time (`batchSize 1`, `newBatchThreshold 0`, per-instance concurrency 4). Azure OpenAI capacity is a parameter (default 50K TPM prod). |
| NFR-4 | Security | TLS everywhere. JWT validation (sig, iss, aud, exp, nbf). Tenant isolation is enforced in the repository layer, with tests proving a cross-tenant read gives 404. Managed identity for Storage, SQL, Document Intelligence, Azure OpenAI and Key Vault. Stripe secrets live in Key Vault. SAS tokens are user-delegation SAS, write-only for 15 min for uploads and read-only for 15 min for images. OWASP ASVS L1. |
| NFR-5 | Privacy | GDPR export/erase, retention, EU data residency (swedencentral; AOAI DataZone EU), minimised PII (no DOB, no addresses). |
| NFR-6 | Observability | OpenTelemetry to Application Insights. A `request_id` (from `x-request-id` or generated) appears in logs and error bodies. The pipeline step durations are custom metrics (`pipeline.step.duration_ms` with dimension `step`). Alerts fire on failed scans > 5% per hour. |
| NFR-7 | Quality | 100% line and branch coverage for backend (`app/`) and frontend (`src/`). ruff, mypy `--strict`, eslint and vue-tsc must have zero errors. |
| NFR-8 | Accessibility | WCAG 2.1 AA: keyboard operable, and colour bands are also distinguished by an icon/pattern (✓ ! ✕) for colour-blind users. |
| NFR-9 | i18n | All UI strings are in `frontend/src/i18n/locales/{en,es,fr,de,it,pt,nl,sv}.json`. The keys must equal en.json (enforced by a test). API errors are translated client-side via `errors.<code>`. Dates and numbers use `Intl`. |
| NFR-10 | Cost | Infra baseline ≤ €40/month in prod at < 20 clubs (PRICING.md). Dev and test use free tiers (SQL free offer, DI F0 in dev, SWA Free). |
| NFR-11 | Browser support | Latest 2 versions of Chrome, Edge, Safari (iOS 16+) and Firefox. |
| NFR-12 | Data | All timestamps are UTC (`DATETIMEOFFSET`). Money is integer minor units. HI, CR and differentials are `DECIMAL(4,1)`. |

---

## 6. UI screens (frontend)

All routes below are under `/c/:clubId/` unless marked *(global)*. Store-driven, and every string is localized.

| Route | View component | Role | Content |
|---|---|---|---|
| `/sign-in` *(global)* | `SignInView` | – | MSAL redirect login; in dev mode an email field |
| `/clubs` *(global)* | `ClubPickerView` | auth | Memberships list and "create club" |
| `/clubs/new` *(global)* | `ClubCreateView` | auth | Name, country, timezone, units, locale |
| `/invite/:token` *(global)* | `InviteAcceptView` | auth | Club name, role, accept |
| `/admin` *(global)* | `PlatformAdminView` | platform admin | Clubs, usage, trial extension, accuracy |
| `/admin/dashboard[/regions/:region\|/countries/:country\|/clubs/:clubId]` *(global)* | `PlatformDashboardView` | platform staff | §3.12 KPIs, trends, drill-down, CSV |
| `/admin/feedback` *(global)* | `FeedbackInboxView` | platform staff (triage: admin) | §3.13 inbox |
| `/admin/clubs/:clubId/competitions[/:competitionId[/entries/:roundId]]` *(global)* | `AdminClubCompetitionsView`, `AdminCompetitionView`, `ScorecardView` | platform staff | Read-only, audited drill-down |
| `/p/leaderboards/:token` *(global, public)* | `PublicLeaderboardView` | – | Shared published leaderboard (§3.14) |
| `dashboard` | `DashboardView` | staff | Usage meter (used/included/overage), counts per status, recent scans, open competitions |
| `capture` | `CaptureView` | staff | Camera, guide frame, quality warnings, competition/course/tee pickers, offline queue badge |
| `scans` | `ScanQueueView` | staff | Filter by status/competition/date, status chips, offline pending list |
| `scans/:scanId` | `ValidationView` | staff | §3.6 |
| `courses` | `CoursesView` | staff (read) / admin | List |
| `courses/:courseId` | `CourseEditorView` | admin | Holes table, tees table with ratings and lengths |
| `courses/:courseId/templates/:templateId` | `TemplateEditorView` | admin | vue-konva editor (§6.1) |
| `golfers` | `GolfersView` | staff | Search, list, create, CSV import (admin) |
| `golfers/:golferId` | `GolferDetailView` | staff | Profile, aliases, HI history, rounds, chart, export/erase (admin) |
| `competitions` | `CompetitionsView` | staff | List (current/upcoming/previous, season, search), create (admin) |
| `competitions/:competitionId` | `CompetitionDetailView` | staff | Settings (admin), Scratch \| Handicap tabs, division chips, CSV, close/publish, public link (admin, published) |
| `competitions/:competitionId/entries/:roundId` | `ScorecardView` | staff | §3.14 scorecard |
| `competitions/:competitionId/print` | `CompetitionPrintView` | staff | Print layout |
| `team` | `TeamView` | admin | Members, roles, invites |
| `billing` | `BillingView` | owner (staff read-only usage) | Plan, usage history, checkout, portal |
| `settings` | `SettingsView` | admin | Club settings §3.10; user language |
| `integrations` | `IntegrationsView` | admin | Webhooks, deliveries, CSV exports |
| `accuracy` | `AccuracyView` | admin | Accuracy dashboard (X7) |
| `audit` | `AuditLogView` | admin | Audit log |

### 6.1 Template editor

The editor is built in vue-konva on the reference image:
- **Tools**: select, grid (drag a rectangle, then enter the row and column counts), field (drag a rectangle, then
  pick the type and key).
- **Grids**: dividers are draggable and snap to 0.002. The role of a line or position is set by clicking its header
  chip, which opens a dropdown filtered by orientation. An orientation toggle is available.
- **Version bar**: version selector, "Clone to new draft", "Activate", and "Discard draft".
- **Auto-layout draft**: shown with a banner "Draft from auto-layout, check roles then Activate".
- Undo/redo (50 steps, Ctrl-Z/Ctrl-Shift-Z), zoom (wheel) and pan (space+drag).
- **Saving**: `PUT /templates/{id}`, debounced 1 s. Server validation errors are shown inline.

### 6.2 Units and localisation

- Lengths are shown in the club `units`. Tee lengths are entered in the tee's `length_unit`, and the conversion for
  display is 1 yd = 0.9144 m, rounded to an integer.
- Handicap display: a negative HI is shown as `+x.x`.
