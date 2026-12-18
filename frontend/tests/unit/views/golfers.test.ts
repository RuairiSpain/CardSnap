import { describe, expect, it, vi } from 'vitest'
import { nextTick } from 'vue'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import { MAX_IMPORT_BYTES } from '@/lib/csv'
import { useGolfersStore } from '@/stores/golfers'
import { useUiStore } from '@/stores/ui'
import GolferDetailView from '@/views/GolferDetailView.vue'
import GolfersView from '@/views/GolfersView.vue'
import { makeGolfer, makeRound } from '../../fixtures'
import { flushPromises, mountView, setupApp } from '../../helpers'

const HEADER = 'display_name,first_name,last_name,membership_number,gender,handicap_index,email,aliases'

function setFile(input: Element, files: File[]): void {
  Object.defineProperty(input, 'files', { value: files, configurable: true })
}

describe('GolfersView', () => {
  async function mountList(role: 'owner' | 'staff' = 'owner') {
    const ctx = await setupApp('/c/club-1/golfers', { role })
    const golfers = useGolfersStore()
    const search = vi.spyOn(golfers, 'search').mockImplementation(async () => {
      golfers.items = [
        makeGolfer(),
        makeGolfer({ id: 'g2', membership_number: null, gender: null, active: false }),
        makeGolfer({ id: 'g3', erased: true })
      ]
      golfers.nextCursor = 'n2'
    })
    const w = await mountView(GolfersView, ctx)
    return { ctx, w, golfers, search }
  }

  it('lists, searches and pages golfers', async () => {
    const { w, golfers, search } = await mountList()
    expect(w.findAll('[data-test="golfers-table"] tbody tr')).toHaveLength(3)
    expect(w.text()).toContain('–')
    const more = vi.spyOn(golfers, 'loadMore').mockResolvedValue(undefined)
    await w.find('[data-test="load-more"]').trigger('click')
    expect(more).toHaveBeenCalled()
    await w.find('[data-test="active-only"]').setValue(false)
    expect(search).toHaveBeenCalledTimes(2)
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
    await w.find('[data-test="golfer-q"]').setValue('smi')
    vi.advanceTimersByTime(300)
    vi.useRealTimers()
    expect(search).toHaveBeenCalledTimes(3)
    await w.find('form[role="search"]').trigger('submit')
    expect(search).toHaveBeenCalledTimes(4)
    w.unmount()
  })

  it('creates golfers with validation', async () => {
    const { w, golfers } = await mountList()
    const create = vi.spyOn(golfers, 'create').mockRejectedValueOnce(new Error('x')).mockResolvedValue(makeGolfer())
    await w.find('[data-test="toggle-create"]').trigger('click')
    await w.find('[data-test="new-name"]').setValue(' Ana ')
    await w.find('[data-test="new-hi"]').setValue('abc')
    await w.find('[data-test="golfer-create"]').trigger('submit')
    expect(create).not.toHaveBeenCalled()
    expect(useUiStore().toasts.at(-1)?.key).toBe('golfers.invalidHandicap')
    await w.find('[data-test="new-hi"]').setValue('+1.5')
    await w.find('[data-test="golfer-create"]').trigger('submit')
    await flushPromises()
    expect(w.find('[data-test="golfer-create"] [data-test="error-banner"]').exists()).toBe(true)
    await w.find('[data-test="new-hi"]').setValue('')
    await w.find('[data-test="golfer-create"]').trigger('submit')
    await flushPromises()
    expect(create.mock.calls.map((c) => c[0].handicap_index)).toEqual([-1.5, null])
    expect(create.mock.calls[1]?.[0]).toMatchObject({ display_name: 'Ana', membership_number: null, email: null, gender: 'unspecified' })
    expect(w.find('[data-test="golfer-create"]').exists()).toBe(false)
    expect(useUiStore().toasts.at(-1)?.key).toBe('golfers.created')
    await w.find('[data-test="toggle-create"]').trigger('click')
    const inputs = w.findAll('[data-test="golfer-create"] input')
    await inputs[0]!.setValue('Bo')
    await inputs[1]!.setValue(' 77 ')
    await w.find('[data-test="golfer-create"] input[type="email"]').setValue(' bo@example.test ')
    await w.find('[data-test="golfer-create"]').trigger('submit')
    await flushPromises()
    expect(create.mock.calls[2]?.[0]).toMatchObject({ membership_number: '77', email: 'bo@example.test' })
  })

  it('previews and runs CSV imports', async () => {
    const { w, golfers, search } = await mountList()
    const importCsv = vi
      .spyOn(golfers, 'importCsv')
      .mockRejectedValueOnce(new Error('x'))
      .mockResolvedValueOnce({ created: 2, updated: 1, errors: [{ line: 3, code: 'handicap_invalid' }] })
      .mockResolvedValueOnce({ created: 1, updated: 0, errors: [] })
    const input = w.find('[data-test="import-file"]')
    setFile(input.element, [])
    await input.trigger('change')
    await flushPromises()
    expect(w.find('[data-test="import-preview"]').exists()).toBe(false)

    const big = new File(['x'], 'big.csv')
    Object.defineProperty(big, 'size', { value: MAX_IMPORT_BYTES + 1 })
    setFile(input.element, [big])
    await input.trigger('change')
    await flushPromises()
    expect(w.find('[data-test="import"] .alert--error').exists()).toBe(true)
    expect(w.find('[data-test="import-preview"]').exists()).toBe(false)

    setFile(input.element, [new File(['name,extra\nAna,1\n'], 'bad.csv')])
    await input.trigger('change')
    await flushPromises()
    expect(w.find('[data-test="import-run"]').attributes('disabled')).toBeDefined()
    expect(w.findAll('[data-test="import"] .alert')).toHaveLength(2)

    const good = new File([`${HEADER}\nAna,,,,,,,\nBo,,,,,,,\n`], 'good.csv')
    setFile(input.element, [good])
    await input.trigger('change')
    await flushPromises()
    expect(w.find('[data-test="import-preview"]').text()).toContain('2')
    await w.find('[data-test="import-run"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-test="import-result"]').exists()).toBe(false)
    await w.find('[data-test="import-run"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-test="import-result"]').findAll('li')).toHaveLength(1)
    await w.find('[data-test="import-run"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-test="import-result"] ul').exists()).toBe(false)
    expect(importCsv).toHaveBeenCalledWith(good)
    expect(search).toHaveBeenCalledTimes(3)
  })

  it('hides import for staff and shows the empty state and errors', async () => {
    const ctx = await setupApp('/c/club-1/golfers', { role: 'staff' })
    vi.spyOn(useGolfersStore(), 'search').mockRejectedValue(new Error('x'))
    const w = await mountView(GolfersView, ctx)
    expect(w.find('[data-test="import"]').exists()).toBe(false)
    expect(w.find('.empty-state').exists()).toBe(true)
    expect(w.find('[data-test="error-banner"]').exists()).toBe(true)
  })
})

describe('GolferDetailView', () => {
  async function mountDetail(golfer = makeGolfer(), role: 'owner' | 'staff' = 'owner') {
    const ctx = await setupApp('/c/club-1/golfers/golfer-1', { role })
    const golfers = useGolfersStore()
    vi.spyOn(golfers, 'open').mockImplementation(async () => {
      golfers.current = golfer
      golfers.history = [
        { id: 'h1', handicap_index: 12.4, effective_date: '2026-04-01', source: 'manual', note: 'Start', created_at: '2026-04-01T00:00:00Z' },
        { id: 'h2', handicap_index: 11.9, effective_date: '2026-05-01', source: 'card', note: null, created_at: '2026-05-01T00:00:00Z' }
      ]
      golfers.rounds = [
        makeRound(),
        makeRound({
          id: 'r2',
          status: 'no_return',
          competition_id: 'comp-1',
          gross_total: null,
          net_total: null,
          stableford_points: null,
          adjusted_gross_score: null,
          score_differential: null
        }),
        makeRound({ id: 'r3', gross_total: null })
      ]
      golfers.roundsCursor = 'r'
    })
    const w = await mountView(GolferDetailView, ctx)
    return { ctx, w, golfers }
  }

  it('shows the profile, history and rounds', async () => {
    const { w, golfers } = await mountDetail(makeGolfer({ first_name: null, last_name: null, gender: null, membership_number: null, aliases: [] }))
    expect(w.find('h1').text()).toBe('John Smith')
    expect(w.find('[data-test="current-hi"]').text()).toBe('12.4')
    expect(w.findAll('[data-test="rounds-table"] tbody tr')).toHaveLength(3)
    expect(w.text()).toContain('Start')
    expect(w.findAll('[data-test="alias"]')).toHaveLength(0)
    const more = vi.spyOn(golfers, 'loadMoreRounds').mockResolvedValue(undefined)
    await w.find('[data-test="more-rounds"]').trigger('click')
    expect(more).toHaveBeenCalled()
  })

  it('edits the profile', async () => {
    const { w, golfers } = await mountDetail(
      makeGolfer({ first_name: null, last_name: null, gender: null, membership_number: null, email: 'x@example.test', home_club_name: 'Other' })
    )
    const update = vi.spyOn(golfers, 'update').mockRejectedValueOnce(new Error('x')).mockResolvedValue(undefined)
    await w.find('[data-test="edit-profile"]').trigger('click')
    const form = w.find('[data-test="profile-form"]')
    const inputs = form.findAll('input')
    expect((inputs[4]!.element as HTMLInputElement).value).toBe('x@example.test')
    await form.trigger('submit')
    await flushPromises()
    expect(w.find('[data-test="profile-form"]').exists()).toBe(true)
    await inputs[1]!.setValue(' John ')
    await inputs[2]!.setValue(' Smith ')
    await inputs[3]!.setValue(' 9 ')
    await inputs[4]!.setValue(' ')
    await inputs[5]!.setValue(' ')
    await form.trigger('submit')
    await flushPromises()
    expect(update.mock.calls[1]?.[0]).toEqual({
      display_name: 'John Smith',
      first_name: 'John',
      last_name: 'Smith',
      membership_number: '9',
      gender: 'unspecified',
      email: null,
      home_club_name: null,
      active: true
    })
    expect(w.find('[data-test="profile-form"]').exists()).toBe(false)
    await w.find('[data-test="edit-profile"]').trigger('click')
    await w.find('[data-test="profile-form"] .btn:not(.btn--primary)').trigger('click')
    expect(w.find('[data-test="profile-form"]').exists()).toBe(false)
    golfers.current = null
    ;(w.vm as unknown as { startEdit: () => void }).startEdit()
    await nextTick()
    expect(w.find('[data-test="profile-form"]').exists()).toBe(false)
  })

  it('manages aliases and handicap history', async () => {
    const { w, golfers } = await mountDetail()
    const add = vi.spyOn(golfers, 'addAlias').mockRejectedValueOnce(new Error('x')).mockResolvedValue(undefined)
    const remove = vi.spyOn(golfers, 'removeAlias').mockResolvedValue(undefined)
    const history = vi.spyOn(golfers, 'addHistory').mockRejectedValueOnce(new Error('x')).mockResolvedValue(undefined)

    const aliasForm = w.find('[data-test="alias-input"]').element.closest('form') as HTMLFormElement
    aliasForm.dispatchEvent(new Event('submit'))
    expect(add).not.toHaveBeenCalled()
    await w.find('[data-test="alias-input"]').setValue(' Johnny ')
    aliasForm.dispatchEvent(new Event('submit'))
    await flushPromises()
    expect((w.find('[data-test="alias-input"]').element as HTMLInputElement).value).toBe(' Johnny ')
    aliasForm.dispatchEvent(new Event('submit'))
    await flushPromises()
    expect(add).toHaveBeenLastCalledWith('Johnny')
    expect((w.find('[data-test="alias-input"]').element as HTMLInputElement).value).toBe('')
    await w.find('[data-test="alias"] button').trigger('click')
    expect(remove).toHaveBeenCalledWith('alias-1')

    const historyForm = w.find('[data-test="history-form"]')
    await w.find('[data-test="history-hi"]').setValue('nope')
    await historyForm.trigger('submit')
    expect(useUiStore().toasts.at(-1)?.key).toBe('golfers.invalidHandicap')
    await w.find('[data-test="history-hi"]').setValue('10.1')
    await historyForm.trigger('submit')
    await flushPromises()
    expect((w.find('[data-test="history-hi"]').element as HTMLInputElement).value).toBe('10.1')
    await historyForm.findAll('input')[2]!.setValue(' revised ')
    await historyForm.trigger('submit')
    await flushPromises()
    expect(history.mock.calls[1]?.[0]).toMatchObject({ handicap_index: 10.1, note: 'revised' })
    expect((w.find('[data-test="history-hi"]').element as HTMLInputElement).value).toBe('')
    await w.find('[data-test="history-hi"]').setValue('9')
    await historyForm.trigger('submit')
    await flushPromises()
    expect(history.mock.calls[2]?.[0].note).toBeNull()
  })

  it('exports and erases (GDPR)', async () => {
    const { w, golfers } = await mountDetail()
    const exportData = vi.spyOn(golfers, 'exportData').mockResolvedValue(undefined)
    const erase = vi.spyOn(golfers, 'erase').mockResolvedValue(undefined)
    await w.find('[data-test="export"]').trigger('click')
    expect(exportData).toHaveBeenCalled()
    const dialog = w.findComponent(ConfirmDialog)
    await w.find('[data-test="erase"]').trigger('click')
    dialog.vm.$emit('cancel')
    await nextTick()
    expect(dialog.props('open')).toBe(false)
    await w.find('[data-test="erase"]').trigger('click')
    expect(dialog.props('requireText')).toBe('ERASE')
    dialog.vm.$emit('confirm')
    await flushPromises()
    expect(erase).toHaveBeenCalled()
    expect(useUiStore().toasts.at(-1)?.key).toBe('golfers.erasedToast')
  })

  it('is read-only for erased golfers and staff, and shows load errors', async () => {
    const erased = await mountDetail(makeGolfer({ erased: true, active: false }))
    expect(erased.w.find('[data-test="erased-banner"]').exists()).toBe(true)
    expect(erased.w.find('[data-test="edit-profile"]').exists()).toBe(false)
    expect(erased.w.find('[data-test="alias-input"]').exists()).toBe(false)
    expect(erased.w.find('[data-test="erase"]').exists()).toBe(false)
    expect(erased.w.find('[data-test="export"]').exists()).toBe(true)

    const staff = await mountDetail(makeGolfer(), 'staff')
    expect(staff.w.find('[data-test="gdpr"]').exists()).toBe(false)
    expect(staff.w.find('[data-test="history-form"]').exists()).toBe(false)
    expect(staff.w.find('[data-test="alias"] button').exists()).toBe(false)

    const ctx = await setupApp('/c/club-1/golfers/golfer-1')
    vi.spyOn(useGolfersStore(), 'open').mockRejectedValue(new Error('x'))
    const w = await mountView(GolferDetailView, ctx)
    expect(w.find('[data-test="error-banner"]').exists()).toBe(true)
  })
})
