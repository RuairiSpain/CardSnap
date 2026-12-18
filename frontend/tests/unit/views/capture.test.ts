import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { competitionsApi } from '@/api/endpoints/competitions'
import { coursesApi } from '@/api/endpoints/courses'
import { clubsApi } from '@/api/endpoints/me'
import { scansApi } from '@/api/endpoints/scans'
import * as image from '@/lib/image'
import { useClubStore } from '@/stores/club'
import type { CaptureRecord } from '@/lib/idb'
import { setCaptureStore, useOfflineQueueStore } from '@/stores/offlineQueue'
import { useScansStore } from '@/stores/scans'
import { useUiStore } from '@/stores/ui'
import CaptureView from '@/views/CaptureView.vue'
import DashboardView from '@/views/DashboardView.vue'
import ScanQueueView from '@/views/ScanQueueView.vue'
import { makeClub, makeCompetition, makeCourse, makeSummary, makeTee, makeUsage } from '../../fixtures'
import { flushPromises, mountView, setupApp } from '../../helpers'

const COUNTS = { uploaded: 0, processing: 2, needs_review: 14, auto_approved: 3, approved: 120, rejected: 1, failed: 0 }

describe('DashboardView', () => {
  it('shows usage, counts, recent scans and open competitions', async () => {
    const ctx = await setupApp()
    vi.spyOn(clubsApi, 'dashboard').mockResolvedValue({
      usage: makeUsage(),
      scan_counts: COUNTS,
      recent_scans: [makeSummary(), makeSummary({ id: 's2', player_names: [], min_band: null })],
      open_competitions: [{ id: 'k1', name: 'Medal', played_on: '2026-05-03', format: 'stroke', status: 'open', entries_count: 1 }]
    })
    useOfflineQueueStore().items = [{ status: 'pending' } as never]
    const w = await mountView(DashboardView, ctx)
    expect(w.find('[data-test="usage-meter"]').exists()).toBe(true)
    expect(w.text()).toContain('120')
    expect(w.text()).toContain('Ana López, J Smith')
    expect(w.text()).toContain('No players read yet')
    expect(w.text()).toContain('1 entry')
    expect(w.find('[data-test="offline-count"]').text()).toBe('1 capture is waiting to upload')
    await w.findAll('.status-count')[2]!.trigger('click')
    expect(useScansStore().filters.status).toEqual(['needs_review'])
    expect(w.find('[data-test="past-due"]').exists()).toBe(false)
  })

  it('shows trial and past-due banners, empty lists and errors', async () => {
    const ctx = await setupApp()
    useClubStore().club = makeClub({ plan_code: 'trial', subscription_status: 'past_due' })
    vi.spyOn(clubsApi, 'dashboard').mockResolvedValueOnce({ usage: makeUsage(), scan_counts: COUNTS, recent_scans: [], open_competitions: [] })
    const w = await mountView(DashboardView, ctx)
    expect(w.find('[data-test="trial-banner"]').exists()).toBe(true)
    expect(w.find('[data-test="past-due"]').exists()).toBe(true)
    expect(w.text()).toContain('No scans yet.')
    expect(w.text()).toContain('No open competitions.')
    const ctx2 = await setupApp()
    vi.spyOn(clubsApi, 'dashboard').mockRejectedValue(new Error('x'))
    const w2 = await mountView(DashboardView, ctx2)
    expect(w2.find('[data-test="error-banner"]').exists()).toBe(true)
  })
})

describe('CaptureView', () => {
  beforeEach(() => {
    const data = new Map<string, CaptureRecord>()
    setCaptureStore({
      put: async (r) => void data.set(r.id, r),
      get: async (id) => data.get(id),
      list: async () => [...data.values()],
      remove: async (id) => void data.delete(id)
    })
  })
  afterEach(() => setCaptureStore(null))

  function analysis(blurry = false, glare = false) {
    const data = new Uint8ClampedArray(10 * 10 * 4)
    for (let i = 0; i < 100; i++) {
      const v = glare ? 255 : blurry ? 128 : (i + Math.floor(i / 10)) % 2 ? 200 : 0
      data.set([v, v, v, 255], i * 4)
    }
    return { data, width: 10, height: 10 } as unknown as ImageData
  }

  async function mountCapture(online = true) {
    Object.defineProperty(navigator, 'onLine', { value: online, configurable: true })
    const ctx = await setupApp('/c/club-1/capture')
    vi.spyOn(coursesApi, 'list').mockResolvedValue([makeCourse({ tees: [makeTee(), makeTee({ id: 'tee-2', name: 'Red' })] })])
    vi.spyOn(competitionsApi, 'list').mockResolvedValue({ items: [makeCompetition({ tee_ids: ['tee-2'] }), makeCompetition({ id: 'k2', tee_ids: [] })], next_cursor: null })
    vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:preview')
    vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => undefined)
    vi.spyOn(image, 'loadImageFromBlob').mockResolvedValue({} as HTMLImageElement)
    const w = await mountView(CaptureView, ctx)
    return { ctx, w }
  }

  async function chooseFile(w: Awaited<ReturnType<typeof mountCapture>>['w'], quality = analysis()) {
    vi.spyOn(image, 'prepareImage').mockResolvedValue({ blob: new Blob(['j'], { type: 'image/jpeg' }), width: 2000, height: 1250, analysis: quality })
    const input = w.find('[data-test="file-input"]')
    Object.defineProperty(input.element, 'files', { value: [new File(['x'], 'card.jpg')], configurable: true })
    await input.trigger('change')
    await flushPromises()
  }

  it('fills pickers from a competition and clears an unknown tee', async () => {
    const { w } = await mountCapture()
    await w.find('[data-test="pick-competition"]').setValue('comp-1')
    await flushPromises()
    expect((w.find('[data-test="pick-tee"]').element as HTMLSelectElement).value).toBe('tee-2')
    await w.find('[data-test="pick-competition"]').setValue('k2')
    await w.find('[data-test="pick-competition"]').setValue('')
    await w.find('[data-test="pick-course"]').setValue('')
    await flushPromises()
    expect((w.find('[data-test="pick-tee"]').element as HTMLSelectElement).value).toBe('')
  })

  it('uploads a good photo immediately when online', async () => {
    const { w } = await mountCapture()
    const flush = vi.spyOn(useOfflineQueueStore(), 'flush').mockResolvedValue({ uploaded: 1, failed: 0 })
    await chooseFile(w)
    expect(w.find('[data-test="quality-ok"]').exists()).toBe(true)
    await w.find('[data-test="use-photo"]').trigger('click')
    await flushPromises()
    expect(useOfflineQueueStore().items).toHaveLength(1)
    expect(useOfflineQueueStore().items[0]?.meta.score_mode).toBe('auto')
    expect(flush).toHaveBeenCalled()
    expect(useUiStore().toasts[0]?.key).toBe('capture.uploaded')
    flush.mockResolvedValueOnce({ uploaded: 0, failed: 1 })
    await chooseFile(w)
    await w.find('[data-test="use-photo"]').trigger('click')
    await flushPromises()
    expect(useUiStore().toasts.at(-1)?.key).toBe('capture.queued')
  })

  it('warns about blur and glare, allows retakes and queues offline', async () => {
    const { w } = await mountCapture(false)
    await chooseFile(w, analysis(true))
    expect(w.find('[data-test="blur-warning"]').exists()).toBe(true)
    await w.find('[data-test="retake"]').trigger('click')
    await chooseFile(w, analysis(false, true))
    expect(w.find('[data-test="glare-warning"]').exists()).toBe(true)
    await w.find('[data-test="use-photo"]').trigger('click')
    await flushPromises()
    expect(useUiStore().toasts[0]?.key).toBe('capture.queuedOffline')
    Object.defineProperty(navigator, 'onLine', { value: true, configurable: true })
  })

  it('ignores an empty file selection and reports unreadable photos', async () => {
    const { w } = await mountCapture()
    const input = w.find('[data-test="file-input"]')
    Object.defineProperty(input.element, 'files', { value: [], configurable: true })
    await input.trigger('change')
    expect(w.find('[data-test="preview"]').exists()).toBe(false)
    vi.spyOn(image, 'prepareImage').mockRejectedValue(new Error('canvas_unsupported'))
    Object.defineProperty(input.element, 'files', { value: [new File(['x'], 'x.jpg')], configurable: true })
    await input.trigger('change')
    await flushPromises()
    expect(w.text()).toContain('The photo could not be read.')
    const click = vi.spyOn(HTMLElement.prototype, 'click').mockImplementation(() => undefined)
    await w.find('[data-test="pick-file"]').trigger('click')
    expect(click).toHaveBeenCalled()
  })

  it('starts the camera, snaps a frame and stops', async () => {
    const stop = vi.fn()
    Object.defineProperty(navigator, 'mediaDevices', {
      value: { getUserMedia: vi.fn(async () => Object.assign(new MediaStream(), { getTracks: () => [{ stop }] })) },
      configurable: true
    })
    vi.spyOn(HTMLMediaElement.prototype, 'play').mockResolvedValue(undefined)
    const { w } = await mountCapture()
    await w.find('[data-test="start-camera"]').trigger('click')
    await flushPromises()
    expect(w.find('.capture__guide').exists()).toBe(true)
    await w.find('input[type="range"]').setValue(1.4)
    vi.spyOn(image, 'prepareImage').mockResolvedValue({ blob: new Blob(['j']), width: 2000, height: 1250, analysis: analysis() })
    await w.find('[data-test="snap"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-test="preview"]').exists()).toBe(true)
    await w.find('[data-test="retake"]').trigger('click')
    await w.find('[data-test="stop-camera"]').trigger('click')
    expect(stop).toHaveBeenCalled()
    w.unmount()
  })

  it('shows camera errors', async () => {
    Object.defineProperty(navigator, 'mediaDevices', {
      value: { getUserMedia: vi.fn(async () => Promise.reject(Object.assign(new Error('no'), { name: 'NotAllowedError' }))) },
      configurable: true
    })
    const { w } = await mountCapture()
    await w.find('[data-test="start-camera"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-test="camera-error"]').text()).toContain('Camera access was denied')
  })

  it('reports queue errors', async () => {
    const { w } = await mountCapture()
    vi.spyOn(useOfflineQueueStore(), 'enqueue').mockRejectedValue(new Error('x'))
    await chooseFile(w)
    await w.find('[data-test="use-photo"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-test="error-banner"]').exists()).toBe(true)
  })
})

describe('ScanQueueView', () => {
  async function mountQueue() {
    const ctx = await setupApp('/c/club-1/scans')
    vi.spyOn(coursesApi, 'list').mockResolvedValue([makeCourse()])
    vi.spyOn(scansApi, 'counts').mockResolvedValue(COUNTS)
    vi.spyOn(competitionsApi, 'list').mockResolvedValue({ items: [makeCompetition()], next_cursor: null })
    return ctx
  }

  it('lists scans with filters, warnings and paging', async () => {
    const ctx = await mountQueue()
    const list = vi
      .spyOn(scansApi, 'list')
      .mockResolvedValueOnce({ items: [makeSummary(), makeSummary({ id: 's2', thumbnail_url: null, min_band: null, warning_codes: [], player_names: [] })], next_cursor: 'c2' })
      .mockResolvedValue({ items: [makeSummary({ id: 's3' })], next_cursor: null })
    const w = await mountView(ScanQueueView, ctx)
    expect(w.findAll('[data-test="scan-link"]')).toHaveLength(2)
    expect(w.text()).toContain('1 warning')
    expect(w.text()).toContain('No players read yet')
    expect(w.find('[data-test="filter-needs_review"]').attributes('aria-pressed')).toBe('true')
    await w.find('[data-test="load-more"]').trigger('click')
    await flushPromises()
    expect(w.findAll('[data-test="scan-link"]')).toHaveLength(3)
    await w.find('[data-test="filter-failed"]').trigger('click')
    await flushPromises()
    expect(list.mock.calls.at(-1)?.[0]?.status).toEqual(['needs_review', 'failed'])
    await w.find('[data-test="scan-q"]').setValue('Ana')
    await w.find('form.filters').trigger('submit')
    await flushPromises()
    expect(list.mock.calls.at(-1)?.[0]?.q).toBe('Ana')
    await w.find('form.filters .btn:not(.btn--primary)').trigger('click')
    await flushPromises()
    expect(useScansStore().filters.q).toBe('')
  })

  it('shows the empty state and the offline pending list with retry/delete', async () => {
    const ctx = await mountQueue()
    vi.spyOn(scansApi, 'list').mockResolvedValue({ items: [], next_cursor: null })
    const queue = useOfflineQueueStore()
    queue.items = [
      { id: 'q1', clubId: 'club-1', createdAt: 0, status: 'failed', attempts: 2, lastError: { code: 'trial_limit_reached', requestId: 'r1' } } as never,
      { id: 'q2', clubId: 'club-1', createdAt: 0, status: 'pending', attempts: 0, lastError: { code: 'network_error', requestId: null } } as never,
      { id: 'q3', clubId: 'other', createdAt: 0, status: 'pending', attempts: 0, lastError: null } as never
    ]
    const retry = vi.spyOn(queue, 'retry').mockResolvedValue({ uploaded: 0, failed: 0 })
    const remove = vi.spyOn(queue, 'remove').mockResolvedValue(undefined)
    const w = await mountView(ScanQueueView, ctx)
    expect(w.find('[data-test="no-scans"]').exists()).toBe(true)
    expect(w.findAll('[data-test="offline-item"]')).toHaveLength(2)
    expect(w.text()).toContain('2 attempts')
    expect(w.text()).toContain('Reference: r1')
    await w.find('[data-test="offline-retry"]').trigger('click')
    await w.find('[data-test="offline-delete"]').trigger('click')
    expect(retry).toHaveBeenCalledWith('q1')
    expect(remove).toHaveBeenCalledWith('q1')
  })

  it('shows load errors', async () => {
    const ctx = await mountQueue()
    vi.spyOn(scansApi, 'list').mockRejectedValue(new Error('x'))
    const w = await mountView(ScanQueueView, ctx)
    expect(w.find('[data-test="error-banner"]').exists()).toBe(true)
  })
})
