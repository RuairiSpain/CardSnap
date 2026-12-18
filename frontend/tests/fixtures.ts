// Shared test data builders mirroring the API.md examples. Type-only imports so they also run under plain Node.
import type {
  BillingInfo,
  Club,
  Competition,
  Course,
  Golfer,
  Leaderboard,
  LeaderboardRow,
  Me,
  Plan,
  PlayerHole,
  Round,
  ScanCell,
  ScanDetail,
  ScanPlayer,
  ScanSummary,
  Scorecard,
  Tee,
  Template,
  UsageSummary
} from '../src/api/types'

export const UUID = '3f0c1a2b-4c5d-4e6f-8a9b-0c1d2e3f4a5b'

export function makeCell(overrides: Partial<ScanCell> = {}): ScanCell {
  return {
    id: 'c1',
    player_position: 1,
    kind: 'score',
    hole_number: 1,
    value: '5',
    original_value: '5',
    ocr_value: '5',
    vision_value: '5',
    confidence: 0.95,
    band: 'green',
    signals: {
      agreement: 1,
      ocr_confidence: 0.9,
      model_logprob: null,
      reconciliation: 1,
      stableford_agreement: null,
      plausibility: 1
    },
    polygon: [
      [0.4, 0.4],
      [0.5, 0.4],
      [0.5, 0.5],
      [0.4, 0.5]
    ],
    corrected: false,
    ...overrides
  }
}

export function makeHole(hole: number, overrides: Partial<PlayerHole> = {}): PlayerHole {
  return {
    hole,
    par: 4,
    stroke_index: hole,
    strokes_received: 1,
    gross_cell_id: `g${hole}`,
    points_cell_id: null,
    gross: 5,
    net: 4,
    points: 2,
    pickup: false,
    par_bogey: 0,
    ...overrides
  }
}

export function makePlayer(overrides: Partial<ScanPlayer> = {}): ScanPlayer {
  return {
    position: 1,
    name_cell_id: 'n1',
    name_text: 'J Smith',
    golfer_id: 'golfer-1',
    golfer: { id: 'golfer-1', display_name: 'John Smith', handicap_index: 12.4, membership_number: '1043' },
    golfer_candidates: [{ golfer_id: 'golfer-1', display_name: 'John Smith', score: 0.93 }],
    tee_id: 'tee-1',
    status: 'ok',
    handicap_index: 12.4,
    course_handicap: 15,
    playing_handicap: 14,
    handicap_source: 'golfer_record',
    holes: [makeHole(1), makeHole(2)],
    totals: {
      out: { cell_id: 'out1', written: 41, computed: 41, match: true },
      in: null,
      total: null,
      points_out: null,
      points_in: null,
      points_total: null
    },
    gross_total: 81,
    net_total: 67,
    points_total: 36,
    par_bogey_total: 2,
    adjusted_gross_score: 80,
    score_differential: 6.4,
    reconciles: true,
    reconciliation_issues: [],
    override_reason: null,
    marker_signed: true,
    player_signed: true,
    ...overrides
  }
}

export function makeScan(overrides: Partial<ScanDetail> = {}): ScanDetail {
  return {
    id: 'scan-1',
    status: 'needs_review',
    course_id: 'course-1',
    tee_id: 'tee-1',
    competition_id: null,
    template_id: 'tpl-1',
    template_version: 3,
    template_status: 'active',
    played_on: '2026-05-01',
    score_mode: 'gross',
    holes_played: 18,
    nine: null,
    image: { url: 'https://img.test/scan.jpg', width: 2000, height: 1250, expires_at: '2026-05-01T10:00:00Z' },
    quality: { blur_score: 142.7, glare_ratio: 0.004, card_detected: true, alignment_inliers: 312 },
    warnings: [],
    duplicate_of_scan_id: null,
    players: [makePlayer()],
    cells: [makeCell()],
    rejected_reason: null,
    error_code: null,
    uploaded_by_user_id: 'user-1',
    reviewed_by_user_id: null,
    approved_at: null,
    created_at: '2026-05-01T09:30:00Z',
    updated_at: '2026-05-01T09:30:00Z',
    image_deleted: false,
    ...overrides
  }
}

export function makeSummary(overrides: Partial<ScanSummary> = {}): ScanSummary {
  return {
    id: 'scan-1',
    status: 'needs_review',
    course_id: 'course-1',
    course_name: 'Championship',
    competition_id: null,
    competition_name: null,
    played_on: '2026-05-01',
    player_count: 2,
    player_names: ['Ana López', 'J Smith'],
    min_band: 'amber',
    warning_codes: ['handicap_mismatch'],
    thumbnail_url: 'https://img.test/thumb.jpg',
    uploaded_by_user_id: 'user-1',
    created_at: '2026-05-01T09:30:00Z',
    updated_at: '2026-05-01T09:30:00Z',
    ...overrides
  }
}

export function makeUsage(overrides: Partial<UsageSummary> = {}): UsageSummary {
  return {
    period: '2026-05',
    used_cards: 1210,
    included_cards: 2000,
    overage_cards: 0,
    remaining_included: 790,
    cap_cards: 6000,
    overage_unit_amount: 5,
    currency: 'EUR',
    ...overrides
  }
}

export function makePlan(overrides: Partial<Plan> = {}): Plan {
  return {
    code: 'pro',
    included_cards: 2000,
    trial_months: null,
    max_members: 25,
    max_courses: 5,
    overage_allowed: true,
    webhooks_enabled: true,
    prices: {
      EUR: { month: 6900, year: 69000, overage_per_card: 5 },
      GBP: { month: 5900, year: 59000, overage_per_card: 4 },
      USD: { month: 7500, year: 75000, overage_per_card: 6 }
    },
    ...overrides
  }
}

export function makeTrialPlan(overrides: Partial<Plan> = {}): Plan {
  return makePlan({
    code: 'trial',
    included_cards: 10,
    trial_months: 1,
    max_members: 2,
    max_courses: 1,
    overage_allowed: false,
    webhooks_enabled: false,
    prices: {},
    ...overrides
  })
}

export function makeClub(overrides: Partial<Club> = {}): Club {
  return {
    id: 'club-1',
    name: 'Real Club X',
    slug: 'real-club-x',
    country: 'ES',
    timezone: 'Europe/Madrid',
    settings: {
      default_locale: 'es',
      units: 'metres',
      currency: 'EUR',
      auto_approve_enabled: false,
      retention_days: 90,
      default_allowance_pct: 95,
      card_handicap_meaning: 'playing_handicap',
      monthly_card_cap: null
    },
    plan_code: 'pro',
    subscription_status: 'active',
    created_at: '2026-01-01T10:00:00Z',
    ...overrides
  }
}

export function makeMe(overrides: Partial<Me> = {}): Me {
  return {
    id: 'user-1',
    email: 'ana.lopez.example',
    display_name: 'Ana López',
    locale: null,
    is_platform_admin: false,
    memberships: [{ club_id: 'club-1', club_name: 'Real Club X', role: 'owner' }],
    ...overrides
  }
}

export function makeTee(overrides: Partial<Tee> = {}): Tee {
  return {
    id: 'tee-1',
    course_id: 'course-1',
    name: 'White',
    colour: '#FFFFFF',
    gender: 'male',
    course_rating: 72.1,
    slope_rating: 131,
    front9_course_rating: null,
    front9_slope_rating: null,
    back9_course_rating: null,
    back9_slope_rating: null,
    length_unit: 'yards',
    par: 8,
    total_length: 800,
    sort_order: 0,
    holes: [
      { number: 1, length: 400, par_override: null, stroke_index_override: null, par: 4, stroke_index: 1 },
      { number: 2, length: 400, par_override: null, stroke_index_override: null, par: 4, stroke_index: 2 }
    ],
    ...overrides
  }
}

export function makeCourse(overrides: Partial<Course> = {}): Course {
  return {
    id: 'course-1',
    name: 'Championship',
    holes_count: 18,
    archived: false,
    holes: Array.from({ length: 18 }, (_, i) => ({ number: i + 1, par: 4, stroke_index: i + 1 })),
    tees: [makeTee()],
    active_template_id: 'tpl-1',
    created_at: '2026-01-01T10:00:00Z',
    updated_at: '2026-01-01T10:00:00Z',
    ...overrides
  }
}

export function makeTemplate(overrides: Partial<Template> = {}): Template {
  return {
    id: 'tpl-1',
    course_id: 'course-1',
    version: 3,
    status: 'draft',
    source: 'manual',
    reference_image: { url: 'https://img.test/ref.jpg', width: 2000, height: 1250, expires_at: '2026-05-01T10:00:00Z' },
    definition: { schema_version: 1, fields: [], grids: [] },
    created_by_user_id: 'user-1',
    created_at: '2026-05-01T09:30:00Z',
    activated_at: null,
    ...overrides
  }
}

export function makeCompetition(overrides: Partial<Competition> = {}): Competition {
  return {
    id: 'comp-1',
    name: 'Monthly Medal',
    played_on: '2026-05-03',
    course_id: 'course-1',
    tee_ids: ['tee-1'],
    format: 'stroke',
    scoring_basis: 'net',
    allowance_pct: 95,
    holes: 18,
    nine: null,
    pcc: 0,
    status: 'open',
    divisions: [],
    entries_count: 42,
    pending_scans_count: 0,
    created_at: '2026-05-01T09:30:00Z',
    updated_at: '2026-05-01T09:30:00Z',
    published_at: null,
    ...overrides
  }
}

export function makeRow(overrides: Partial<LeaderboardRow> = {}): LeaderboardRow {
  return {
    position: 1,
    position_label: '1',
    tied: false,
    round_id: 'round-1',
    scan_id: 'scan-1',
    golfer_id: 'golfer-1',
    display_name: 'Ana López',
    membership_number: '88',
    division_id: null,
    status: 'ok',
    handicap_index: 18.2,
    playing_handicap: 20,
    gross: 92,
    net: 72,
    points: 38,
    par_bogey: null,
    countback: { last9: 20, last6: 14, last3: 7, last1: 2 },
    countback_decided: true,
    ...overrides
  }
}

export function makeLeaderboard(overrides: Partial<Leaderboard> = {}): Leaderboard {
  return {
    competition_id: 'comp-1',
    format: 'stroke',
    scoring_basis: 'net',
    division_id: null,
    generated_at: '2026-05-03T18:00:00Z',
    rows: [makeRow()],
    ...overrides
  }
}

export function makeGolfer(overrides: Partial<Golfer> = {}): Golfer {
  return {
    id: 'golfer-1',
    display_name: 'John Smith',
    first_name: 'John',
    last_name: 'Smith',
    membership_number: '1043',
    gender: 'male',
    handicap_index: 12.4,
    home_club_name: null,
    email: null,
    active: true,
    erased: false,
    aliases: [{ id: 'alias-1', alias: 'J Smith', source: 'learned', created_at: '2026-05-01T09:30:00Z' }],
    created_at: '2026-05-01T09:30:00Z',
    updated_at: '2026-05-01T09:30:00Z',
    ...overrides
  }
}

export function makeRound(overrides: Partial<Round> = {}): Round {
  return {
    id: 'round-1',
    golfer_id: 'golfer-1',
    golfer_display_name: 'John Smith',
    scan_id: 'scan-1',
    competition_id: null,
    course_id: 'course-1',
    course_name: 'Championship',
    tee_id: 'tee-1',
    tee_name: 'White',
    played_on: '2026-05-01',
    holes_played: 18,
    nine: null,
    status: 'ok',
    handicap_index: 12.4,
    course_handicap: 15,
    playing_handicap: 14,
    allowance_pct: 95,
    gross_total: 81,
    net_total: 67,
    stableford_points: 36,
    par_bogey_total: 2,
    adjusted_gross_score: 80,
    score_differential: 6.4,
    pcc: 0,
    hole_scores: [],
    created_at: '2026-05-01T09:30:00Z',
    ...overrides
  }
}

export function makeBilling(overrides: Partial<BillingInfo> = {}): BillingInfo {
  return {
    plan_code: 'pro',
    interval: 'month',
    currency: 'EUR',
    subscription_status: 'active',
    current_period_end: '2026-06-01T00:00:00Z',
    cancel_at_period_end: false,
    trial_ends_at: null,
    plan: makePlan(),
    usage: makeUsage(),
    can_manage: true,
    ...overrides
  }
}

export function makeScorecard(overrides: Partial<Scorecard> = {}): Scorecard {
  const holes = [1, 2, 10].map((hole) => ({
    hole,
    par: 4,
    stroke_index: hole,
    length: 350,
    gross: hole === 2 ? null : hole === 1 ? 3 : 6,
    strokes_received: hole === 1 ? 1 : 0,
    net: hole === 2 ? null : hole === 1 ? 2 : 6,
    points: hole === 1 ? 4 : 0,
    gross_points: hole === 1 ? 3 : 0,
    pickup: hole === 2
  }))
  const total = { par: 12, length: 1050, gross: null, net: null, points: 4, gross_points: 3, strokes_received: 1 }
  return {
    competition: { id: 'comp-1', name: 'Medal', played_on: '2026-05-03', format: 'stableford', scoring_basis: 'net', holes: 18, status: 'open' },
    round_id: 'round-1',
    scan_id: 'scan-1',
    golfer: { id: 'golfer-1', display_name: 'Ana López', membership_number: '88' },
    course: { id: 'course-1', name: 'Championship' },
    tee: { id: 'tee-1', name: 'White', colour: '#FFFFFF', course_rating: 72.1, slope_rating: 131, length_unit: 'yards' },
    status: 'ok',
    handicap_index: 18.2,
    course_handicap: 21,
    playing_handicap: 20,
    allowance_pct: 95,
    holes,
    totals: { out: { ...total, par: 8 }, in: { ...total, par: 4 }, total },
    positions: { scratch: '3', handicap: 'T1' },
    image: { url: 'https://blob.test/card.jpg', width: 100, height: 50, expires_at: '2026-05-03T19:00:00Z' },
    image_deleted: false,
    ...overrides
  }
}
