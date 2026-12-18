import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { competitionsApi } from '@/api/endpoints/competitions'
import { feedbackApi } from '@/api/endpoints/feedback'
import type { DashboardGroupRow } from '@/api/types'
import Breadcrumbs from '@/components/Breadcrumbs.vue'
import FeedbackDialog from '@/components/FeedbackDialog.vue'
import FeedbackList from '@/components/FeedbackList.vue'
import FeedbackPrompt from '@/components/FeedbackPrompt.vue'
import KpiCard from '@/components/KpiCard.vue'
import LeaderboardPanel from '@/components/LeaderboardPanel.vue'
import LeaderboardTable from '@/components/LeaderboardTable.vue'
import NavBar from '@/components/NavBar.vue'
import RegionTable from '@/components/RegionTable.vue'
import ScorecardGrid from '@/components/ScorecardGrid.vue'
import SharePanel from '@/components/SharePanel.vue'
import TrendChart from '@/components/TrendChart.vue'
import * as download from '@/lib/download'
import { breadcrumbs } from '@/lib/dashboard'
import { useAuthStore } from '@/stores/auth'
import { useCompetitionsStore } from '@/stores/competitions'
import { useFeedbackStore } from '@/stores/feedback'
import { makeCompetition, makeLeaderboard, makeRow, makeScorecard } from '../../fixtures'
import { flushPromises, mountView, setupApp } from '../../helpers'

function groupRow(key: string, cards: number, overrides: Partial<DashboardGroupRow> = {}): DashboardGroupRow {
  return {
    key,
    clubs: 1,
    trial: 0,
    paid: 1,
    churned: 0,
    cards,
    mrr_eur_minor: 6900,
    auto_approve_rate: 0.5,
    avg_confidence: 0.9,
    correction_rate: 0.1,
    responses: 1,
    csat_avg: 4.5,
    csat_pct: 1,
    nps: 50,
    nps_responses: 1,
    ...overrides
  }
}

describe('small dashboard components', () => {
  beforeEach(async () => {
    await setupApp('/admin/dashboard', { platform: true })
  })

  it('renders KPI cards, breadcrumbs and trend charts', async () => {
    const ctx = await setupApp('/admin/dashboard', { platform: true })
    const kpi = await mountView(KpiCard, ctx, { props: { label: 'Cards', value: '12', hint: 'h', tone: 'good' } })
    expect(kpi.classes()).toContain('kpi--good')
    expect(kpi.text()).toContain('12')
    const crumbs = await mountView(Breadcrumbs, ctx, { props: { crumbs: breadcrumbs({ region: 'europe' }) } })
    expect(crumbs.findAll('a')).toHaveLength(1)
    expect(crumbs.find('[aria-current="page"]').exists()).toBe(true)
    const chart = await mountView(TrendChart, ctx, { props: { points: [{ period: '2026-05-01', value: 3 }], label: 'Cards' } })
    expect(chart.findAll('rect.trend__bar')).toHaveLength(1)
    expect(chart.find('svg').attributes('role')).toBe('img')
    const line = await mountView(TrendChart, ctx, { props: { points: [{ period: '2026-05-01', value: 3 }], label: 'Clubs', mode: 'line' } })
    expect(line.find('path.trend__line').exists()).toBe(true)
    const empty = await mountView(TrendChart, ctx, { props: { points: [], label: 'x' } })
    expect(empty.find('svg').exists()).toBe(false)
  })

  it('sorts, drills into and exports region rows', async () => {
    const ctx = await setupApp('/admin/dashboard', { platform: true })
    const rows = [groupRow('europe', 5), groupRow('uk_ireland', 9, { csat_avg: null, nps: null })]
    const w = await mountView(RegionTable, ctx, { props: { rows, kind: 'region' } })
    expect(w.findAll('tbody tr')[0]!.text()).toContain('UK')
    await w.find('[data-test="sort-cards"]').trigger('click')
    expect(w.findAll('tbody tr')[0]!.text()).toContain('Europe')
    await w.find('[data-test="drill-europe"]').trigger('click')
    expect(w.emitted('select')?.[0]).toEqual(['europe'])
    const save = vi.spyOn(download, 'downloadBlob').mockImplementation(() => undefined)
    await w.find('[data-test="export-csv"]').trigger('click')
    expect(save.mock.calls[0]?.[1]).toBe('cardsnap-region.csv')
    const countries = await mountView(RegionTable, ctx, { props: { rows: [groupRow('ES', 1)], kind: 'country', filenameHint: 'europe' } })
    expect(countries.text()).toContain('Spain')
    const none = await mountView(RegionTable, ctx, { props: { rows: [], kind: 'country' } })
    expect(none.find('td.muted').exists()).toBe(true)
  })
})

describe('leaderboard components', () => {
  beforeEach(() => setActivePinia(createPinia()))

  it('switches Scratch/Handicap and divisions and selects rows', async () => {
    const ctx = await setupApp('/c/club-1/competitions/comp-1')
    const leaderboard = makeLeaderboard({ type: 'handicap', rows: [makeRow({ in_progress: true, thru: 5, to_par: -1 })] })
    const divisions = [{ id: 'd1', name: 'Div 1', min_handicap_index: 0, max_handicap_index: 18, sort_order: 0 }]
    const w = await mountView(LeaderboardPanel, ctx, { props: { leaderboard, divisions, type: 'handicap', divisionId: null } })
    expect(w.find('[data-test="board-handicap"]').attributes('aria-selected')).toBe('true')
    await w.find('[data-test="board-scratch"]').trigger('click')
    await w.find('[data-test="division-d1"]').trigger('click')
    await w.find('[data-test="division-all"]').trigger('click')
    expect(w.emitted('change')).toEqual([[{ type: 'scratch', divisionId: null }], [{ type: 'handicap', divisionId: 'd1' }], [{ type: 'handicap', divisionId: null }]])
    expect(w.find('[data-test="thru-round-1"]').text()).toBe('5')
    await w.find('[data-test="row-round-1"]').trigger('click')
    expect(w.emitted('select')?.[0]?.[0]).toMatchObject({ round_id: 'round-1' })
    const plain = await mountView(LeaderboardTable, ctx, { props: { leaderboard: makeLeaderboard() } })
    expect(plain.find('[data-test="row-round-1"]').exists()).toBe(false)
    expect(plain.text()).not.toContain('To par')
  })

  it('renders the scorecard grid with dots, pickups and totals', async () => {
    const ctx = await setupApp('/c/club-1/competitions/comp-1/entries/round-1')
    const w = await mountView(ScorecardGrid, ctx, { props: { card: makeScorecard() } })
    expect(w.findAll('table')).toHaveLength(2)
    expect(w.find('.stroke-dots').text()).toBe('•')
    expect(w.find('[data-test="gross-1"]').classes()).toContain('score--birdie')
    expect(w.find('[data-test="gross-2"]').text()).toBe('–')
    expect(w.find('[data-test="scorecard-total"]').text()).toContain('4')
    const medal = await mountView(ScorecardGrid, ctx, {
      props: { card: makeScorecard({ competition: { ...makeScorecard().competition, format: 'stroke' }, tee: { ...makeScorecard().tee, length_unit: null } }) }
    })
    expect(medal.text()).not.toContain('Gross Stableford')
  })
})

describe('feedback components', () => {
  it('submits a rating with context and escapes comments', async () => {
    const ctx = await setupApp('/c/club-1/dashboard')
    const store = useFeedbackStore()
    const submit = vi.spyOn(store, 'submit').mockResolvedValue({} as never)
    const w = mount(FeedbackDialog, { global: { plugins: [ctx.pinia, ctx.router] }, attachTo: document.body })
    store.openDialog()
    await flushPromises()
    expect(w.find('[role="dialog"]').attributes('aria-modal')).toBe('true')
    expect(w.find('[data-test="feedback-submit"]').attributes('disabled')).toBeDefined()
    await w.find('[data-test="rating-4"]').setValue(true)
    await w.find('[data-test="nps-9"]').setValue(true)
    await w.find('[data-test="feedback-category"]').setValue('accuracy')
    await w.find('[data-test="feedback-comment"]').setValue('  Great  ')
    await w.find('form').trigger('submit')
    await flushPromises()
    expect(submit).toHaveBeenCalledWith(
      expect.objectContaining({ rating: 4, nps: 9, category: 'accuracy', comment: 'Great', route: 'dashboard', locale: 'en' })
    )
    await w.find('[role="dialog"]').trigger('keydown', { key: 'Escape' })
    expect(store.dialogOpen).toBe(false)
    w.unmount()

    const list = await mountView(FeedbackList, ctx, {
      props: {
        items: [{ id: 'f1', club_id: 'c', user_id: 'u', rating: 2, nps: null, category: 'bug', comment: '<img src=x onerror=alert(1)>', route: null, app_version: null, locale: null, status: 'new', created_at: '2026-05-01T00:00:00Z', updated_at: '2026-05-01T00:00:00Z', admin_note: 'n', club_name: 'Club' }],
        showClub: true
      }
    })
    expect(list.find('img').exists()).toBe(false)
    expect(list.find('.feedback-item__comment').text()).toBe('<img src=x onerror=alert(1)>')
    const empty = await mountView(FeedbackList, ctx, { props: { items: [] } })
    expect(empty.text()).toContain('No feedback')
  })

  it('shows and dismisses the gentle prompt', async () => {
    const ctx = await setupApp('/c/club-1/dashboard')
    vi.spyOn(feedbackApi, 'list').mockResolvedValue({ items: [], next_cursor: null, prompt: { approved_scans: 0, last_submitted_at: null } })
    const store = useFeedbackStore()
    store.promptVisible = true
    const w = await mountView(FeedbackPrompt, ctx)
    await w.find('[data-test="feedback-prompt-open"]').trigger('click')
    expect(store.dialogOpen).toBe(true)
    store.promptVisible = true
    await flushPromises()
    await w.find('[data-test="feedback-prompt-dismiss"]').trigger('click')
    expect(store.promptVisible).toBe(false)
  })
})

describe('navigation entries', () => {
  it('shows platform links only to platform staff and the feedback button in a club', async () => {
    const ctx = await setupApp('/c/club-1/dashboard')
    const w = await mountView(NavBar, ctx)
    expect(w.find('[data-test="platform-dashboard-link"]').exists()).toBe(false)
    await w.find('[data-test="feedback-button"]').trigger('click')
    expect(useFeedbackStore().dialogOpen).toBe(true)
    const auth = useAuthStore()
    auth.me = { ...auth.me!, platform_role: 'support' }
    await flushPromises()
    expect(w.find('[data-test="platform-dashboard-link"]').exists()).toBe(true)
    expect(w.find('[data-test="platform-feedback-link"]').exists()).toBe(true)
    expect(w.find('[data-test="platform-link"]').exists()).toBe(false)
  })
})

describe('SharePanel', () => {
  it('creates an expiring link and labels expired and revoked links', async () => {
    const ctx = await setupApp('/c/club-1/competitions/comp-1')
    const store = useCompetitionsStore()
    store.current = makeCompetition({ status: 'published' })
    const base = { id: 'x', competition_id: 'comp-1', created_at: '2026-05-01T09:00:00Z', expires_at: null, revoked_at: null, last_viewed_at: null, view_count: 0, active: true }
    vi.spyOn(competitionsApi, 'shares').mockResolvedValue({
      items: [
        { ...base, id: 'old', active: false, expires_at: '2026-05-02T09:00:00Z' },
        { ...base, id: 'rev', active: false, revoked_at: '2026-05-02T09:00:00Z' }
      ]
    })
    const create = vi
      .spyOn(competitionsApi, 'createShare')
      .mockResolvedValue({ ...base, id: 'new', token: 't0k3n', url: 'https://app.test/p/leaderboards/t0k3n' })
    const w = await mountView(SharePanel, ctx)
    expect(w.find('[data-test="share-state-old"]').text()).toBe('Expired')
    expect(w.find('[data-test="share-state-rev"]').text()).toBe('Revoked')
    await w.find('[data-test="share-expiry"]').setValue('7')
    await w.find('[data-test="share-create"]').trigger('click')
    await flushPromises()
    expect(create).toHaveBeenCalledWith('comp-1', expect.stringMatching(/Z$/))
    expect((w.find('[data-test="share-url"]').element as HTMLInputElement).value).toContain('t0k3n')
    expect(store.shares[0]).not.toHaveProperty('token')
  })
})
