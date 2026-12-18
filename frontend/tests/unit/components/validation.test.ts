import { mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { describe, expect, it, vi } from 'vitest'
import { golfersApi } from '@/api/endpoints/golfers'
import CellZoom from '@/components/CellZoom.vue'
import GolferPicker from '@/components/GolferPicker.vue'
import ReconciliationBadge from '@/components/ReconciliationBadge.vue'
import ScanImageOverlay from '@/components/ScanImageOverlay.vue'
import ScoreGrid from '@/components/ScoreGrid.vue'
import { makeCell, makePlayer, makeScan } from '../../fixtures'
import { flushPromises } from '../../helpers'

const pinia = () => ({ global: { plugins: [createPinia()] } })

function gridCells() {
  return [
    makeCell({ id: 'p1h1', player_position: 1, hole_number: 1, band: 'red' }),
    makeCell({ id: 'p1h2', player_position: 1, hole_number: 2, corrected: true }),
    makeCell({ id: 'p1out', player_position: 1, kind: 'out', hole_number: null }),
    makeCell({ id: 'p2h1', player_position: 2, hole_number: 1, band: 'amber' }),
    makeCell({ id: 'p2pts1', player_position: 2, kind: 'points', hole_number: 1 }),
    makeCell({ id: 'p2ptot', player_position: 2, kind: 'points_total', hole_number: null })
  ]
}

function mountGrid(props: Record<string, unknown> = {}) {
  return mount(ScoreGrid, {
    attachTo: document.body,
    props: {
      players: [makePlayer({ position: 1 }), makePlayer({ position: 2, golfer: null, name_text: null })],
      cells: gridCells(),
      holes: [1, 2],
      values: {},
      invalid: {},
      focusedCellId: null,
      editable: true,
      ...props
    }
  })
}

describe('ScoreGrid', () => {
  it('renders a row per player and kind with band icons and labels', () => {
    const w = mountGrid({ values: { p1h1: '4' }, invalid: { p2h1: 'range' } })
    expect(w.findAll('tbody tr')).toHaveLength(3)
    const first = w.find('[data-cell-id="p1h1"]')
    expect((first.element as HTMLInputElement).value).toBe('4')
    expect(first.attributes('aria-label')).toBe('John Smith, Strokes, hole 1')
    expect(w.find('[data-cell-id="p2h1"]').attributes('aria-invalid')).toBe('true')
    expect(w.find('[data-cell-id="p2h1"]').attributes('aria-label')).toBe('Player 2, Strokes, hole 1')
    expect(w.find('[data-cell-id="p1out"]').attributes('aria-label')).toBe('John Smith, Strokes, Out')
    expect(w.find('[data-cell-id="p2ptot"]').attributes('aria-label')).toBe('Player 2, Points, Points total')
    expect(w.findAll('.band-icon').length).toBe(5)
    expect(w.text()).toContain('Par')
  })

  it('emits focus, input, commit and restore', async () => {
    const w = mountGrid()
    const input = w.find('[data-cell-id="p1h1"]')
    await input.trigger('focus')
    await input.setValue('6')
    await input.trigger('blur')
    await input.trigger('keydown', { key: 'Escape' })
    expect(w.emitted('focus')?.[0]).toEqual(['p1h1'])
    expect(w.emitted('input')?.[0]).toEqual(['p1h1', '6'])
    expect(w.emitted('commit')?.[0]).toEqual(['p1h1'])
    expect(w.emitted('restore')?.[0]).toEqual(['p1h1'])
  })

  it('navigates with Tab and Enter, skipping missing cells', async () => {
    const w = mountGrid()
    await w.find('[data-cell-id="p1h2"]').trigger('keydown', { key: 'Tab' })
    expect(w.emitted('focus')?.at(-1)).toEqual(['p1out'])
    await w.find('[data-cell-id="p1h1"]').trigger('keydown', { key: 'Enter' })
    expect(w.emitted('focus')?.at(-1)).toEqual(['p2h1'])
    await w.find('[data-cell-id="p2pts1"]').trigger('keydown', { key: 'Tab' })
    expect(w.emitted('focus')?.at(-1)).toEqual(['p2ptot'])
  })

  it('focuses the input when the focused cell changes', async () => {
    const w = mountGrid()
    await w.setProps({ focusedCellId: 'p2h1' })
    await flushPromises()
    expect(document.activeElement?.getAttribute('data-cell-id')).toBe('p2h1')
    await w.setProps({ focusedCellId: 'missing' })
    await w.setProps({ focusedCellId: null })
    await w.setProps({ focusedCellId: 'p2h1' })
    expect(document.activeElement?.getAttribute('data-cell-id')).toBe('p2h1')
  })

  it('is read-only when not editable and handles players without holes', () => {
    const w = mountGrid({ editable: false, players: [makePlayer({ holes: [] })] })
    expect(w.find('[data-cell-id="p1h1"]').attributes('readonly')).toBeDefined()
    const empty = mount(ScoreGrid, { props: { players: [], cells: [], holes: [1], values: {}, invalid: {}, focusedCellId: null, editable: true } })
    expect(empty.findAll('tbody tr')).toHaveLength(0)
  })
})

describe('ScanImageOverlay', () => {
  const image = { url: 'https://img.test/a.jpg', width: 2000, height: 1000, expires_at: 'x' }

  it('draws polygons by band once measured and emits selections', async () => {
    let onload: (() => void) | null = null
    const original = window.Image
    ;(window as unknown as { Image: unknown }).Image = class {
      crossOrigin = ''
      set src(_v: string) {
        queueMicrotask(() => onload?.())
      }
      set onload(fn: () => void) {
        onload = fn
      }
      set onerror(_fn: () => void) {}
    }
    Object.defineProperty(HTMLElement.prototype, 'clientWidth', { configurable: true, get: () => 1000 })
    const cells = [makeCell({ id: 'a', band: 'amber' }), makeCell({ id: 'g', band: 'green' }), makeCell({ id: 'n', polygon: null })]
    const w = mount(ScanImageOverlay, { props: { image, cells, focusedCellId: 'a' } })
    await flushPromises()
    expect(w.emitted('scale')?.[0]).toEqual([0.5])
    expect(w.find('[data-konva="VStage"]').attributes('data-config')).toBe('{"width":1000,"height":500}')
    expect(w.find('[data-konva="VImage"]').exists()).toBe(true)
    const lines = w.findAllComponents({ name: 'VLine' })
    expect(lines).toHaveLength(2)
    expect(lines[0]!.props('config')).toMatchObject({ stroke: '#0D47A1', strokeWidth: 3, closed: true })
    expect(lines[1]!.props('config')).toMatchObject({ stroke: '#2E7D32', strokeWidth: 1 })
    expect(w.findAllComponents({ name: 'VText' })[0]!.props('config')).toMatchObject({ text: '!' })
    expect(w.findAllComponents({ name: 'VText' })[1]!.props('config')).toMatchObject({ text: '' })
    lines[0]!.vm.$emit('click')
    lines[1]!.vm.$emit('tap')
    expect(w.emitted('select')).toEqual([['a'], ['g']])
    window.dispatchEvent(new Event('resize'))
    w.unmount()
    delete (HTMLElement.prototype as unknown as Record<string, unknown>).clientWidth
    ;(window as unknown as { Image: unknown }).Image = original
  })

  it('shows an error when the photo fails and waits for a width', async () => {
    let onerror: (() => void) | null = null
    const original = window.Image
    ;(window as unknown as { Image: unknown }).Image = class {
      crossOrigin = ''
      set src(_v: string) {
        queueMicrotask(() => onerror?.())
      }
      set onload(_fn: () => void) {}
      set onerror(fn: () => void) {
        onerror = fn
      }
    }
    const w = mount(ScanImageOverlay, { props: { image, cells: [], focusedCellId: null } })
    expect(w.find('[data-konva="VStage"]').exists()).toBe(false)
    await flushPromises()
    expect(w.text()).toContain('could not be loaded')
    ;(w.vm as unknown as { measure: () => void }).measure()
    ;(window as unknown as { Image: unknown }).Image = original
  })
})

describe('CellZoom', () => {
  const image = { url: 'https://img.test/a.jpg', width: 1000, height: 1000, expires_at: 'x' }

  it('prompts to select a cell', () => {
    expect(mount(CellZoom, { ...pinia(), props: { image, cell: null } }).text()).toContain('Select a cell')
  })

  it('shows a 3× crop with read values', () => {
    const w = mount(CellZoom, { ...pinia(), props: { image, cell: makeCell({ ocr_value: null, original_value: '' }) } })
    const crop = w.find('.cell-zoom__crop')
    expect(crop.attributes('style')).toContain('width: 480px')
    expect(crop.attributes('style')).toContain('background-position: -1110px -1110px')
    expect(w.text()).toContain('95%')
    expect(w.text()).toContain('–')
  })

  it('explains when there is no crop', () => {
    expect(mount(CellZoom, { ...pinia(), props: { image: null, cell: makeCell() } }).text()).toContain('No position on the photo')
    expect(mount(CellZoom, { ...pinia(), props: { image, cell: makeCell({ polygon: null }) } }).text()).toContain('No position')
  })
})

describe('GolferPicker', () => {
  it('shows the linked golfer, candidates and emits link/unlink', async () => {
    const w = mount(GolferPicker, { ...pinia(), props: { player: makePlayer(), disabled: false } })
    expect(w.text()).toContain('John Smith')
    expect(w.text()).toContain('#1043')
    expect(w.find('[data-test="candidate"]').attributes('aria-pressed')).toBe('true')
    await w.find('[data-test="unlink"]').trigger('click')
    await w.find('[data-test="candidate"]').trigger('click')
    expect(w.emitted('link')).toEqual([[null], ['golfer-1']])
  })

  it('searches with a debounce and links results', async () => {
    vi.useFakeTimers()
    const match = vi.spyOn(golfersApi, 'match').mockResolvedValue([
      { golfer_id: 'g2', display_name: 'Jane Smith', membership_number: '7', handicap_index: -1.5, score: 0.8 },
      { golfer_id: 'g3', display_name: 'Joe Bloggs', membership_number: null, handicap_index: null, score: 0.5 }
    ])
    const player = makePlayer({ golfer: null, golfer_id: null, golfer_candidates: [], name_text: null })
    const w = mount(GolferPicker, { ...pinia(), props: { player, disabled: false } })
    expect(w.text()).toContain('Not linked to a golfer')
    const search = w.find('[data-test="golfer-search"]')
    await search.setValue('J')
    await vi.advanceTimersByTimeAsync(300)
    expect(match).not.toHaveBeenCalled()
    await search.setValue('Jane')
    await vi.advanceTimersByTimeAsync(300)
    await flushPromises()
    expect(match).toHaveBeenCalledWith('Jane', 5)
    expect(w.findAll('[data-test="result"]')).toHaveLength(2)
    expect(w.text()).toContain('+1.5')
    await w.find('[data-test="result"]').trigger('click')
    expect(w.emitted('link')).toEqual([['g2']])
    w.unmount()
    vi.useRealTimers()
  })

  it('shows search failures', async () => {
    vi.useFakeTimers()
    vi.spyOn(golfersApi, 'match').mockRejectedValue(new Error('x'))
    const w = mount(GolferPicker, { ...pinia(), props: { player: makePlayer(), disabled: false } })
    await w.find('[data-test="golfer-search"]').setValue('John')
    await vi.advanceTimersByTimeAsync(300)
    await flushPromises()
    expect(w.text()).toContain('Cannot reach the server')
    vi.useRealTimers()
  })

  it('creates a new golfer from the card name', async () => {
    const w = mount(GolferPicker, { ...pinia(), props: { player: makePlayer(), disabled: false } })
    await w.find('[data-test="create-toggle"]').trigger('click')
    expect((w.find('[data-test="create-name"]').element as HTMLInputElement).value).toBe('J Smith')
    await w.find('[data-test="create-name"]').setValue('  ')
    await w.find('form').trigger('submit')
    expect(w.emitted('create')).toBeUndefined()
    await w.find('[data-test="create-name"]').setValue('Johnny Smith')
    await w.find('form').trigger('submit')
    expect(w.emitted('create')).toEqual([['Johnny Smith']])
    await w.find('[data-test="create-toggle"]').trigger('click')
    await w.find('form button[type="button"]').trigger('click')
    expect(w.find('form').exists()).toBe(false)
  })
})

describe('ReconciliationBadge', () => {
  it('shows each state with issues', () => {
    expect(mount(ReconciliationBadge, { props: { player: makePlayer(), overrideReason: '' } }).text()).toContain('Totals reconcile')
    const mismatch = makePlayer({ reconciles: false, reconciliation_issues: ['out_mismatch'] })
    const w = mount(ReconciliationBadge, { props: { player: mismatch, overrideReason: '' } })
    expect(w.text()).toContain('Totals do not reconcile')
    expect(w.text()).toContain('Out total differs from holes 1–9')
    expect(mount(ReconciliationBadge, { props: { player: mismatch, overrideReason: 'Marker error' } }).text()).toContain('override given')
    expect(mount(ReconciliationBadge, { props: { player: makePlayer({ status: 'no_return' }), overrideReason: '' } }).text()).toContain('Not checked')
  })

  it('uses the scan fixture without throwing', () => {
    expect(makeScan().players).toHaveLength(1)
  })
})
