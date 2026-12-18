import { describe, expect, it, vi } from 'vitest'
import { nextTick } from 'vue'
import { competitionsApi } from '@/api/endpoints/competitions'
import { coursesApi } from '@/api/endpoints/courses'
import CompetitionForm from '@/components/CompetitionForm.vue'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import LeaderboardTable from '@/components/LeaderboardTable.vue'
import { useClubStore } from '@/stores/club'
import { useCompetitionsStore } from '@/stores/competitions'
import { useScansStore } from '@/stores/scans'
import CompetitionDetailView from '@/views/CompetitionDetailView.vue'
import CompetitionPrintView from '@/views/CompetitionPrintView.vue'
import CompetitionsView from '@/views/CompetitionsView.vue'
import { makeClub, makeCompetition, makeCourse, makeLeaderboard } from '../../fixtures'
import { flushPromises, mountView, setupApp } from '../../helpers'

const DIVISIONS = [
  { id: 'd1', name: 'Division 1', min_handicap_index: 0, max_handicap_index: 18, sort_order: 0 },
  { name: 'Unsaved', min_handicap_index: 18, max_handicap_index: 54, sort_order: 1 }
]

describe('CompetitionsView', () => {
  it('lists, filters, pages and creates competitions', async () => {
    const ctx = await setupApp('/c/club-1/competitions')
    vi.spyOn(coursesApi, 'list').mockResolvedValue([makeCourse()])
    const list = vi.spyOn(competitionsApi, 'list').mockResolvedValue({ items: [makeCompetition()], next_cursor: 'n' })
    const store = useCompetitionsStore()
    const w = await mountView(CompetitionsView, ctx)
    expect(w.findAll('[data-test="competitions-table"] tbody tr')).toHaveLength(1)
    await w.find('[data-test="status-filter"]').setValue('closed')
    await flushPromises()
    expect(list.mock.calls.at(-1)?.[0]).toMatchObject({ status: 'closed' })
    const more = vi.spyOn(store, 'loadMore').mockResolvedValue(undefined)
    await w.find('[data-test="load-more"]').trigger('click')
    expect(more).toHaveBeenCalled()

    const create = vi.spyOn(store, 'create').mockRejectedValueOnce(new Error('x')).mockResolvedValue(makeCompetition({ id: 'k9' }))
    await w.find('[data-test="toggle-create"]').trigger('click')
    const form = w.findComponent(CompetitionForm)
    expect(form.props('defaultAllowance')).toBe(95)
    form.vm.$emit('cancel')
    await nextTick()
    expect(w.findComponent(CompetitionForm).exists()).toBe(false)
    await w.find('[data-test="toggle-create"]').trigger('click')
    w.findComponent(CompetitionForm).vm.$emit('submit', { name: 'Medal' })
    await flushPromises()
    expect(w.find('[data-test="error-banner"]').exists()).toBe(true)
    w.findComponent(CompetitionForm).vm.$emit('submit', { name: 'Medal' })
    await flushPromises()
    expect(create).toHaveBeenCalledTimes(2)
    expect(ctx.router.currentRoute.value.params.competitionId).toBe('k9')
  })

  it('hides creation for staff, falls back to 95% allowance and shows empty/errors', async () => {
    const ctx = await setupApp('/c/club-1/competitions', { role: 'staff' })
    vi.spyOn(coursesApi, 'list').mockResolvedValue([])
    vi.spyOn(competitionsApi, 'list').mockResolvedValueOnce({ items: [], next_cursor: null })
    const w = await mountView(CompetitionsView, ctx)
    expect(w.find('[data-test="toggle-create"]').exists()).toBe(false)
    expect(w.find('.empty-state').exists()).toBe(true)

    const ctx2 = await setupApp('/c/club-1/competitions')
    useClubStore().club = null
    vi.spyOn(competitionsApi, 'list').mockRejectedValueOnce(new Error('x'))
    const w2 = await mountView(CompetitionsView, ctx2)
    expect(w2.find('[data-test="error-banner"]').exists()).toBe(true)
    await w2.find('[data-test="toggle-create"]').trigger('click')
    expect(w2.findComponent(CompetitionForm).props('defaultAllowance')).toBe(95)
    useClubStore().club = makeClub({ settings: { ...makeClub().settings, default_allowance_pct: 85 } })
    await nextTick()
    expect(w2.findComponent(CompetitionForm).props('defaultAllowance')).toBe(85)
  })
})

describe('CompetitionDetailView', () => {
  async function mountDetail(competition = makeCompetition({ divisions: DIVISIONS, pending_scans_count: 2 }), role: 'owner' | 'staff' = 'owner') {
    const ctx = await setupApp('/c/club-1/competitions/comp-1', { role })
    vi.spyOn(coursesApi, 'list').mockResolvedValue([makeCourse()])
    vi.spyOn(competitionsApi, 'get').mockResolvedValue(competition)
    vi.spyOn(competitionsApi, 'leaderboard').mockResolvedValue(makeLeaderboard())
    const store = useCompetitionsStore()
    const w = await mountView(CompetitionDetailView, ctx)
    return { ctx, w, store }
  }

  it('shows the leaderboard, divisions and pending scans', async () => {
    const { w, store } = await mountDetail()
    expect(w.find('h1').text()).toBe('Monthly Medal')
    expect(w.findComponent(LeaderboardTable).props('divisions')).toEqual({ d1: 'Division 1' })
    expect(w.find('[data-test="division-all"]').attributes('aria-pressed')).toBe('true')
    const lb = vi.spyOn(store, 'loadLeaderboard').mockResolvedValue(undefined)
    await w.find('[data-test="division-d1"]').trigger('click')
    await w.find('[data-test="division-undefined"]').trigger('click')
    await w.find('[data-test="division-all"]').trigger('click')
    expect(lb.mock.calls.map((c) => c[0])).toEqual(['d1', null, null])
    await w.find('[data-test="pending-scans"] a').trigger('click')
    expect(useScansStore().filters.competition_id).toBe('comp-1')
    expect(w.text()).toContain('2')
    const csv = vi.spyOn(store, 'downloadCsv').mockResolvedValue(undefined)
    await w.find('[data-test="csv"]').trigger('click')
    expect(csv).toHaveBeenCalled()
    expect(w.find('[data-test="print"]').attributes('href')).toContain('/print')
    expect(w.find('[data-test="delete"]').exists()).toBe(false)
  })

  it('runs admin actions: close, publish, edit', async () => {
    const { w, store } = await mountDetail()
    const transition = vi.spyOn(store, 'transition').mockResolvedValue(undefined)
    const update = vi.spyOn(store, 'update').mockRejectedValueOnce(new Error('x')).mockResolvedValue(undefined)
    await w.find('[data-test="close"]').trigger('click')
    expect(transition).toHaveBeenLastCalledWith('close')

    const publishDialog = w.findAllComponents(ConfirmDialog)[0]!
    await w.find('[data-test="publish"]').trigger('click')
    publishDialog.vm.$emit('cancel')
    await nextTick()
    expect(publishDialog.props('open')).toBe(false)
    await w.find('[data-test="publish"]').trigger('click')
    publishDialog.vm.$emit('confirm')
    await flushPromises()
    expect(transition).toHaveBeenLastCalledWith('publish')

    await w.find('[data-test="edit"]').trigger('click')
    const form = w.findComponent(CompetitionForm)
    expect(form.props('defaultAllowance')).toBe(95)
    form.vm.$emit('submit', { name: 'X' })
    await flushPromises()
    expect(w.findComponent(CompetitionForm).exists()).toBe(true)
    w.findComponent(CompetitionForm).vm.$emit('submit', { name: 'X' })
    await flushPromises()
    expect(update).toHaveBeenCalledTimes(2)
    expect(w.findComponent(CompetitionForm).exists()).toBe(false)
    await w.find('[data-test="edit"]').trigger('click')
    w.findComponent(CompetitionForm).vm.$emit('cancel')
    await nextTick()
    expect(w.findComponent(CompetitionForm).exists()).toBe(false)
  })

  it('reopens closed competitions and deletes empty ones', async () => {
    const { w, store, ctx } = await mountDetail(makeCompetition({ status: 'closed', entries_count: 0 }))
    expect(w.find('[data-test="pending-scans"]').exists()).toBe(false)
    expect(w.find('[data-test="division-all"]').exists()).toBe(false)
    const transition = vi.spyOn(store, 'transition').mockResolvedValue(undefined)
    await w.find('[data-test="reopen"]').trigger('click')
    expect(transition).toHaveBeenCalledWith('reopen')
    const remove = vi.spyOn(store, 'remove').mockRejectedValueOnce(new Error('x')).mockResolvedValue(undefined)
    const dialog = w.findAllComponents(ConfirmDialog)[1]!
    await w.find('[data-test="delete"]').trigger('click')
    dialog.vm.$emit('cancel')
    await nextTick()
    await w.find('[data-test="delete"]').trigger('click')
    dialog.vm.$emit('confirm')
    await flushPromises()
    expect(ctx.router.currentRoute.value.name).toBe('competition-detail')
    await w.find('[data-test="delete"]').trigger('click')
    dialog.vm.$emit('confirm')
    await flushPromises()
    expect(remove).toHaveBeenCalledTimes(2)
    expect(ctx.router.currentRoute.value.name).toBe('competitions')
  })

  it('hides admin actions for published competitions and staff; shows errors', async () => {
    const published = await mountDetail(makeCompetition({ status: 'published' }))
    expect(published.w.find('[data-test="publish"]').exists()).toBe(false)
    expect(published.w.find('[data-test="edit"]').exists()).toBe(false)
    expect(published.w.find('[data-test="close"]').exists()).toBe(false)
    const staff = await mountDetail(makeCompetition(), 'staff')
    expect(staff.w.find('[data-test="close"]').exists()).toBe(false)
    expect(staff.w.find('[data-test="csv"]').exists()).toBe(true)

    const ctx = await setupApp('/c/club-1/competitions/comp-1')
    vi.spyOn(competitionsApi, 'get').mockRejectedValueOnce(new Error('x'))
    const w = await mountView(CompetitionDetailView, ctx)
    expect(w.find('[data-test="error-banner"]').exists()).toBe(true)
    expect(w.findComponent(LeaderboardTable).exists()).toBe(false)
    useCompetitionsStore().current = makeCompetition()
    await nextTick()
    expect(w.find('.lead').exists()).toBe(true)
  })
})

describe('CompetitionPrintView', () => {
  it('renders overall and division boards and prints', async () => {
    const ctx = await setupApp('/c/club-1/competitions/comp-1/print')
    vi.spyOn(competitionsApi, 'get').mockResolvedValue(makeCompetition({ divisions: DIVISIONS }))
    const leaderboard = vi.spyOn(competitionsApi, 'leaderboard').mockResolvedValue(makeLeaderboard())
    const print = vi.fn()
    Object.defineProperty(window, 'print', { value: print, configurable: true, writable: true })
    const w = await mountView(CompetitionPrintView, ctx)
    expect(leaderboard.mock.calls.map((c) => c[1])).toEqual([null, 'd1'])
    expect(w.findAll('.print-page__section')).toHaveLength(2)
    expect(w.find('.print-page__provisional').exists()).toBe(true)
    expect(w.find('.print-page__club').text()).toBe('Real Club X')
    await w.find('[data-test="print-now"]').trigger('click')
    expect(print).toHaveBeenCalled()
  })

  it('omits the provisional note when published and shows errors', async () => {
    const ctx = await setupApp('/c/club-1/competitions/comp-1/print')
    useClubStore().club = null
    vi.spyOn(competitionsApi, 'get').mockResolvedValueOnce(makeCompetition({ status: 'published' }))
    vi.spyOn(competitionsApi, 'leaderboard').mockResolvedValue(makeLeaderboard())
    const w = await mountView(CompetitionPrintView, ctx)
    expect(w.find('.print-page__provisional').exists()).toBe(false)
    expect(w.findAll('.print-page__section')).toHaveLength(1)

    const ctx2 = await setupApp('/c/club-1/competitions/comp-1/print')
    vi.spyOn(competitionsApi, 'get').mockRejectedValueOnce(new Error('x'))
    const w2 = await mountView(CompetitionPrintView, ctx2)
    expect(w2.find('[data-test="error-banner"]').exists()).toBe(true)
  })
})
