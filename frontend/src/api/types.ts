/** TypeScript mirrors of docs/API.md schemas and the §12 enum catalogue. Type-only module. */

export type Uuid = string
export type IsoDateTime = string
export type IsoDate = string

export type Role = 'owner' | 'admin' | 'staff'
export type Locale = 'en' | 'es' | 'fr' | 'de' | 'it' | 'pt' | 'nl' | 'sv'
export type LengthUnit = 'yards' | 'metres'
export type Units = LengthUnit
export type Currency = 'EUR' | 'GBP' | 'USD'
export type GolferGender = 'male' | 'female' | 'unspecified'
export type TeeGender = 'male' | 'female' | 'any'
export type PlanCode = 'trial' | 'starter' | 'club' | 'pro' | 'premier'
export type PaidPlanCode = Exclude<PlanCode, 'trial'>
export type BillingInterval = 'month' | 'year'
export type SubscriptionStatus =
  | 'trialing'
  | 'active'
  | 'past_due'
  | 'canceled'
  | 'unpaid'
  | 'incomplete'
  | 'incomplete_expired'
  | 'trial_expired'
export type UploadPurpose = 'scan' | 'template_reference'
export type ScanStatus =
  | 'uploaded'
  | 'processing'
  | 'needs_review'
  | 'auto_approved'
  | 'approved'
  | 'rejected'
  | 'failed'
export type ScoreMode = 'gross' | 'stableford_points'
export type ScoreModeRequest = ScoreMode | 'auto'
export type RejectReason =
  | 'quality_blur'
  | 'quality_glare'
  | 'quality_no_card'
  | 'illegible'
  | 'duplicate'
  | 'not_a_scorecard'
  | 'other'
export type ManualRejectReason = 'illegible' | 'duplicate' | 'not_a_scorecard' | 'other'
export type WarningCode =
  | 'duplicate_suspected'
  | 'marker_signature_missing'
  | 'player_signature_missing'
  | 'template_draft_pending'
  | 'course_unknown'
  | 'tee_unknown'
  | 'blur_moderate'
  | 'glare_moderate'
  | 'alignment_weak'
  | 'totals_mismatch'
  | 'handicap_missing'
  | 'handicap_mismatch'
  | 'golfer_unmatched'
  | 'competition_closed'
  | 'played_on_missing'
  | 'player_count_mismatch'
export type CellKind =
  | 'name'
  | 'hcp'
  | 'score'
  | 'points'
  | 'out'
  | 'in'
  | 'total'
  | 'net'
  | 'points_out'
  | 'points_in'
  | 'points_total'
  | 'date'
  | 'marker_signature'
  | 'player_signature'
  | 'text'
export type ConfidenceBand = 'green' | 'amber' | 'red'
export type PlayerStatus = 'ok' | 'no_return' | 'disqualified'
export type HandicapSource = 'golfer_record' | 'card' | 'manual' | 'none'
export type ReconciliationIssue =
  | 'out_mismatch'
  | 'in_mismatch'
  | 'total_mismatch'
  | 'points_out_mismatch'
  | 'points_in_mismatch'
  | 'points_total_mismatch'
export type CardHandicapMeaning = 'playing_handicap' | 'course_handicap' | 'handicap_index'
export type TemplateStatus = 'draft' | 'active' | 'archived'
export type TemplateSource = 'manual' | 'auto_layout'
export type GridOrientation = 'holes_across' | 'holes_down'
export type FieldType = 'text' | 'int' | 'signature' | 'date'
export type CompetitionFormat = 'stroke' | 'stableford' | 'par_bogey'
export type ScoringBasis = 'net' | 'gross'
export type CompetitionStatus = 'open' | 'closed' | 'published'
export type CompetitionPhase = 'current' | 'upcoming' | 'past'
export type LeaderboardType = 'scratch' | 'handicap'
export type PlatformRole = 'admin' | 'support'
export type Nine = 'front' | 'back'
export type AliasSource = 'manual' | 'learned' | 'import'
export type HandicapHistorySource = 'manual' | 'import' | 'card'
export type WebhookEventType = 'scan.approved' | 'scan.rejected' | 'competition.published' | 'ping'
export type WebhookDeliveryStatus = 'pending' | 'succeeded' | 'failed'
export type RetentionDays = 7 | 30 | 60 | 90 | 180 | 365

export interface Page<T> {
  items: T[]
  next_cursor: string | null
}

export interface ItemsResponse<T> {
  items: T[]
}

export interface ErrorEnvelope {
  error: {
    code: string
    message: string
    details: Record<string, unknown>
    request_id: string
  }
}

// §1 meta
export interface PlanPrice {
  month: number
  year: number
  overage_per_card: number
}

export interface Plan {
  code: PlanCode
  included_cards: number
  /** Trial validity in calendar months (trial plan only; `null` for paid plans). */
  trial_months: number | null
  max_members: number | null
  max_courses: number | null
  overage_allowed: boolean
  webhooks_enabled: boolean
  prices: Partial<Record<Currency, PlanPrice>>
}

export interface Health {
  status: string
  version: string
  commit: string
}

// §2 me and clubs
export interface Membership {
  club_id: Uuid
  club_name: string
  role: Role
}

export interface Me {
  id: Uuid
  email: string
  display_name: string
  locale: Locale | null
  is_platform_admin: boolean
  /** "admin" (read + write) or "support" (read-only platform staff); granted server-side only. */
  platform_role?: PlatformRole | null
  memberships: Membership[]
}

export interface MeUpdate {
  display_name?: string
  locale?: Locale | null
}

export interface ClubCreate {
  name: string
  country: string
  timezone: string
  units: Units
  default_locale: Locale
}

export interface ClubSummary {
  id: Uuid
  name: string
  role: Role
  plan_code: PlanCode
  subscription_status: SubscriptionStatus
}

export interface ClubSettings {
  default_locale: Locale
  units: Units
  currency: Currency | null
  auto_approve_enabled: boolean
  retention_days: RetentionDays
  default_allowance_pct: number
  card_handicap_meaning: CardHandicapMeaning
  monthly_card_cap: number | null
}

export interface Club {
  id: Uuid
  name: string
  slug: string
  country: string
  timezone: string
  settings: ClubSettings
  plan_code: PlanCode
  subscription_status: SubscriptionStatus
  created_at: IsoDateTime
}

export interface ClubUpdate {
  name?: string
  country?: string
  timezone?: string
  settings?: Partial<Omit<ClubSettings, 'currency'>>
}

export interface UsageSummary {
  period: string
  used_cards: number
  included_cards: number
  overage_cards: number
  remaining_included: number
  cap_cards: number | null
  overage_unit_amount: number | null
  currency: Currency | null
}

export type ScanCounts = Record<ScanStatus, number>

export interface CompetitionSummary {
  id: Uuid
  name: string
  played_on: IsoDate
  format: CompetitionFormat
  status: CompetitionStatus
  entries_count: number
}

export interface Dashboard {
  usage: UsageSummary
  scan_counts: ScanCounts
  recent_scans: ScanSummary[]
  open_competitions: CompetitionSummary[]
}

// §3 team
export interface Member {
  id: Uuid
  user_id: Uuid
  email: string
  display_name: string
  role: Role
  created_at: IsoDateTime
}

export interface Invite {
  id: Uuid
  email: string
  role: Role
  invited_by_user_id: Uuid
  expires_at: IsoDateTime
  created_at: IsoDateTime
}

export interface InviteCreated {
  invite: Invite
  accept_url: string
}

export interface InviteLookup {
  club_name: string
  role: Role
  expires_at: IsoDateTime
}

export interface InviteAccepted {
  club_id: Uuid
  role: Role
}

// §4 uploads
export interface UploadRequest {
  purpose: UploadPurpose
  content_type: 'image/jpeg' | 'image/png'
  size_bytes: number
  course_id: Uuid | null
}

export interface UploadTicket {
  upload_id: Uuid
  upload_url: string
  method: 'PUT'
  headers: Record<string, string>
  blob_path: string
  expires_at: IsoDateTime
}

// §5 courses
export interface CourseHole {
  number: number
  par: number
  stroke_index: number
}

export interface TeeHole {
  number: number
  length: number
  par_override: number | null
  stroke_index_override: number | null
  par: number
  stroke_index: number
}

export interface Tee {
  id: Uuid
  course_id: Uuid
  name: string
  colour: string
  gender: TeeGender
  course_rating: number
  slope_rating: number
  front9_course_rating: number | null
  front9_slope_rating: number | null
  back9_course_rating: number | null
  back9_slope_rating: number | null
  length_unit: LengthUnit
  par: number
  total_length: number
  sort_order: number
  holes: TeeHole[]
}

export interface TeeHoleWrite {
  number: number
  length: number
  par_override: number | null
  stroke_index_override: number | null
}

export interface TeeWrite {
  name: string
  colour: string
  gender: TeeGender
  course_rating: number
  slope_rating: number
  front9_course_rating: number | null
  front9_slope_rating: number | null
  back9_course_rating: number | null
  back9_slope_rating: number | null
  length_unit: LengthUnit
  sort_order: number
  holes: TeeHoleWrite[]
}

export interface Course {
  id: Uuid
  name: string
  holes_count: 9 | 18
  archived: boolean
  holes: CourseHole[]
  tees: Tee[]
  active_template_id: Uuid | null
  created_at: IsoDateTime
  updated_at: IsoDateTime
}

export interface CourseCreate {
  name: string
  holes_count: 9 | 18
  holes?: CourseHole[]
}

// §6 scans
export interface ScanSummary {
  id: Uuid
  status: ScanStatus
  course_id: Uuid | null
  course_name: string | null
  competition_id: Uuid | null
  competition_name: string | null
  played_on: IsoDate | null
  player_count: number
  player_names: string[]
  min_band: ConfidenceBand | null
  warning_codes: WarningCode[]
  thumbnail_url: string | null
  uploaded_by_user_id: Uuid
  created_at: IsoDateTime
  updated_at: IsoDateTime
}

export interface ScanCreate {
  upload_id: Uuid
  course_id: Uuid | null
  tee_id: Uuid | null
  competition_id: Uuid | null
  played_on: IsoDate | null
  score_mode: ScoreModeRequest
  client_capture_id?: Uuid
}

export interface ScanFilters {
  status?: ScanStatus[]
  competition_id?: Uuid
  course_id?: Uuid
  from?: IsoDate
  to?: IsoDate
  q?: string
  limit?: number
  cursor?: string
}

export interface ScanImage {
  url: string
  width: number
  height: number
  expires_at: IsoDateTime
}

export interface ScanQuality {
  blur_score: number
  glare_ratio: number
  card_detected: boolean
  alignment_inliers: number
}

export interface ScanWarning {
  code: WarningCode
  player_position: number | null
  detail: string | null
}

export interface GolferCandidate {
  golfer_id: Uuid
  display_name: string
  score: number
}

export interface LinkedGolfer {
  id: Uuid
  display_name: string
  handicap_index: number | null
  membership_number: string | null
}

export interface PlayerHole {
  hole: number
  par: number
  stroke_index: number
  strokes_received: number
  gross_cell_id: Uuid | null
  points_cell_id: Uuid | null
  gross: number | null
  net: number | null
  points: number | null
  pickup: boolean
  par_bogey: number | null
}

export interface TotalEntry {
  cell_id: Uuid | null
  written: number | null
  computed: number | null
  match: boolean | null
}

export interface PlayerTotals {
  out: TotalEntry | null
  in: TotalEntry | null
  total: TotalEntry | null
  points_out: TotalEntry | null
  points_in: TotalEntry | null
  points_total: TotalEntry | null
}

export interface ScanPlayer {
  position: number
  name_cell_id: Uuid | null
  name_text: string | null
  golfer_id: Uuid | null
  golfer: LinkedGolfer | null
  golfer_candidates: GolferCandidate[]
  tee_id: Uuid | null
  status: PlayerStatus
  handicap_index: number | null
  course_handicap: number | null
  playing_handicap: number | null
  handicap_source: HandicapSource
  holes: PlayerHole[]
  totals: PlayerTotals
  gross_total: number | null
  net_total: number | null
  points_total: number | null
  par_bogey_total: number | null
  adjusted_gross_score: number | null
  score_differential: number | null
  reconciles: boolean
  reconciliation_issues: ReconciliationIssue[]
  override_reason: string | null
  marker_signed: boolean | null
  player_signed: boolean | null
}

export type Point = [number, number]

export interface CellSignals {
  agreement: number | null
  ocr_confidence: number | null
  model_logprob: number | null
  reconciliation: number | null
  stableford_agreement: number | null
  plausibility: number | null
}

export interface ScanCell {
  id: Uuid
  player_position: number | null
  kind: CellKind
  hole_number: number | null
  value: string
  original_value: string
  ocr_value: string | null
  vision_value: string | null
  confidence: number
  band: ConfidenceBand
  signals: CellSignals
  polygon: Point[] | null
  corrected: boolean
}

export interface ScanDetail {
  id: Uuid
  status: ScanStatus
  course_id: Uuid | null
  tee_id: Uuid | null
  competition_id: Uuid | null
  template_id: Uuid | null
  template_version: number | null
  template_status: TemplateStatus | null
  played_on: IsoDate | null
  score_mode: ScoreMode
  holes_played: 9 | 18
  nine: Nine | null
  image: ScanImage | null
  quality: ScanQuality | null
  warnings: ScanWarning[]
  duplicate_of_scan_id: Uuid | null
  players: ScanPlayer[]
  cells: ScanCell[]
  rejected_reason: RejectReason | null
  error_code: string | null
  uploaded_by_user_id: Uuid
  reviewed_by_user_id: Uuid | null
  approved_at: IsoDateTime | null
  created_at: IsoDateTime
  updated_at: IsoDateTime
  image_deleted: boolean
}

export interface ScanUpdate {
  course_id?: Uuid | null
  tee_id?: Uuid | null
  competition_id?: Uuid | null
  played_on?: IsoDate | null
  score_mode?: ScoreMode
  holes_played?: 9 | 18
  nine?: Nine | null
}

export interface CellEdit {
  cell_id: Uuid
  value: string
}

export interface PlayerUpdate {
  golfer_id?: Uuid | null
  tee_id?: Uuid | null
  handicap_index?: number | null
  status?: PlayerStatus
  override_reason?: string | null
}

export interface ApproveOverride {
  position: number
  reason: string
}

export interface ApproveResult {
  scan: ScanDetail
  rounds: Round[]
}

// §7 golfers
export interface Alias {
  id: Uuid
  alias: string
  source: AliasSource
  created_at: IsoDateTime
}

export interface Golfer {
  id: Uuid
  display_name: string
  first_name: string | null
  last_name: string | null
  membership_number: string | null
  gender: GolferGender | null
  handicap_index: number | null
  home_club_name: string | null
  email: string | null
  active: boolean
  erased: boolean
  aliases: Alias[]
  created_at: IsoDateTime
  updated_at: IsoDateTime
}

export interface GolferWrite {
  display_name: string
  first_name?: string | null
  last_name?: string | null
  membership_number?: string | null
  gender?: GolferGender | null
  handicap_index?: number | null
  home_club_name?: string | null
  email?: string | null
}

export type GolferUpdate = Partial<Omit<GolferWrite, 'handicap_index'>> & { active?: boolean }

export interface GolferMatch {
  golfer_id: Uuid
  display_name: string
  membership_number: string | null
  handicap_index: number | null
  score: number
}

export interface HandicapHistoryEntry {
  id: Uuid
  handicap_index: number
  effective_date: IsoDate
  source: HandicapHistorySource
  note: string | null
  created_at: IsoDateTime
}

export interface HandicapHistoryCreate {
  handicap_index: number
  effective_date: IsoDate
  note: string | null
}

export interface HoleScore {
  hole: number
  gross: number | null
  strokes_received: number
  net: number | null
  points: number | null
  pickup: boolean
  par_bogey: number | null
}

export interface Round {
  id: Uuid
  golfer_id: Uuid
  golfer_display_name: string
  scan_id: Uuid
  competition_id: Uuid | null
  course_id: Uuid
  course_name: string
  tee_id: Uuid
  tee_name: string
  played_on: IsoDate
  holes_played: 9 | 18
  nine: Nine | null
  status: PlayerStatus
  handicap_index: number | null
  course_handicap: number | null
  playing_handicap: number | null
  allowance_pct: number
  gross_total: number | null
  net_total: number | null
  stableford_points: number | null
  par_bogey_total: number | null
  adjusted_gross_score: number | null
  score_differential: number | null
  pcc: number
  hole_scores: HoleScore[]
  created_at: IsoDateTime
}

export interface GolferImportResult {
  created: number
  updated: number
  errors: { line: number; code: string }[]
}

export interface GolferExport {
  golfer: Golfer
  handicap_history: HandicapHistoryEntry[]
  rounds: Round[]
  scans: { scan_id: Uuid; played_on: IsoDate | null; position: number }[]
  exported_at: IsoDateTime
}

// §8 templates
export interface Box {
  x: number
  y: number
  w: number
  h: number
}

export interface TemplateField {
  id: string
  key: string
  type: FieldType
  box: Box
}

export interface TemplateGrid {
  id: string
  orientation: GridOrientation
  box: Box
  row_dividers: number[]
  col_dividers: number[]
  lines: string[]
  positions: string[]
}

export interface TemplateDefinition {
  schema_version: 1
  fields: TemplateField[]
  grids: TemplateGrid[]
}

export interface ReferenceImage {
  url: string
  width: number
  height: number
  expires_at: IsoDateTime
}

export interface TemplateSummary {
  id: Uuid
  course_id: Uuid
  version: number
  status: TemplateStatus
  source: TemplateSource
  reference_image: ReferenceImage | null
  created_by_user_id: Uuid | null
  created_at: IsoDateTime
  activated_at: IsoDateTime | null
}

export interface Template extends TemplateSummary {
  definition: TemplateDefinition
}

export interface TemplateValidationError {
  code: string
  path: string
}

// §9 competitions
export interface Division {
  id?: Uuid
  name: string
  min_handicap_index: number
  max_handicap_index: number
  sort_order: number
}

export interface Competition {
  id: Uuid
  name: string
  played_on: IsoDate
  course_id: Uuid
  tee_ids: Uuid[]
  format: CompetitionFormat
  scoring_basis: ScoringBasis
  allowance_pct: number
  holes: 9 | 18
  nine: Nine | null
  pcc: number
  status: CompetitionStatus
  divisions: Division[]
  entries_count: number
  pending_scans_count: number
  created_at: IsoDateTime
  updated_at: IsoDateTime
  published_at: IsoDateTime | null
  phase?: CompetitionPhase | null
}

export interface CompetitionWrite {
  name: string
  played_on: IsoDate
  course_id: Uuid
  tee_ids: Uuid[]
  format: CompetitionFormat
  scoring_basis: ScoringBasis
  allowance_pct?: number
  holes?: 9 | 18
  nine: Nine | null
  pcc: number
  divisions?: Division[]
}

export interface CompetitionFilters {
  /** Stored status, or a phase relative to the club's local today. */
  status?: CompetitionStatus | CompetitionPhase
  year?: number
  q?: string
  from?: IsoDate
  to?: IsoDate
  limit?: number
  cursor?: string
}

export interface Countback {
  last9: number | string | null
  last6: number | string | null
  last3: number | string | null
  last1: number | string | null
}

export interface LeaderboardRow {
  position: number | null
  position_label: string
  tied: boolean
  round_id: Uuid
  scan_id: Uuid
  golfer_id: Uuid
  display_name: string
  membership_number: string | null
  division_id: Uuid | null
  status: PlayerStatus
  handicap_index: number | null
  playing_handicap: number | null
  gross: number | null
  net: number | null
  points: number | null
  par_bogey: number | null
  countback: Countback | null
  countback_decided: boolean
  /** Holes recorded for a card still in progress; null when finished (shown as "F"). */
  thru?: number | null
  to_par?: number | null
  in_progress?: boolean
}

export interface Leaderboard {
  competition_id: Uuid
  format: CompetitionFormat
  scoring_basis: ScoringBasis
  division_id: Uuid | null
  generated_at: IsoDateTime
  rows: LeaderboardRow[]
  type?: LeaderboardType
  default_type?: LeaderboardType
  holes?: number
  competition_status?: CompetitionStatus
}

// §9.11 scorecard of one leaderboard entry
export interface ScorecardHole {
  hole: number
  par: number
  stroke_index: number | null
  length: number | null
  gross: number | null
  strokes_received: number
  net: number | null
  points: number
  gross_points: number
  pickup: boolean
}

export interface ScorecardTotal {
  par: number
  length: number | null
  gross: number | null
  net: number | null
  points: number
  gross_points: number
  strokes_received: number
}

export interface Scorecard {
  competition: {
    id: Uuid
    name: string
    played_on: IsoDate
    format: CompetitionFormat
    scoring_basis: ScoringBasis
    holes: number
    status: CompetitionStatus
  }
  round_id: Uuid
  scan_id: Uuid
  golfer: { id: Uuid; display_name: string; membership_number: string | null }
  course: { id: Uuid; name: string }
  tee: {
    id: Uuid
    name: string
    colour: string | null
    course_rating: number | null
    slope_rating: number | null
    length_unit: LengthUnit | null
  }
  status: PlayerStatus
  handicap_index: number | null
  course_handicap: number | null
  playing_handicap: number | null
  allowance_pct: number
  holes: ScorecardHole[]
  totals: { out: ScorecardTotal; in: ScorecardTotal; total: ScorecardTotal }
  positions: Record<LeaderboardType, string | null>
  image: ScanImage | null
  image_deleted: boolean
}

// §9.12 public share links (ADR-0029)
export interface LeaderboardShare {
  id: Uuid
  competition_id: Uuid
  created_at: IsoDateTime
  expires_at: IsoDateTime | null
  revoked_at: IsoDateTime | null
  last_viewed_at: IsoDateTime | null
  view_count: number
  active: boolean
}

export interface LeaderboardShareCreated extends LeaderboardShare {
  token: string
  url: string
}

export type PublicLeaderboardRow = Pick<
  LeaderboardRow,
  | 'position'
  | 'position_label'
  | 'tied'
  | 'display_name'
  | 'division_id'
  | 'status'
  | 'gross'
  | 'net'
  | 'points'
  | 'par_bogey'
  | 'thru'
  | 'to_par'
  | 'in_progress'
>

export interface PublicLeaderboard {
  club: { name: string }
  competition: { name: string; played_on: IsoDate; format: CompetitionFormat; holes: number; default_type: LeaderboardType }
  divisions: { id: Uuid; name: string }[]
  type: LeaderboardType
  division_id: Uuid | null
  generated_at: IsoDateTime
  rows: PublicLeaderboardRow[]
}

// §10 billing etc.
export interface BillingInfo {
  plan_code: PlanCode
  interval: BillingInterval | null
  currency: Currency | null
  subscription_status: SubscriptionStatus
  current_period_end: IsoDateTime | null
  cancel_at_period_end: boolean
  trial_ends_at: IsoDateTime | null
  plan: Plan
  usage: UsageSummary
  can_manage: boolean
}

export interface CheckoutRequest {
  plan_code: PaidPlanCode
  interval: BillingInterval
  currency: Currency
}

export interface RedirectUrl {
  url: string
}

export interface UsageMonth {
  period: string
  used_cards: number
  included_cards: number
  overage_cards: number
  overage_invoiced: boolean
}

export interface WebhookEndpoint {
  id: Uuid
  url: string
  events: WebhookEventType[]
  active: boolean
  created_at: IsoDateTime
  last_success_at: IsoDateTime | null
  last_failure_at: IsoDateTime | null
  failure_count: number
}

export interface WebhookCreated {
  endpoint: WebhookEndpoint
  secret: string
}

export interface WebhookDelivery {
  id: Uuid
  event_type: WebhookEventType
  status: WebhookDeliveryStatus
  attempts: number
  last_status_code: number | null
  created_at: IsoDateTime
  next_attempt_at: IsoDateTime | null
}

export interface CountTotal {
  total: number
  corrected: number
}

export interface Accuracy {
  scans_reviewed: number
  cells_total: number
  cells_corrected: number
  /** `null` when no cells were reviewed in the range. */
  cell_accuracy: number | null
  auto_approved_scans: number
  by_band: Partial<Record<ConfidenceBand, CountTotal>>
  by_kind: Partial<Record<CellKind, CountTotal>>
  /** `course_name`/`version` are `null` when the template no longer exists. */
  by_template: {
    template_id: Uuid
    course_name: string | null
    version: number | null
    total: number
    corrected: number
  }[]
  weekly: { week_start: IsoDate; cells_total: number; cells_corrected: number }[]
  by_club?: { club_id: Uuid; club_name?: string; total: number; corrected: number }[]
}

export interface AuditEntry {
  id: Uuid
  created_at: IsoDateTime
  user_id: Uuid | null
  user_email: string | null
  action: string
  entity_type: string
  entity_id: string | null
  data: Record<string, unknown>
}

export interface AuditFilters {
  entity_type?: string
  entity_id?: string
  user_id?: string
  from?: IsoDate
  to?: IsoDate
  limit?: number
  cursor?: string
}

// §11 platform admin
export interface AdminClubSummary {
  id: Uuid
  name: string
  country: string
  plan_code: PlanCode
  subscription_status: SubscriptionStatus
  created_at: IsoDateTime
  usage: UsageSummary
  members_count: number
}

/** GET /admin/clubs/{id}: Club plus usage and the raw subscription (API.md §11). */
export interface AdminClubDetail extends Club {
  usage: UsageSummary
  subscription: {
    plan_code: PlanCode
    interval: BillingInterval | null
    status: SubscriptionStatus
    trial_ends_at: IsoDateTime | null
    stripe_customer_id: string | null
    stripe_subscription_id: string | null
    cancel_at_period_end: boolean
  }
}

export interface DateRange {
  from?: IsoDate
  to?: IsoDate
}

export interface PaymentRequiredDetails {
  plan_code?: PlanCode
  included_cards?: number
  used_cards?: number
  upgrade_url?: string
}


// §16 feedback (ADR-0028)
export type FeedbackCategory = 'bug' | 'feature_request' | 'accuracy' | 'billing' | 'other'
export type FeedbackStatus = 'new' | 'triaged' | 'planned' | 'done' | 'wont_fix'

export interface FeedbackCreate {
  rating: number
  nps?: number | null
  category: FeedbackCategory
  comment?: string | null
  route?: string | null
  app_version?: string | null
  locale?: Locale | null
}

export interface FeedbackItem {
  id: Uuid
  club_id: Uuid
  user_id: Uuid
  rating: number
  nps: number | null
  category: FeedbackCategory
  comment: string | null
  route: string | null
  app_version: string | null
  locale: Locale | null
  status: FeedbackStatus
  created_at: IsoDateTime
  updated_at: IsoDateTime
}

export interface FeedbackPromptState {
  approved_scans: number
  last_submitted_at: IsoDateTime | null
}

export interface FeedbackList extends Page<FeedbackItem> {
  prompt: FeedbackPromptState
}

export interface AdminFeedbackItem extends FeedbackItem {
  admin_note: string | null
  club_name: string | null
  country: string | null
  region: string
}

export interface AdminFeedbackFilters {
  region?: string
  country?: string
  club_id?: string
  rating?: number
  category?: FeedbackCategory
  status?: FeedbackStatus
  from?: IsoDate
  to?: IsoDate
  limit?: number
  cursor?: string
}

export interface AdminFeedbackPatch {
  status?: FeedbackStatus
  admin_note?: string | null
}

// §15 platform dashboard (ADR-0027)
export interface DashboardScope {
  region: string | null
  country: string | null
  club_id: Uuid | null
}

export interface QualityRates {
  auto_approve_rate: number | null
  avg_confidence: number | null
  correction_rate: number | null
}

export interface SatisfactionStats {
  responses: number
  csat_avg: number | null
  csat_pct: number | null
  nps: number | null
  nps_responses: number
}

export interface MoneyAmount {
  currency: Currency
  amount_minor: number
}

export interface DashboardSummary {
  scope: DashboardScope
  range: { from: IsoDate; to: IsoDate }
  generated_at: IsoDateTime
  clubs: { total: number; active: number; trial: number; paid: number; churned: number; new_in_range: number }
  staff_users: number
  cards: {
    today: number
    last_7_days: number
    last_30_days: number
    month_to_date: number
    last_12_months: number
    in_range: number
  }
  scans_by_status: Record<string, number>
  quality: QualityRates
  revenue: {
    mrr: MoneyAmount[]
    arr: MoneyAmount[]
    mrr_eur_minor: number
    arr_eur_minor: number
    by_plan: { plan_code: PlanCode; currency: Currency; clubs: number; mrr_minor: number }[]
  }
  trial_conversion: { cohort: number; converted: number; rate: number | null }
  costs: {
    ai_cost_per_card_eur_cents: number
    ai_cost_last_30_days_eur_minor: number
    ai_cost_in_range_eur_minor: number
    gross_margin: number | null
  }
  satisfaction: SatisfactionStats & { open_feedback: number }
  plan_mix: { plan_code: PlanCode; clubs: number }[]
  top_clubs: { club_id: Uuid; name: string; country: string; cards: number }[]
}

export interface TimeseriesPoint {
  period: IsoDate
  cards: number
  approved: number
  auto_approved: number
  new_clubs: number
  feedback: number
}

export interface DashboardTimeseries {
  scope: DashboardScope
  range: { from: IsoDate; to: IsoDate }
  granularity: 'day' | 'week' | 'month'
  points: TimeseriesPoint[]
}

export interface DashboardGroupRow extends QualityRates, SatisfactionStats {
  key: string
  clubs: number
  trial: number
  paid: number
  churned: number
  cards: number
  mrr_eur_minor: number
}

export interface DashboardRegions {
  range: { from: IsoDate; to: IsoDate }
  rows: DashboardGroupRow[]
}

export interface DashboardRegion extends DashboardSummary {
  countries: DashboardGroupRow[]
}

export interface DashboardClubRow extends QualityRates, SatisfactionStats {
  club_id: Uuid
  name: string
  plan_code: PlanCode
  subscription_status: SubscriptionStatus | null
  lifecycle: 'trial' | 'paid' | 'churned'
  members: number
  cards: number
  used_cards: number
  included_cards: number
  mrr_minor: number
  currency: Currency | null
  last_activity_at: IsoDateTime | null
}

export interface DashboardCountry extends DashboardSummary {
  region: string
  club_rows: DashboardClubRow[]
}

export interface DashboardClub {
  scope: DashboardScope
  range: { from: IsoDate; to: IsoDate }
  club: {
    id: Uuid
    name: string
    country: string
    region: string
    timezone: string
    default_locale: Locale
    currency: Currency | null
    created_at: IsoDateTime
    deleted_at: IsoDateTime | null
  }
  subscription: {
    plan_code: PlanCode
    interval: BillingInterval | null
    status: SubscriptionStatus | null
    lifecycle: 'trial' | 'paid' | 'churned'
    trial_ends_at: IsoDateTime | null
    mrr_minor: number
  }
  usage: UsageSummary
  cards_in_range: number
  series: TimeseriesPoint[]
  granularity: 'day' | 'week' | 'month'
  scans_by_status: Record<string, number>
  quality: QualityRates
  satisfaction: SatisfactionStats & { open_feedback: number }
  members_count: number
  golfers_count: number
  competitions_count: number
  last_activity_at: IsoDateTime | null
  feedback: AdminFeedbackItem[]
}
