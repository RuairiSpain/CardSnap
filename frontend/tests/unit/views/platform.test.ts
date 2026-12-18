import { describe, expect, it, vi } from 'vitest'
import { competitionsApi } from '@/api/endpoints/competitions'
import { adminFeedbackApi } from '@/api/endpoints/feedback'
import { adminCompetitionsApi, dashboardApi } from '@/api/endpoints/platform'
import { publicApi } from '@/api/endpoints/public'
import type { AdminFeedbackItem, DashboardClub, DashboardSummary } from '@/api/types'
import * as download from '@/lib/download'
import { useAuthStore } from '@/stores/auth'
import AdminClubCompetitionsView from '@/views/AdminClubCompetitionsView.vue'
import AdminCompetitionView from '@/views/AdminCompetitionView.vue'
import FeedbackInboxView from '@/views/FeedbackInboxView.vue'
import PlatformDashboardView from '@/views/PlatformDashboardView.vue'
import PublicLeaderboardView from '@/views/PublicLeaderboardView.vue'
import ScorecardView from '@/views/ScorecardView.vue'
import { makeCompetition, makeLeaderboard, makeScorecard, makeUsage } from '../../fixtures'
import { flushPromises, mountView, setupApp } from '../../helpers'

function summary(): DashboardSummary {
  return {
    scope: { region: null, country: null, club_id: null },
    range: { from: '2026-04-16', to: '2026-05-15' },
    generated_at: '2026-05-15T09:00:00Z',
    clubs: { total: 3, active: 2, trial: 1, paid: 2, churned: 0, new_in_range: 1 },
    staff_users: 7,
    cards: { today: 1, last_7_days: 7, last_30_days: 30, month_to_date: 15, last_12_months: 300, in_range: 30 },
    scans_by_status: { approved: 20, needs_review: 2 },
    quality: { auto_approve_rate: 0.6, avg_confidence: 0.93, correction_rate: 0.04 },
    revenue: {
      mrr: [{ currency: 'EUR', amount_minor: 6900 }],
      arr: [{ currency: 'EUR', amount_minor: 82800 }],
      mrr_eur_minor: 6900,
      arr_eur_minor: 82800,
      by_plan: [{ plan_code: 'pro', currency: 'EUR', clubs: 1, mrr_minor: 6900 }]
    },
    trial_conversion: { cohort: 2, converted: 1, rate: 0.5 },
    costs: { ai_cost_per_card_eur_cents: 0.6, ai_cost_last_30_days_eur_minor: 18, ai_cost_in_range_eur_minor: 18, gross_margin: 0.997 },
    satisfaction: { responses: 2, csat_avg: 4.5, csat_pct: 1, nps: 50, nps_responses: 2, open_feedback: 1 },
    plan_mix: [{ plan_code: 'pro', clubs: 2 }],
    top_clubs: [{ club_id: 'c1', name: 'Real Club X', country: 'ES', cards: 30 }]
  }
}

function clubData(): DashboardClub {
  return {
    scope: { region: null, country: null, club_id: 'c1' },
    range: { from: '2026-04-16', to: '2026-05-15' },
    club: { id: 'c1', name: 'Real Club X', country: 'ES', region: 'europe', timezone: 'Europe/Madrid', default_locale: 'es', currency: 'EUR', created_at: '2026-01-01T00:00:00Z', deleted_at: null },
    subscription: { plan_code: 'pro', interval: 'month', status: 'active', lifecycle: 'paid', trial_ends_at: null, mrr_minor: 6900 },
    usage: makeUsage(),
    cards_in_range: 30,
    series: [{ period: '2026-05-15', cards: 3, approved: 2, auto_approved: 1, new_clubs: 0, feedback: 1 }],
    granularity: 'day',
    scans_by_status: { approved: 2 },
    quality: { auto_approve_rate: 0.5, avg_confidence: 0.9, correction_rate: 0.1 },
    satisfaction: { responses: 1, csat_avg: 5, csat_pct: 1, nps: 100, nps_responses: 1, open_feedback: 1 },
    members_count: 4,
    golfers_count: 120,
    competitions_count: 6,
    last_activity_at: '2026-05-15T08:00:00Z',
    feedback: []
  }
}

function mockDashboard() {
  vi.spyOn(dashboardApi, 'summary').mockResolvedValue(summary())
  vi.spyOn(dashboardApi, 'timeseries').mockResolvedValue({ scope: summary().scope, range: summary().range, granularity: 'day', points: [{ period: '2026-05-15', cards: 3, approved: 2, auto_approved: 1, new_clubs: 1, feedback: 0 }] })
  vi.spyOn(dashboardApi, 'regions').mockResolvedValue({ range: summary().range, rows: [] })
  vi.spyOn(dashboardApi, 'region').mockResolvedValue({ ...summary(), countries: [] })
  vi.spyOn(dashboardApi, 'country').mockResolvedValue({
    ...summary(),
    region: 'europe',
    club_rows: [
      { club_id: 'c1', name: 'Real Club X', plan_code: 'pro', subscription_status: 'active', lifecycle: 'paid', members: 4, cards: 30, used_cards: 30, included_cards: 2000, mrr_minor: 6900, currency: 'EUR', last_activity_at: null, auto_approve_rate: 0.5, avg_confidence: 0.9, correction_rate: 0.1, responses: 0, csat_avg: null, csat_pct: null, nps: null, nps_responses: 0 }
    ]
  })
  vi.spyOn(dashboardApi, 'club').mockResolvedValue(clubData())
}

describe('PlatformDashboardView', () => {
  it('shows global KPIs, charts, regions and lets staff drill down', async () => {
    mockDashboard()
    const ctx = await setupApp('/admin/dashboard', { platform: true })
    const w = await mountView(PlatformDashboardView, ctx)
    expect(w.findAll('[data-test="kpi"]').length).toBeGreaterThan(10)
    expect(w.findAll('[data-test="trend-chart"]')).toHaveLength(2)
    expect(w.find('[data-test="top-clubs"]').text()).toContain('Real Club X')
    await w.find('[data-test="country-input"]').setValue('zz9')
    await w.find('[data-test="country-jump"]').trigger('submit')
    expect(ctx.router.currentRoute.value.name).toBe('platform-dashboard')
    await w.find('[data-test="country-input"]').setValue('es')
    await w.find('[data-test="country-jump"]').trigger('submit')
    await flushPromises()
    expect(ctx.router.currentRoute.value.params.country).toBe('ES')
    expect(w.find('[data-test="clubs-table"]').text()).toContain('Real Club X')
    const save = vi.spyOn(download, 'downloadBlob').mockImplementation(() => undefined)
    await w.find('[data-test="export-clubs"]').trigger('click')
    expect(save).toHaveBeenCalled()
    await ctx.router.push({ name: 'platform-club', params: { clubId: 'c1' } })
    await flushPromises()
    expect(w.find('[data-test="club-drilldown"]').exists()).toBe(true)
    expect(w.find('[data-test="breadcrumbs"]').text()).toContain('Europe')
    await w.find('[data-test="preset-7d"]').trigger('click')
    await flushPromises()
    expect(dashboardApi.club).toHaveBeenCalledTimes(2)
    await w.find('[data-test="range-from"]').setValue('2026-05-10')
    await w.find('[data-test="range-to"]').setValue('2026-05-01')
    await w.find('[data-test="range-apply"]').trigger('click')
    expect(dashboardApi.club).toHaveBeenCalledTimes(2)
    await ctx.router.push({ name: 'platform-region', params: { region: 'europe' } })
    await flushPromises()
    expect(dashboardApi.region).toHaveBeenCalledWith('europe', expect.any(Object))
  })
})

describe('FeedbackInboxView', () => {
  const item: AdminFeedbackItem = {
    id: 'f1', club_id: 'c1', user_id: 'u1', rating: 2, nps: 3, category: 'billing', comment: 'Invoice?', route: 'billing', app_version: '1.0.0', locale: 'en', status: 'new', created_at: '2026-05-01T00:00:00Z', updated_at: '2026-05-01T00:00:00Z', admin_note: null, club_name: 'Real Club X', country: 'ES', region: 'europe'
  }

  it('filters and triages as a platform admin', async () => {
    const list = vi.spyOn(adminFeedbackApi, 'list').mockResolvedValue({ items: [item], next_cursor: 'n' })
    const update = vi.spyOn(adminFeedbackApi, 'update').mockResolvedValue({ ...item, status: 'planned', admin_note: 'May' })
    const ctx = await setupApp('/admin/feedback', { platform: true })
    const w = await mountView(FeedbackInboxView, ctx)
    await w.find('[data-test="filter-region"]').setValue('europe')
    await w.find('[data-test="filter-rating"]').setValue('2')
    await w.find('[data-test="filter-country"]').setValue('es')
    await w.find('[data-test="inbox-filters"]').trigger('submit')
    await flushPromises()
    expect(list.mock.calls.at(-1)?.[0]).toMatchObject({ region: 'europe', rating: 2, country: 'ES' })
    await w.find('[data-test="status-f1"]').setValue('planned')
    await w.find('[data-test="note-f1"]').setValue(' May ')
    await w.find('[data-test="triage-f1"]').trigger('submit')
    await flushPromises()
    expect(update).toHaveBeenCalledWith('f1', { status: 'planned', admin_note: 'May' })
    await w.find('[data-test="load-more"]').trigger('click')
    await flushPromises()
    expect(list.mock.calls.at(-1)?.[0]).toMatchObject({ cursor: 'n' })
    vi.spyOn(download, 'downloadBlob').mockImplementation(() => undefined)
    await w.find('[data-test="export-csv"]').trigger('click')
  })

  it('is read-only for support staff', async () => {
    vi.spyOn(adminFeedbackApi, 'list').mockResolvedValue({ items: [{ ...item, admin_note: 'note' }], next_cursor: null })
    const ctx = await setupApp('/admin/feedback')
    const auth = useAuthStore()
    auth.me = { ...auth.me!, platform_role: 'support' }
    const w = await mountView(FeedbackInboxView, ctx)
    expect(w.find('[data-test="read-only"]').exists()).toBe(true)
    expect(w.find('[data-test="triage-f1"]').exists()).toBe(false)
    expect(w.text()).toContain('note')
  })
})

describe('platform competition drill-down', () => {
  it('lists club competitions with phase filters', async () => {
    const list = vi.spyOn(adminCompetitionsApi, 'list').mockResolvedValue({ items: [makeCompetition({ phase: 'past' })], next_cursor: null })
    const ctx = await setupApp('/admin/clubs/c1/competitions', { platform: true })
    const w = await mountView(AdminClubCompetitionsView, ctx)
    expect(w.find('[data-test="admin-competitions-table"]').text()).toContain('Monthly Medal')
    await w.find('[data-test="phase-past"]').trigger('click')
    await flushPromises()
    expect(list.mock.calls.at(-1)).toEqual(['c1', expect.objectContaining({ status: 'past' })])
  })

  it('shows the leaderboard and opens a read-only scorecard', async () => {
    vi.spyOn(adminCompetitionsApi, 'get').mockResolvedValue(makeCompetition())
    const board = vi.spyOn(adminCompetitionsApi, 'leaderboard').mockResolvedValue(makeLeaderboard({ type: 'handicap' }))
    const ctx = await setupApp('/admin/clubs/c1/competitions/comp-1', { platform: true })
    const w = await mountView(AdminCompetitionView, ctx)
    expect(board).toHaveBeenCalledWith('c1', 'comp-1', null, 'handicap')
    await w.find('[data-test="board-scratch"]').trigger('click')
    await flushPromises()
    expect(board).toHaveBeenLastCalledWith('c1', 'comp-1', null, 'scratch')
    await w.find('[data-test="row-round-1"]').trigger('click')
    await flushPromises()
    expect(ctx.router.currentRoute.value.name).toBe('admin-competition-scorecard')

    const card = vi.spyOn(adminCompetitionsApi, 'scorecard').mockResolvedValue(makeScorecard())
    const view = await mountView(ScorecardView, ctx)
    expect(card).toHaveBeenCalledWith('c1', 'comp-1', 'round-1')
    expect(view.find('[data-test="platform-readonly"]').exists()).toBe(true)
    expect(view.find('[data-test="scorecard-overlay"]').exists()).toBe(false)
    expect(view.find('[data-test="scorecard-golfer"]').exists()).toBe(false)
  })

  it('shows the club scorecard with overlay and profile links', async () => {
    vi.spyOn(competitionsApi, 'scorecard').mockResolvedValue(makeScorecard({ image: null, image_deleted: true }))
    const ctx = await setupApp('/c/club-1/competitions/comp-1/entries/round-1')
    const w = await mountView(ScorecardView, ctx)
    expect(w.find('[data-test="scorecard-golfer"]').exists()).toBe(true)
    expect(w.find('[data-test="scorecard-no-image"]').text()).toContain('retention')
    expect(w.find('[data-test="position-handicap"]').text()).toBe('T1')
  })
})

describe('PublicLeaderboardView', () => {
  it('renders names and scores only and switches boards', async () => {
    const get = vi.spyOn(publicApi, 'leaderboard').mockResolvedValue({
      club: { name: 'Real Club X' },
      competition: { name: 'Medal', played_on: '2026-05-03', format: 'stroke', holes: 18, default_type: 'handicap' },
      divisions: [{ id: 'd1', name: 'Div 1' }],
      type: 'handicap',
      division_id: null,
      generated_at: '2026-05-03T18:00:00Z',
      rows: [{ position: 1, position_label: '1', tied: false, display_name: 'Ana', division_id: null, status: 'ok', gross: 90, net: 70, points: 0, par_bogey: null, thru: null, to_par: -2, in_progress: false }]
    })
    const ctx = await setupApp('/p/leaderboards/tok_12345678901234567890')
    const w = await mountView(PublicLeaderboardView, ctx)
    expect(w.text()).toContain('Real Club X')
    expect(w.text()).toContain('−2')
    await w.find('[data-test="public-scratch"]').trigger('click')
    await w.find('[data-test="public-division-d1"]').trigger('click')
    expect(get.mock.calls.map((c) => c[1])).toEqual([
      { type: null, division_id: null },
      { type: 'scratch', division_id: null },
      { type: 'scratch', division_id: 'd1' }
    ])
  })

  it('explains revoked links', async () => {
    vi.spyOn(publicApi, 'leaderboard').mockRejectedValue(new Error('404'))
    const ctx = await setupApp('/p/leaderboards/tok_12345678901234567890')
    const w = await mountView(PublicLeaderboardView, ctx)
    expect(w.find('[data-test="public-unavailable"]').exists()).toBe(true)
  })
})
