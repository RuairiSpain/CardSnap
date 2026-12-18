# CardSnap Golf: Data Model

The model is implemented with SQLAlchemy 2.0 declarative models in `backend/app/db/models.py` (one module, or a
`models/` package re-exported from `app.db.models`). Migrations live in `backend/alembic/versions/`, and the first
revision is `0001_initial`. Two databases must work: **Azure SQL** (prod/test/dev) and **SQLite** (local and tests).

## 0. Conventions

| Logical type | SQLAlchemy | Azure SQL | SQLite |
|---|---|---|---|
| `uuid` | `sa.Uuid(as_uuid=True)` | `UNIQUEIDENTIFIER` | `CHAR(32)` |
| `str(n)` | `sa.String(n)` | `NVARCHAR(n)` (via `sa.Unicode`) | `VARCHAR(n)` |
| `text` | `sa.UnicodeText` | `NVARCHAR(MAX)` | `TEXT` |
| `enum(E)` | `sa.Enum(E, native_enum=False, length=32, validate_strings=True, create_constraint=True)` | `VARCHAR(32)` + CHECK | `VARCHAR(32)` + CHECK |
| `int` / `smallint` | `sa.Integer` / `sa.SmallInteger` | `INT` / `SMALLINT` | `INTEGER` |
| `bigint` | `sa.BigInteger` | `BIGINT` | `INTEGER` |
| `dec(4,1)` | `sa.Numeric(4, 1, asdecimal=True)` | `DECIMAL(4,1)` | `NUMERIC` |
| `bool` | `sa.Boolean` | `BIT` | `INTEGER` |
| `ts` | `sa.DateTime(timezone=True)` (UTC-aware) | `DATETIMEOFFSET` | `TEXT` (ISO) |
| `date` | `sa.Date` | `DATE` | `TEXT` |
| `json` | `sa.JSON` | `NVARCHAR(MAX)` | `TEXT` |

Rules:
- **Primary keys**: `id uuid` generated in Python (`uuid.uuid4`), except `stripe_events.id`.
- **Tenant column**: every tenant-owned table has `club_id uuid NOT NULL` with an FK to `clubs.id`, and the first
  column of its main indexes. `users`, `clubs` (whose `id` *is* the tenant) and `stripe_events` are not tenant-owned.
- **Audit columns**: `created_at ts NOT NULL` (default `now()` in Python) and, where mutable, `updated_at ts NOT NULL`
  (onupdate).
- **Foreign keys**: all use `ON DELETE NO ACTION`. Azure SQL rejects multiple cascade paths, so deletions are explicit
  in services. FK names follow the naming convention below.
- **Unique indexes on nullable columns** must be *filtered*. Use `sqlite_where` / `mssql_where`
  `= sa.text("<col> IS NOT NULL")`, because SQL Server allows only one NULL in a plain unique index.
- **Naming convention** (`MetaData(naming_convention=...)`): `ix_%(table_name)s_%(column_0_N_name)s`,
  `uq_%(table_name)s_%(column_0_N_name)s`, `ck_%(table_name)s_%(constraint_name)s`,
  `fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s` and `pk_%(table_name)s`.
- **Enums** are `enum.StrEnum` classes in `backend/app/domain/enums.py` (stdlib), with values exactly as in API.md §12.
- **Tenant enforcement**: repositories derive from `TenantRepository[T]`, which takes `club_id` in its constructor and
  adds `WHERE club_id = :club_id` to every query, and sets it on insert. Direct `session.query` outside repositories
  is forbidden (ruff banned-api rule plus code review).
- **Ordering**: list ordering is stable with `id` as a tie-breaker.

---

## 1. Identity and tenancy

### `users` (platform-wide)
| Column | Type | Null | Notes |
|---|---|---|---|
| id | uuid | PK | |
| external_subject | str(200) | no | `oid` claim (Entra) or `dev:<email>` (dev). **UNIQUE** `uq_users_external_subject` |
| email | str(320) | no | lowercased; index `ix_users_email` |
| display_name | str(120) | no | from the `name` claim or the email local part |
| locale | enum(Locale) | yes | |
| is_platform_admin | bool | no | default false; set only by DB/ops script |
| is_platform_support | bool | no | default false; read-only platform staff (dashboard, feedback inbox, drill-down); set only by `scripts/make_admin.py --support` (migration 0002, ADR-0027) |
| last_login_at | ts | yes | |
| created_at, updated_at | ts | no | |

### `clubs` (the tenant root)
| Column | Type | Null | Notes |
|---|---|---|---|
| id | uuid | PK | = tenant id |
| name | str(120) | no | |
| slug | str(80) | no | **UNIQUE**; slugified name plus `-n` suffix on collision |
| country | str(2) | no | ISO alpha-2 uppercase |
| timezone | str(64) | no | IANA |
| default_locale | enum(Locale) | no | default `en` |
| units | enum(Units) | no | default `yards` |
| currency | enum(Currency) | yes | set at first checkout |
| auto_approve_enabled | bool | no | default false |
| retention_days | smallint | no | default 90; CHECK in (7,30,60,90,180,365) |
| default_allowance_pct | smallint | no | default 95; CHECK 0..100 |
| card_handicap_meaning | enum(CardHandicapMeaning) | no | default `playing_handicap` |
| monthly_card_cap | int | yes | |
| created_at, updated_at | ts | no | |
| deleted_at | ts | yes | soft delete (ops only) |

### `memberships`
| Column | Type | Null | Notes |
|---|---|---|---|
| id | uuid | PK | |
| club_id | uuid | no | FK clubs |
| user_id | uuid | no | FK users |
| role | enum(Role) | no | |
| created_at, updated_at | ts | no | |

Indexes: **UNIQUE** `(club_id, user_id)`, `ix_memberships_user_id (user_id)`.

### `invites`
| Column | Type | Null | Notes |
|---|---|---|---|
| id | uuid | PK | |
| club_id | uuid | no | FK clubs |
| email | str(320) | no | lowercased |
| role | enum(Role) | no | |
| token_hash | str(64) | no | hex SHA-256 of the token; **UNIQUE** |
| invited_by_user_id | uuid | no | FK users |
| expires_at | ts | no | created + 7 days |
| accepted_at | ts | yes | |
| accepted_by_user_id | uuid | yes | FK users |
| revoked_at | ts | yes | |
| created_at | ts | no | |

Index: `(club_id, accepted_at, revoked_at)`.

---

## 2. Billing and usage

### `subscriptions` (exactly 1 row per club)
| Column | Type | Null | Notes |
|---|---|---|---|
| id | uuid | PK | |
| club_id | uuid | no | FK clubs; **UNIQUE** |
| plan_code | enum(PlanCode) | no | `trial` at club creation |
| interval | enum(BillingInterval) | yes | null for trial |
| status | enum(SubscriptionStatus) | no | `trialing` at creation |
| trial_started_at | ts | yes | |
| trial_ends_at | ts | yes | trial_started_at + 1 calendar month (clamped to the month's last day; + admin extensions in days) |
| stripe_customer_id | str(64) | yes | filtered **UNIQUE** |
| stripe_subscription_id | str(64) | yes | filtered **UNIQUE** |
| stripe_price_lookup_key | str(80) | yes | |
| current_period_start | ts | yes | |
| current_period_end | ts | yes | |
| cancel_at_period_end | bool | no | default false |
| created_at, updated_at | ts | no | |

### `usage_events`
| Column | Type | Null | Notes |
|---|---|---|---|
| id | uuid | PK | |
| club_id | uuid | no | FK clubs |
| scan_id | uuid | yes | FK scans (null for `grant`) |
| kind | enum(UsageEventKind) | no | `scan` (+1), `credit` (−1), `grant` (−n) |
| quantity | int | no | signed |
| period | str(7) | no | `YYYY-MM` (UTC) or `trial` while on trial |
| plan_code | enum(PlanCode) | no | plan at event time |
| is_overage | bool | no | per pricing.check_registration |
| note | str(200) | yes | grant reason |
| created_by_user_id | uuid | yes | FK users |
| created_at | ts | no | |

Indexes: `ix_usage_events_club_id_period (club_id, period)`, filtered **UNIQUE** `(scan_id, kind)` WHERE scan_id IS NOT NULL.

### `usage_months` (aggregates for invoicing; upserted by the usage service in the same transaction)
| Column | Type | Null | Notes |
|---|---|---|---|
| id | uuid | PK | |
| club_id | uuid | no | FK clubs |
| period | str(7) | no | |
| used_cards | int | no | net Σ quantity |
| overage_cards | int | no | net Σ quantity where is_overage |
| overage_invoiced_at | ts | yes | |
| stripe_invoice_id | str(64) | yes | |
| updated_at | ts | no | |

Index: **UNIQUE** `(club_id, period)`.

### `stripe_events` (platform-wide idempotency)
| Column | Type | Null | Notes |
|---|---|---|---|
| id | str(80) | PK | Stripe `evt_...` |
| type | str(80) | no | |
| club_id | uuid | yes | resolved club |
| received_at | ts | no | |
| processed_at | ts | yes | |

---

## 3. Courses, tees and templates

### `courses`
| Column | Type | Null | Notes |
|---|---|---|---|
| id | uuid | PK | |
| club_id | uuid | no | FK clubs |
| name | str(120) | no | |
| holes_count | smallint | no | CHECK in (9, 18) |
| archived_at | ts | yes | |
| created_at, updated_at | ts | no | |

Index: `(club_id, name)`.

### `course_holes`
| Column | Type | Null | Notes |
|---|---|---|---|
| id | uuid | PK | |
| club_id | uuid | no | |
| course_id | uuid | no | FK courses |
| number | smallint | no | 1..holes_count |
| par | smallint | no | CHECK 3..6 |
| stroke_index | smallint | no | 1..holes_count |

Index: **UNIQUE** `(course_id, number)`.

### `tees`
| Column | Type | Null | Notes |
|---|---|---|---|
| id | uuid | PK | |
| club_id | uuid | no | |
| course_id | uuid | no | FK courses |
| name | str(60) | no | |
| colour | str(7) | no | `#RRGGBB` |
| gender | enum(TeeGender) | no | |
| course_rating | dec(4,1) | no | |
| slope_rating | smallint | no | CHECK 55..155 |
| front9_course_rating | dec(4,1) | yes | |
| front9_slope_rating | smallint | yes | |
| back9_course_rating | dec(4,1) | yes | |
| back9_slope_rating | smallint | yes | |
| length_unit | enum(Units) | no | |
| sort_order | smallint | no | default 0 |
| created_at, updated_at | ts | no | |

Index: `(club_id, course_id, sort_order)`, **UNIQUE** `(course_id, name)`.

### `tee_holes`
| Column | Type | Null | Notes |
|---|---|---|---|
| id | uuid | PK | |
| club_id | uuid | no | |
| tee_id | uuid | no | FK tees |
| number | smallint | no | |
| length | smallint | no | in `tees.length_unit`, 0..999 |
| par_override | smallint | yes | |
| stroke_index_override | smallint | yes | |

Index: **UNIQUE** `(tee_id, number)`.

### `templates`
| Column | Type | Null | Notes |
|---|---|---|---|
| id | uuid | PK | |
| club_id | uuid | no | |
| course_id | uuid | no | FK courses |
| version | int | no | starts at 1 per course |
| status | enum(TemplateStatus) | no | |
| source | enum(TemplateSource) | no | |
| reference_blob_path | str(400) | no | `templates/{club}/{course}/{template_id}/reference.jpg` (a clone reuses the original's path) |
| reference_width | int | no | px |
| reference_height | int | no | px |
| definition | json | no | TemplateDefinition (API.md §8.1) |
| created_by_user_id | uuid | yes | null = system (auto-layout from a scan) |
| created_from_scan_id | uuid | yes | FK scans |
| activated_at | ts | yes | |
| created_at, updated_at | ts | no | |

Indexes: **UNIQUE** `(course_id, version)`; filtered **UNIQUE** `uq_templates_course_id_active (course_id)` WHERE `status = 'active'`.

### `upload_intents`
| Column | Type | Null | Notes |
|---|---|---|---|
| id | uuid | PK | = `upload_id` |
| club_id | uuid | no | |
| purpose | enum(UploadPurpose) | no | |
| course_id | uuid | yes | FK courses (template_reference) |
| blob_path | str(400) | no | **UNIQUE** |
| content_type | str(40) | no | |
| size_bytes | int | no | declared |
| expires_at | ts | no | SAS expiry (15 min) |
| consumed_at | ts | yes | set when a scan or template uses it |
| created_by_user_id | uuid | no | FK users |
| created_at | ts | no | |

Index: `(club_id, consumed_at, created_at)`. `retention_sweep` uses it to delete blobs of intents that are unconsumed after 24 h.

---

## 4. Scans

### `scans`
| Column | Type | Null | Notes |
|---|---|---|---|
| id | uuid | PK | |
| club_id | uuid | no | |
| upload_id | uuid | no | FK upload_intents; **UNIQUE** |
| status | enum(ScanStatus) | no | |
| course_id | uuid | yes | FK courses |
| tee_id | uuid | yes | FK tees (scan default; players may override) |
| template_id | uuid | yes | FK templates (the version used) |
| competition_id | uuid | yes | FK competitions |
| played_on | date | yes | |
| score_mode_requested | str(20) | no | `auto\|gross\|stableford_points` |
| score_mode | enum(ScoreMode) | yes | resolved |
| holes_played | smallint | yes | 9 / 18 |
| nine | enum(Nine) | yes | |
| blob_path | str(400) | no | |
| content_type | str(40) | no | |
| size_bytes | int | yes | actual |
| image_width | int | yes | |
| image_height | int | yes | |
| sha256 | str(64) | yes | index `(club_id, sha256)` |
| phash | str(16) | yes | hex 64-bit dHash |
| duplicate_of_scan_id | uuid | yes | FK scans |
| quality | json | yes | `{"blur_score","glare_ratio","card_detected","alignment_inliers"}` |
| homography | json | yes | 3×3 list (reference-normalized → photo-normalized) |
| warnings | json | no | default `[]`; list of `{"code","player_position","detail"}` |
| extraction_blob_path | str(400) | yes | |
| ocr_model | str(80) | yes | e.g. `prebuilt-read@2024-11-30` |
| vision_model | str(80) | yes | AOAI deployment name |
| client_capture_id | uuid | yes | filtered **UNIQUE** `(club_id, client_capture_id)` |
| rejected_reason | enum(RejectReason) | yes | |
| rejected_note | str(500) | yes | |
| error_code | str(64) | yes | |
| error_detail | str(2000) | yes | |
| attempt_count | smallint | no | default 0 |
| uploaded_by_user_id | uuid | no | FK users |
| reviewed_by_user_id | uuid | yes | FK users |
| processing_started_at | ts | yes | |
| processing_finished_at | ts | yes | |
| approved_at | ts | yes | |
| cells_total | int | yes | set at approval |
| cells_corrected | int | yes | set at approval |
| image_deleted_at | ts | yes | |
| created_at, updated_at | ts | no | |

Indexes: `(club_id, status, created_at)`, `(club_id, competition_id)`, `(club_id, created_at)`, `(club_id, phash)`,
`(club_id, approved_at)`.

### `scan_players`
| Column | Type | Null | Notes |
|---|---|---|---|
| id | uuid | PK | |
| club_id | uuid | no | |
| scan_id | uuid | no | FK scans |
| position | smallint | no | 1..4 |
| name_text | str(120) | yes | raw final name value (nulled on GDPR erase) |
| golfer_id | uuid | yes | FK golfers |
| golfer_candidates | json | no | default `[]`, `[{"golfer_id","display_name","score"}]` |
| auto_linked | bool | no | default false |
| tee_id | uuid | yes | FK tees |
| status | enum(PlayerStatus) | no | default `ok` |
| handicap_index | dec(4,1) | yes | |
| course_handicap | smallint | yes | |
| playing_handicap | smallint | yes | |
| handicap_source | enum(HandicapSource) | no | default `none` |
| computed | json | yes | cached computed block: holes[], totals{}, reconciliation_issues[] (API ScanPlayer shape) |
| gross_total | smallint | yes | |
| net_total | smallint | yes | |
| points_total | smallint | yes | |
| par_bogey_total | smallint | yes | |
| adjusted_gross_score | smallint | yes | |
| score_differential | dec(4,1) | yes | |
| reconciles | bool | no | default false |
| override_reason | str(200) | yes | |
| marker_signed | bool | yes | |
| player_signed | bool | yes | |
| created_at, updated_at | ts | no | |

Indexes: **UNIQUE** `(scan_id, position)`, `(club_id, golfer_id)`.

### `scan_cells`
| Column | Type | Null | Notes |
|---|---|---|---|
| id | uuid | PK | |
| club_id | uuid | no | |
| scan_id | uuid | no | FK scans |
| player_position | smallint | yes | null = card-level |
| kind | enum(CellKind) | no | |
| hole_number | smallint | yes | |
| field_key | str(60) | yes | template field key for card-level/custom cells |
| value | str(80) | no | current; `""` = blank |
| original_value | str(80) | no | pipeline output |
| ocr_value | str(80) | yes | |
| ocr_confidence | float | yes | `sa.Float` |
| vision_value | str(80) | yes | |
| confidence | float | no | 0..1 |
| band | enum(ConfidenceBand) | no | |
| original_band | enum(ConfidenceBand) | no | |
| signals | json | no | |
| polygon | json | yes | `[[x,y]×4]` photo-normalized |
| corrected | bool | no | default false |
| updated_at | ts | no | |

Indexes: **UNIQUE** `uq_scan_cells_key (scan_id, player_position, kind, hole_number, field_key)`. Since that
unique index includes nullable columns, it is implemented as a computed key column `cell_key str(80) NOT NULL`
= `f"{player_position or 0}:{kind}:{hole_number or 0}:{field_key or ''}"`, giving **UNIQUE** `(scan_id, cell_key)`.
Also `(club_id, scan_id)`.

### `corrections` (the evaluation dataset)
| Column | Type | Null | Notes |
|---|---|---|---|
| id | uuid | PK | |
| club_id | uuid | no | |
| scan_id | uuid | no | FK scans |
| cell_id | uuid | no | FK scan_cells |
| kind | enum(CellKind) | no | |
| hole_number | smallint | yes | |
| player_position | smallint | yes | |
| previous_value | str(80) | no | value before this edit |
| new_value | str(80) | no | |
| original_value | str(80) | no | pipeline value |
| original_confidence | float | no | |
| original_band | enum(ConfidenceBand) | no | |
| ocr_value | str(80) | yes | |
| vision_value | str(80) | yes | |
| template_id | uuid | yes | FK templates |
| user_id | uuid | no | FK users |
| created_at | ts | no | |

Indexes: `(club_id, created_at)`, `(scan_id)`. A cell counts as "corrected" when its final `value != original_value` at
approval.

---

## 5. Golfers and rounds

### `golfers`
| Column | Type | Null | Notes |
|---|---|---|---|
| id | uuid | PK | |
| club_id | uuid | no | |
| display_name | str(120) | no | |
| normalized_name | str(120) | no | `name_match.normalize(display_name)` |
| first_name | str(60) | yes | |
| last_name | str(60) | yes | |
| membership_number | str(40) | yes | filtered **UNIQUE** `(club_id, membership_number)` |
| gender | enum(Gender) | no | default `unspecified` |
| handicap_index | dec(4,1) | yes | current; CHECK −10.0..54.0 |
| home_club_name | str(120) | yes | |
| email | str(320) | yes | |
| active | bool | no | default true |
| erased_at | ts | yes | |
| created_at, updated_at | ts | no | |

Indexes: `(club_id, normalized_name)`, `(club_id, active)`.

### `golfer_aliases`
| Column | Type | Null | Notes |
|---|---|---|---|
| id | uuid | PK | |
| club_id | uuid | no | |
| golfer_id | uuid | no | FK golfers |
| alias | str(120) | no | |
| normalized_alias | str(120) | no | |
| source | enum(AliasSource) | no | |
| created_by_user_id | uuid | yes | |
| created_at | ts | no | |

Indexes: **UNIQUE** `(golfer_id, normalized_alias)`, `(club_id, normalized_alias)`.

### `handicap_history`
| Column | Type | Null | Notes |
|---|---|---|---|
| id | uuid | PK | |
| club_id | uuid | no | |
| golfer_id | uuid | no | FK golfers |
| handicap_index | dec(4,1) | no | |
| effective_date | date | no | |
| source | enum(HandicapHistorySource) | no | |
| note | str(200) | yes | |
| created_by_user_id | uuid | yes | |
| created_at | ts | no | |

Index: `(golfer_id, effective_date)`.

### `rounds`
| Column | Type | Null | Notes |
|---|---|---|---|
| id | uuid | PK | |
| club_id | uuid | no | |
| golfer_id | uuid | no | FK golfers |
| scan_id | uuid | no | FK scans |
| scan_player_id | uuid | no | FK scan_players; **UNIQUE** |
| competition_id | uuid | yes | FK competitions |
| course_id | uuid | no | FK courses |
| tee_id | uuid | no | FK tees |
| played_on | date | no | |
| holes_played | smallint | no | |
| nine | enum(Nine) | yes | |
| status | enum(RoundStatus) | no | |
| handicap_index | dec(4,1) | yes | |
| course_handicap | smallint | yes | |
| playing_handicap | smallint | yes | |
| allowance_pct | smallint | no | |
| gross_total | smallint | yes | |
| net_total | smallint | yes | |
| stableford_points | smallint | yes | |
| par_bogey_total | smallint | yes | |
| adjusted_gross_score | smallint | yes | |
| score_differential | dec(4,1) | yes | |
| pcc | smallint | no | default 0 |
| hole_scores | json | no | `[{"hole","gross","strokes_received","net","points","pickup","par_bogey"}]` |
| created_at, updated_at | ts | no | |

Indexes: `(club_id, golfer_id, played_on)`, `(club_id, competition_id)`, `(club_id, played_on)`.

---

## 6. Competitions

### `competitions`
| Column | Type | Null | Notes |
|---|---|---|---|
| id | uuid | PK | |
| club_id | uuid | no | |
| name | str(120) | no | |
| played_on | date | no | |
| course_id | uuid | no | FK courses |
| format | enum(CompetitionFormat) | no | |
| scoring_basis | enum(ScoringBasis) | no | default `net` |
| allowance_pct | smallint | no | |
| holes | smallint | no | 9 / 18 |
| nine | enum(Nine) | yes | |
| pcc | smallint | no | default 0, CHECK −1..3 |
| status | enum(CompetitionStatus) | no | default `open` |
| published_at | ts | yes | |
| created_by_user_id | uuid | no | |
| created_at, updated_at | ts | no | |

Index: `(club_id, played_on)`, `(club_id, status)`.

### `competition_tees`
| Column | Type | Null | Notes |
|---|---|---|---|
| id | uuid | PK | |
| club_id | uuid | no | |
| competition_id | uuid | no | FK competitions |
| tee_id | uuid | no | FK tees |
| sort_order | smallint | no | |

Index: **UNIQUE** `(competition_id, tee_id)`.

### `competition_divisions`
| Column | Type | Null | Notes |
|---|---|---|---|
| id | uuid | PK | |
| club_id | uuid | no | |
| competition_id | uuid | no | FK competitions |
| name | str(60) | no | |
| min_handicap_index | dec(4,1) | no | inclusive |
| max_handicap_index | dec(4,1) | no | inclusive |
| sort_order | smallint | no | |

Index: `(competition_id, sort_order)`.

---

## 7. Integrations and audit

### `webhook_endpoints`
| Column | Type | Null | Notes |
|---|---|---|---|
| id | uuid | PK | |
| club_id | uuid | no | |
| url | str(500) | no | https only |
| secret | str(80) | no | `whsec_` + 32 random bytes as base64url. Stored as-is (needed for signing); the DB is TDE-encrypted, and the value is never returned after creation or rotation |
| events | json | no | list of WebhookEventType |
| active | bool | no | default true |
| failure_count | int | no | consecutive failures |
| last_success_at | ts | yes | |
| last_failure_at | ts | yes | |
| created_at, updated_at | ts | no | |

Index: `(club_id, active)`.

### `webhook_deliveries`
| Column | Type | Null | Notes |
|---|---|---|---|
| id | uuid | PK | |
| club_id | uuid | no | |
| endpoint_id | uuid | no | FK webhook_endpoints |
| event_type | enum(WebhookEventType) | no | |
| payload | json | no | full body |
| status | enum(WebhookDeliveryStatus) | no | |
| attempts | smallint | no | default 0 |
| last_status_code | smallint | yes | |
| last_error | str(500) | yes | |
| next_attempt_at | ts | yes | |
| created_at, updated_at | ts | no | |

Index: `(club_id, endpoint_id, created_at)`.

### `audit_log`
| Column | Type | Null | Notes |
|---|---|---|---|
| id | uuid | PK | |
| club_id | uuid | yes | null for platform-level actions |
| user_id | uuid | yes | null = system |
| action | str(64) | no | see below |
| entity_type | str(40) | no | `club\|membership\|invite\|course\|tee\|template\|scan\|golfer\|competition\|subscription\|webhook\|settings\|feedback\|leaderboard_share\|platform` |
| entity_id | uuid | yes | |
| data | json | no | default `{}`; diff or context (never secrets) |
| ip | str(45) | yes | |
| created_at | ts | no | |

Indexes: `(club_id, created_at)`, `(club_id, entity_type, entity_id)`.

Actions (closed list, constant `AUDIT_ACTIONS` in `app/core/audit.py`):
- Club and team: `club.created`, `club.updated`, `member.role_changed`, `member.removed`, `invite.created`,
  `invite.revoked`, `invite.accepted`.
- Courses and templates: `course.created`, `course.updated`, `tee.created`, `tee.updated`, `tee.deleted`,
  `template.created`, `template.updated`, `template.activated`, `template.deleted`.
- Scans: `scan.registered`, `scan.auto_approved`, `scan.approved`, `scan.rejected`, `scan.reopened`,
  `scan.reprocessed`, `scan.deleted`, `scan.cells_edited`, `scan.player_updated`.
- Golfers: `golfer.created`, `golfer.updated`, `golfer.erased`, `golfer.exported`, `golfer.imported`.
- Competitions: `competition.created`, `competition.updated`, `competition.closed`, `competition.published`,
  `competition.deleted`.
- Billing and platform: `subscription.changed`, `webhook.created`, `webhook.updated`, `webhook.deleted`,
  `platform_admin_access`, `trial.extended`, `cards.granted`.
- Feedback and sharing (ADR-0028/0029): `feedback.created`, `feedback.triaged`, `leaderboard_share.created`,
  `leaderboard_share.revoked`. Read-only platform staff access (dashboard club detail, competition drill-down) is
  recorded as `platform_admin_access` with `data={"path","role"}` once per path, club and hour.

---

## 7a. Platform dashboard, feedback and leaderboard shares (migration `0002_dashboard_feedback_leaderboards`)

### `feedback` (tenant; ADR-0028)
| Column | Type | Null | Notes |
|---|---|---|---|
| id | uuid | PK | |
| club_id | uuid | no | FK clubs |
| user_id | uuid | no | FK users (the only personal identifier stored) |
| rating | smallint | no | CSAT 1–5, CHECK `rating BETWEEN 1 AND 5` |
| nps | smallint | yes | 0–10, CHECK `nps IS NULL OR nps BETWEEN 0 AND 10` |
| category | enum | no | `bug\|feature_request\|accuracy\|billing\|other` |
| comment | text | yes | plain text ≤ 2000 chars after sanitising (NFC, no control characters) |
| route | str(80) | yes | route *name* only (no path/ids) |
| app_version | str(40) | yes | |
| locale | enum(Locale) | yes | |
| status | enum | no | `new\|triaged\|planned\|done\|wont_fix`, default `new` |
| admin_note | text | yes | platform-internal, never returned to clubs |
| created_at, updated_at | ts | no | |

Indexes: `(club_id, created_at)`, `(status, created_at)`, `(user_id, created_at)`.

### `platform_daily_stats` (platform-wide rollup; ADR-0027)
One row per (UTC day, club) with activity, written by the nightly `platform_rollup` timer for the last 3 completed
days (idempotent delete + insert per day). The row with `club_id = NULL` is the day's completion marker and holds the
platform totals; days without a marker (always today) are computed live.

| Column | Type | Null | Notes |
|---|---|---|---|
| id | uuid | PK | |
| day | date | no | UTC day |
| club_id | uuid | yes | FK clubs; NULL = marker/total row |
| scans_created | int | no | by `scans.created_at` day |
| scans_approved, scans_auto_approved | int | no | by `scans.approved_at` day (auto ⊆ approved) |
| cells_total, cells_corrected | int | no | cells of scans approved that day; corrected = `value <> original_value` |
| confidence_sum | float | no | Σ `scan_cells.confidence` (average = sum / cells_total) |
| feedback_count, rating_sum, ratings_satisfied | int | no | ratings_satisfied = ratings 4–5 |
| nps_count, nps_promoters, nps_detractors | int | no | promoters 9–10, detractors 0–6 |
| computed_at | ts | no | |

Indexes: **UNIQUE** `(day, club_id)` (one NULL marker per day on SQL Server), `(club_id, day)`.

### `leaderboard_shares` (tenant; ADR-0029)
| Column | Type | Null | Notes |
|---|---|---|---|
| id | uuid | PK | |
| club_id | uuid | no | FK clubs |
| competition_id | uuid | no | FK competitions |
| token_hash | str(64) | no | SHA-256 hex of the 256-bit token; **UNIQUE**. The token itself is never stored |
| created_by_user_id | uuid | no | FK users |
| expires_at | ts | yes | optional expiry |
| revoked_at | ts | yes | set on revoke |
| last_viewed_at | ts | yes | |
| view_count | int | no | incremented per public view |
| created_at | ts | no | |

Index: `(club_id, competition_id)`.

### New indexes on existing tables
- `ix_clubs_country (country)` — region/country drill-down.
- `ix_scans_created_at (created_at)`, `ix_scans_approved_at (approved_at)` — cross-tenant daily aggregation.

---

## 8. Entity relationships (summary)

```
clubs 1─* memberships *─1 users
clubs 1─1 subscriptions ; clubs 1─* usage_events, usage_months, invites
clubs 1─* courses 1─* course_holes ; courses 1─* tees 1─* tee_holes ; courses 1─* templates
clubs 1─* scans ─1 upload_intents ; scans 1─* scan_players, scan_cells, corrections ; scans *─1 templates
clubs 1─* golfers 1─* golfer_aliases, handicap_history, rounds
rounds *─1 scans, scan_players(1─1), competitions, tees
clubs 1─* competitions 1─* competition_tees, competition_divisions
clubs 1─* webhook_endpoints 1─* webhook_deliveries ; clubs 1─* audit_log
clubs 1─* feedback *─1 users ; clubs 1─* platform_daily_stats (+ one NULL-club marker per day)
competitions 1─* leaderboard_shares
```

## 9. Seed data (dev only, `backend/scripts/seed_dev.py`)

- Club "Demo Golf Club" with user `owner@demo.test` (owner) and `staff@demo.test` (staff).
- An 18-hole course with par 72, tees White, Yellow and Red.
- 40 golfers with aliases.
- One active template built from `backend/tests/fixtures/cards/blank_demo.jpg`.
- An open competition.
