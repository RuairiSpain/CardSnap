import { describe, expect, it, vi } from 'vitest'
import { nextTick } from 'vue'
import type { ScanDetail } from '@/api/types'
import { competitionsApi } from '@/api/endpoints/competitions'
import { coursesApi } from '@/api/endpoints/courses'
import { scansApi } from '@/api/endpoints/scans'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import GolferPicker from '@/components/GolferPicker.vue'
import ScanImageOverlay from '@/components/ScanImageOverlay.vue'
import ScoreGrid from '@/components/ScoreGrid.vue'
import { useUiStore } from '@/stores/ui'
import { useValidationStore } from '@/stores/validation'
import ValidationView from '@/views/ValidationView.vue'
import { makeCell, makeCompetition, makeCourse, makePlayer, makeScan } from '../../fixtures'
import { flushPromises, mountView, setupApp } from '../../helpers'

async function mountScan(scan: ScanDetail | Error, role: 'owner' | 'staff' = 'owner') {
  const ctx = await setupApp(`/c/club-1/scans/${scan instanceof Error ? 'x' : scan.id}`, { role })
  if (scan instanceof Error) {
    vi.spyOn(scansApi, 'get').mockRejectedValue(scan)
  } else {
    vi.spyOn(scansApi, 'get').mockResolvedValue(scan)
  }
  vi.spyOn(coursesApi, 'list').mockResolvedValue([makeCourse()])
  vi.spyOn(competitionsApi, 'list').mockResolvedValue({ items: [makeCompetition()], next_cursor: null })
  const store = useValidationStore()
  const w = await mountView(ValidationView, ctx)
  return { ctx, w, store }
}

function vm(w: { vm: unknown }) {
  return w.vm as unknown as Record<string, unknown>
}

describe('ValidationView', () => {
  it('renders a scan needing review with flags, warnings and blockers', async () => {
    const scan = makeScan({
      template_status: 'draft',
      duplicate_of_scan_id: 'scan-0',
      warnings: [
        { code: 'duplicate_suspected', player_position: null, detail: null },
        { code: 'marker_signature_missing', player_position: 1, detail: null }
      ],
      cells: [makeCell(), makeCell({ id: 'c2', band: 'amber', hole_number: 2 })],
      players: [
        makePlayer({ reconciles: false, override_reason: null }),
        makePlayer({
          position: 2,
          golfer_id: null,
          golfer: null,
          name_text: null,
          course_handicap: null,
          playing_handicap: null,
          gross_total: null,
          net_total: null,
          points_total: null,
          adjusted_gross_score: null,
          marker_signed: null,
          player_signed: false,
          golfer_candidates: []
        })
      ]
    })
    const { w, store } = await mountScan(scan)
    expect(store.focusedCellId).toBe('c2')
    expect(w.find('[data-test="warnings"]').findAll('li')).toHaveLength(2)
    expect(w.text()).toContain('Player 2')
    expect(w.text()).toContain('Read from card as “J Smith”')
    expect(w.text()).toContain('Link player 2 to a golfer.')
    expect(w.find('[data-test="approve"]').attributes('disabled')).toBeDefined()
    expect(w.find('[data-test="reprocess"]').exists()).toBe(true)
    expect(w.find('[data-test="delete"]').exists()).toBe(true)
    expect(w.find('[data-test="reopen"]').exists()).toBe(false)

    await w.find('[data-test="pane-photo"]').trigger('click')
    expect(w.find('.validation__photo').classes()).not.toContain('is-hidden-mobile')
    await w.find('[data-test="pane-grid"]').trigger('click')
    await w.find('[data-test="next-flagged"]').trigger('click')
    expect(store.focusedCellId).toBe('c2')

    w.findComponent(ScanImageOverlay).vm.$emit('select', 'c1')
    expect(store.focusedCellId).toBe('c1')
    const grid = w.findComponent(ScoreGrid)
    grid.vm.$emit('focus', 'c2')
    grid.vm.$emit('input', 'c2', 'x')
    await flushPromises()
    expect(w.find('[data-test="invalid-cells"]').exists()).toBe(true)
    grid.vm.$emit('restore', 'c2')
    const commit = vi.spyOn(store, 'commitCell').mockImplementation(() => undefined)
    grid.vm.$emit('commit', 'c2')
    expect(commit).toHaveBeenCalled()

    vi.spyOn(store, 'saveOverride').mockResolvedValue(undefined)
    const override = w.find('[data-test="override"]')
    await override.setValue('Card total mis-added')
    await override.trigger('change')
    expect(store.overrides[1]).toBe('Card total mis-added')
    w.unmount()
    expect(store.scan).toBeNull()
  })

  it('updates metadata, player fields and golfer links', async () => {
    const { w, store } = await mountScan(makeScan())
    const meta = vi.spyOn(store, 'updateMeta').mockResolvedValue(undefined)
    const player = vi.spyOn(store, 'updatePlayer').mockResolvedValue(undefined)
    const link = vi.spyOn(store, 'linkGolfer').mockResolvedValue(undefined)
    const create = vi.spyOn(store, 'createAndLinkGolfer').mockResolvedValue(undefined)

    await w.find('[data-test="meta-course"]').setValue('')
    await w.find('[data-test="meta-course"]').setValue('course-1')
    await w.find('[data-test="meta-tee"]').setValue('')
    await w.find('[data-test="meta-tee"]').setValue('tee-1')
    await w.find('[data-test="meta-competition"]').setValue('comp-1')
    await w.find('[data-test="meta-competition"]').setValue('')
    await w.find('[data-test="meta-date"]').setValue('2026-05-02')
    await w.find('[data-test="meta-date"]').setValue('')
    await w.find('[data-test="meta-mode"]').setValue('stableford_points')
    expect(meta.mock.calls.map((c) => c[0])).toEqual([
      { course_id: null, tee_id: null },
      { course_id: 'course-1', tee_id: null },
      { tee_id: null },
      { tee_id: 'tee-1' },
      { competition_id: 'comp-1' },
      { competition_id: null },
      { played_on: '2026-05-02' },
      { played_on: null },
      { score_mode: 'stableford_points' }
    ])

    await w.find('[data-test="player-status"]').setValue('no_return')
    const hi = w.find('[data-test="manual-hi"]')
    await hi.setValue('15.2')
    await hi.trigger('change')
    await hi.setValue('  ')
    await hi.trigger('change')
    await hi.setValue('abc')
    await hi.trigger('change')
    expect(player.mock.calls.map((c) => c[1])).toEqual([{ status: 'no_return' }, { handicap_index: 15.2 }, { handicap_index: null }])
    expect(useUiStore().toasts.at(-1)?.key).toBe('validation.invalidHandicap')
    ;(vm(w).saveHandicap as (p: number) => void)(9)
    expect(player).toHaveBeenLastCalledWith(9, { handicap_index: null })

    const picker = w.findComponent(GolferPicker)
    picker.vm.$emit('link', 'golfer-2')
    picker.vm.$emit('create', 'New Person')
    await flushPromises()
    expect(link).toHaveBeenCalledWith(1, 'golfer-2')
    expect(create).toHaveBeenCalledWith(1, 'New Person')
    expect(useUiStore().toasts.at(-1)?.key).toBe('validation.golferCreated')
  })

  it('approves, rejects and reprocesses', async () => {
    const { w, store } = await mountScan(makeScan())
    const approve = vi.spyOn(store, 'approve').mockResolvedValue(undefined)
    const reject = vi.spyOn(store, 'reject').mockResolvedValue(undefined)
    const reprocess = vi.spyOn(store, 'reprocess').mockResolvedValue(undefined)
    expect(w.find('[data-test="approve"]').attributes('disabled')).toBeUndefined()
    await w.find('[data-test="approve"]').trigger('click')
    await flushPromises()
    expect(approve).toHaveBeenCalled()

    const dialogs = w.findAllComponents(ConfirmDialog)
    await w.find('[data-test="reject"]').trigger('click')
    dialogs[0]!.vm.$emit('cancel')
    await flushPromises()
    expect(dialogs[0]!.props('open')).toBe(false)
    await w.find('[data-test="reject"]').trigger('click')
    await w.find('[data-test="reject-reason"]').setValue('duplicate')
    dialogs[0]!.vm.$emit('confirm')
    await flushPromises()
    expect(reject).toHaveBeenCalledWith('duplicate', null)
    await w.find('[data-test="reject"]').trigger('click')
    await w.find('textarea').setValue(' blurry photo ')
    dialogs[0]!.vm.$emit('confirm')
    await flushPromises()
    expect(reject).toHaveBeenLastCalledWith('duplicate', 'blurry photo')

    await w.find('[data-test="reprocess"]').trigger('click')
    await flushPromises()
    expect(reprocess).toHaveBeenCalled()
  })

  it('deletes and returns to the queue, or stays on failure', async () => {
    const { w, store, ctx } = await mountScan(makeScan())
    const remove = vi.spyOn(store, 'remove').mockRejectedValueOnce(new Error('x')).mockResolvedValue(undefined)
    const dialogs = w.findAllComponents(ConfirmDialog)
    await w.find('[data-test="delete"]').trigger('click')
    dialogs[1]!.vm.$emit('cancel')
    await w.find('[data-test="delete"]').trigger('click')
    dialogs[1]!.vm.$emit('confirm')
    await flushPromises()
    expect(ctx.router.currentRoute.value.name).toBe('validation')
    await w.find('[data-test="delete"]').trigger('click')
    dialogs[1]!.vm.$emit('confirm')
    await flushPromises()
    expect(remove).toHaveBeenCalledTimes(2)
    expect(ctx.router.currentRoute.value.name).toBe('scans')
  })

  it('handles approved, rejected, failed and back-nine scans', async () => {
    const approved = await mountScan(makeScan({ status: 'approved', image: null, image_deleted: true, holes_played: 9, nine: 'back' }))
    expect(approved.w.text()).toContain('The photo has been deleted')
    expect(vm(approved.w).holes).toEqual([10, 11, 12, 13, 14, 15, 16, 17, 18])
    expect(approved.w.find('[data-test="approve"]').exists()).toBe(false)
    expect(approved.w.find('[data-test="delete"]').exists()).toBe(false)
    expect(approved.w.find('[data-test="reprocess"]').exists()).toBe(false)
    const reopen = vi.spyOn(approved.store, 'reopen').mockResolvedValue(undefined)
    await approved.w.find('[data-test="reopen"]').trigger('click')
    expect(reopen).toHaveBeenCalled()
    approved.w.unmount()

    const front = await mountScan(makeScan({ status: 'auto_approved', holes_played: 9, nine: 'front' }), 'staff')
    expect(vm(front.w).holes).toEqual([1, 2, 3, 4, 5, 6, 7, 8, 9])
    expect(front.w.find('[data-test="reopen"]').exists()).toBe(true)
    front.w.unmount()

    const quality = await mountScan(makeScan({ status: 'rejected', rejected_reason: 'quality_blur' }))
    expect(quality.w.find('[data-test="reprocess"]').exists()).toBe(false)
    expect(quality.w.find('[data-test="reject"]').exists()).toBe(false)
    quality.w.unmount()

    const manual = await mountScan(makeScan({ status: 'rejected', rejected_reason: 'illegible' }))
    expect(manual.w.find('[data-test="reprocess"]').exists()).toBe(true)
    manual.w.unmount()

    const noReason = await mountScan(makeScan({ status: 'rejected', rejected_reason: null }))
    expect(noReason.w.find('[data-test="reprocess"]').exists()).toBe(true)
    noReason.w.unmount()

    const failed = await mountScan(makeScan({ status: 'failed', error_code: 'ocr_failed', players: [], cells: [] }))
    expect(failed.w.text()).toContain('ocr_failed')
    expect(failed.w.find('[data-test="reprocess"]').exists()).toBe(true)
    expect(failed.w.find('[data-test="next-flagged"]').attributes('disabled')).toBeDefined()
    failed.w.unmount()

    const otherCourse = await mountScan(makeScan({ course_id: 'missing', image_deleted: true }))
    expect((otherCourse.w.find('[data-test="meta-tee"]').element as HTMLSelectElement).disabled).toBe(true)
    expect(otherCourse.w.find('[data-test="reprocess"]').exists()).toBe(false)
    otherCourse.w.unmount()
  })

  it('polls while processing and reloads on route change', async () => {
    const { w, ctx, store } = await mountScan(makeScan({ course_id: null }))
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
    store.scan = makeScan({ status: 'processing', course_id: null })
    await nextTick()
    expect(w.find('[data-test="processing"]').exists()).toBe(true)
    const get = vi.mocked(scansApi.get)
    get.mockResolvedValue(makeScan({ status: 'needs_review', course_id: null }))
    await vi.advanceTimersByTimeAsync(3000)
    vi.useRealTimers()
    await flushPromises()
    expect(get).toHaveBeenCalledTimes(2)
    expect(w.find('[data-test="processing"]').exists()).toBe(false)
    await ctx.router.push('/c/club-1/scans/scan-2')
    await flushPromises()
    expect(get).toHaveBeenLastCalledWith('scan-2')
  })

  it('shows load errors', async () => {
    const { w } = await mountScan(new Error('boom'))
    expect(w.find('[data-test="error-banner"]').exists()).toBe(true)
    expect(vm(w).holes).toEqual([])
    expect(vm(w).canReprocess).toBe(false)
    expect(vm(w).canDelete).toBe(false)
  })
})
