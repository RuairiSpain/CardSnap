import { mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it } from 'vitest'
import type { CompetitionWrite, TeeWrite, TemplateDefinition } from '@/api/types'
import AccuracyReport from '@/components/AccuracyReport.vue'
import BoxEditor from '@/components/BoxEditor.vue'
import CompetitionForm from '@/components/CompetitionForm.vue'
import GridRoleEditor from '@/components/GridRoleEditor.vue'
import HandicapChart from '@/components/HandicapChart.vue'
import HolesTable from '@/components/HolesTable.vue'
import LeaderboardTable from '@/components/LeaderboardTable.vue'
import TeeEditor from '@/components/TeeEditor.vue'
import TemplateCanvas from '@/components/TemplateCanvas.vue'
import { defaultHoles } from '@/lib/course'
import { makeGrid } from '@/lib/geometry'
import { makeCompetition, makeCourse, makeLeaderboard, makeRound, makeRow, makeTee, UUID } from '../../fixtures'
import { flushPromises } from '../../helpers'

const pinia = () => ({ global: { plugins: [createPinia()] } })

function setWidth(width: number) {
  Object.defineProperty(HTMLElement.prototype, 'clientWidth', { configurable: true, get: () => width })
}

afterEach(() => {
  delete (HTMLElement.prototype as unknown as Record<string, unknown>).clientWidth
})

function definition(): TemplateDefinition {
  return {
    schema_version: 1,
    grids: [makeGrid('g1', { x: 0.1, y: 0.2, w: 0.5, h: 0.4 }, 2, 3)],
    fields: [{ id: 'f1', key: 'date', type: 'date', box: { x: 0.7, y: 0.05, w: 0.2, h: 0.05 } }]
  }
}

interface Node {
  x: () => number
  y: () => number
  position: (p: { x: number; y: number }) => void
  getStage: () => Node & { getPointerPosition: () => { x: number; y: number } | null }
}

function node(x = 0, y = 0, pointer: { x: number; y: number } | null = { x: 100, y: 50 }): Node {
  const stage: Node & { getPointerPosition: () => { x: number; y: number } | null } = {
    x: () => x,
    y: () => y,
    position: () => undefined,
    getStage: () => stage,
    getPointerPosition: () => pointer
  }
  return stage
}

describe('TemplateCanvas', () => {
  function mountCanvas(props: Record<string, unknown> = {}) {
    setWidth(1000)
    return mount(TemplateCanvas, {
      ...pinia(),
      attachTo: document.body,
      props: {
        imageUrl: null,
        imageWidth: 2000,
        imageHeight: 1000,
        definition: definition(),
        selection: { kind: 'grid', id: 'g1' },
        tool: 'select',
        disabled: false,
        tees: [],
        ...props
      }
    })
  }

  it('renders grids, dividers, role labels and fields', async () => {
    const w = mountCanvas()
    await flushPromises()
    expect(w.findComponent({ name: 'VStage' }).props('config')).toMatchObject({ width: 1000, height: 500, draggable: false })
    expect(w.findAllComponents({ name: 'VRect' })).toHaveLength(2)
    expect(w.findAllComponents({ name: 'VLine' })).toHaveLength(3)
    const texts = w.findAllComponents({ name: 'VText' }).map((t) => (t.props('config') as { text: string }).text)
    expect(texts).toContain('Hole numbers')
    expect(texts).toContain('Hole 1')
    expect(texts).toContain('Date')
  })

  it('draws a new box with the grid tool and ignores tiny drags', async () => {
    const w = mountCanvas({ tool: 'grid', selection: null })
    await flushPromises()
    const vm = w.vm as unknown as Record<'onMouseDown' | 'onMouseMove' | 'onMouseUp', (e: unknown) => void>
    vm.onMouseDown({ target: node(0, 0, { x: 100, y: 50 }), evt: {} })
    vm.onMouseMove({ target: node(0, 0, { x: 600, y: 300 }), evt: {} })
    await flushPromises()
    expect(w.findAllComponents({ name: 'VRect' }).length).toBe(3)
    vm.onMouseUp({})
    expect(w.emitted('create')?.[0]).toEqual([{ x: 0.1, y: 0.1, w: 0.5, h: 0.5 }])
    vm.onMouseDown({ target: node(0, 0, { x: 100, y: 50 }), evt: {} })
    vm.onMouseMove({ target: node(0, 0, null), evt: {} })
    vm.onMouseUp({})
    expect(w.emitted('create')).toHaveLength(1)
    vm.onMouseMove({ target: node(), evt: {} })
    vm.onMouseUp({})
    vm.onMouseDown({ target: node(0, 0, null), evt: {} })
    vm.onMouseUp({})
    expect(w.emitted('create')).toHaveLength(1)
  })

  it('deselects on empty-stage clicks and ignores clicks when disabled or panning', async () => {
    const w = mountCanvas()
    await flushPromises()
    const vm = w.vm as unknown as Record<'onMouseDown' | 'onMouseUp', (e: unknown) => void>
    const stage = node()
    vm.onMouseDown({ target: stage, evt: {} })
    expect(w.emitted('select')?.[0]).toEqual([null])
    vm.onMouseDown({ target: { ...node(), getStage: () => stage }, evt: {} })
    expect(w.emitted('select')).toHaveLength(1)
    await w.setProps({ disabled: true, tool: 'grid' })
    vm.onMouseDown({ target: stage, evt: {} })
    window.dispatchEvent(new KeyboardEvent('keydown', { code: 'Space' }))
    await flushPromises()
    expect(w.findComponent({ name: 'VStage' }).props('config')).toMatchObject({ draggable: true })
    await w.setProps({ disabled: false })
    vm.onMouseDown({ target: stage, evt: {} })
    vm.onMouseUp({})
    expect(w.emitted('create')).toBeUndefined()
    window.dispatchEvent(new KeyboardEvent('keyup', { code: 'Space' }))
    window.dispatchEvent(new KeyboardEvent('keyup', { code: 'KeyA' }))
    const input = document.createElement('input')
    document.body.appendChild(input)
    input.dispatchEvent(new KeyboardEvent('keydown', { code: 'Space', bubbles: true }))
    window.dispatchEvent(new KeyboardEvent('keydown', { code: 'KeyA' }))
    await flushPromises()
    expect(w.findComponent({ name: 'VStage' }).props('config')).toMatchObject({ draggable: false })
  })

  it('zooms with the wheel and buttons, pans and resets', async () => {
    const w = mountCanvas()
    await flushPromises()
    const vm = w.vm as unknown as Record<'onWheel' | 'onStageDragEnd', (e: unknown) => void> & { zoom: number; offset: { x: number; y: number } }
    let prevented = false
    vm.onWheel({ target: node(), evt: { deltaY: -1, preventDefault: () => (prevented = true) } })
    expect(prevented).toBe(true)
    expect(vm.zoom).toBeCloseTo(1.1, 5)
    vm.onWheel({ target: node(0, 0, null), evt: { deltaY: 1, preventDefault: () => undefined } })
    expect(vm.zoom).toBeCloseTo(1, 5)
    await w.find('[data-test="zoom-in"]').trigger('click')
    await w.find('[data-test="zoom-out"]').trigger('click')
    const stage = node(30, 40)
    vm.onStageDragEnd({ target: stage })
    expect(vm.offset).toEqual({ x: 30, y: 40 })
    vm.onStageDragEnd({ target: { ...node(5, 5), getStage: () => stage } })
    expect(vm.offset).toEqual({ x: 30, y: 40 })
    await w.find('[data-test="zoom-reset"]').trigger('click')
    expect(vm.zoom).toBe(1)
  })

  it('emits divider moves and box moves, locking divider axes', async () => {
    const w = mountCanvas()
    await flushPromises()
    const lines = w.findAllComponents({ name: 'VLine' })
    const positions: { x: number; y: number }[] = []
    const dragged = { ...node(7, 20), position: (p: { x: number; y: number }) => positions.push(p) }
    lines[0]!.vm.$emit('dragmove', { target: dragged })
    lines[0]!.vm.$emit('dragend', { target: dragged })
    expect(w.emitted('divider')?.[0]).toEqual(['g1', 'row', 1, 0.6])
    lines[1]!.vm.$emit('dragmove', { target: dragged })
    lines[1]!.vm.$emit('dragend', { target: { ...node(50, 0), position: () => undefined } })
    expect(w.emitted('divider')?.[1]?.slice(0, 3)).toEqual(['g1', 'col', 1])
    expect(positions[0]).toEqual({ x: 0, y: 20 })
    expect(positions[1]).toEqual({ x: 0, y: 0 })
    expect(positions[2]).toEqual({ x: 7, y: 0 })
    const rects = w.findAllComponents({ name: 'VRect' })
    rects[0]!.vm.$emit('dragend', { target: node(200, 100) })
    expect(w.emitted('move')?.[0]).toEqual(['grid', 'g1', { x: 0.2, y: 0.2, w: 0.5, h: 0.4 }])
    rects[1]!.vm.$emit('dragend', { target: node(700, 25) })
    expect(w.emitted('move')?.[1]?.[0]).toBe('field')
    rects[0]!.vm.$emit('click')
    rects[1]!.vm.$emit('tap')
    rects[0]!.vm.$emit('tap')
    rects[1]!.vm.$emit('click')
    expect(w.emitted('select')).toHaveLength(4)
    const labels = w.findAllComponents({ name: 'VText' })
    labels[0]!.vm.$emit('click')
    labels[2]!.vm.$emit('click')
    expect(w.emitted('roleFocus')?.[0]).toEqual(['g1', 'lines', 0])
    expect(w.emitted('roleFocus')?.[1]).toEqual(['g1', 'positions', 0])
  })

  it('ignores divider drags for unknown grids and lays out holes-down labels', async () => {
    const defn = definition()
    defn.grids[0] = { ...defn.grids[0]!, orientation: 'holes_down' }
    const w = mountCanvas({ definition: defn, imageUrl: 'https://img.test/ref.jpg' })
    await flushPromises()
    const vm = w.vm as unknown as { measure: () => void }
    vm.measure()
    await w.setProps({ definition: { ...defn, grids: [] } })
    expect(w.emitted('divider')).toBeUndefined()
    await w.setProps({ imageUrl: null, imageWidth: 0 })
    expect(w.findComponent({ name: 'VStage' }).props('config')).toMatchObject({ height: 0 })
    w.unmount()
  })

  it('emits nothing for drags on a grid that no longer exists', async () => {
    const w = mountCanvas()
    await flushPromises()
    const vm = w.vm as unknown as { onDividerDragEnd: (e: unknown, id: string, axis: string, index: number) => void }
    vm.onDividerDragEnd({ target: node(0, 10) }, 'missing', 'row', 1)
    expect(w.emitted('divider')).toBeUndefined()
  })
})

describe('TemplateCanvas keyboard', () => {
  it('nudges and resizes the selection with the arrow keys', async () => {
    setWidth(1000)
    const props = {
      imageUrl: null,
      imageWidth: 2000,
      imageHeight: 1000,
      definition: definition(),
      selection: { kind: 'grid' as const, id: 'g1' },
      tool: 'select' as const,
      disabled: false,
      tees: []
    }
    const w = mount(TemplateCanvas, { ...pinia(), props })
    const stage = w.find('[data-test="canvas-stage"]')
    await stage.trigger('keydown', { key: 'ArrowRight' })
    await stage.trigger('keydown', { key: 'ArrowDown', shiftKey: true })
    await stage.trigger('keydown', { key: 'ArrowLeft', altKey: true })
    await stage.trigger('keydown', { key: 'Enter' })
    expect(w.emitted('move')).toEqual([
      ['grid', 'g1', { x: 0.105, y: 0.2, w: 0.5, h: 0.4 }],
      ['grid', 'g1', { x: 0.1, y: 0.225, w: 0.5, h: 0.4 }],
      ['grid', 'g1', { x: 0.1, y: 0.2, w: 0.495, h: 0.4 }]
    ])
    await w.setProps({ selection: { kind: 'field', id: 'missing' } })
    await stage.trigger('keydown', { key: 'ArrowUp' })
    await w.setProps({ selection: null })
    await stage.trigger('keydown', { key: 'ArrowUp' })
    await w.setProps({ selection: { kind: 'field', id: 'f1' }, disabled: true })
    await stage.trigger('keydown', { key: 'ArrowUp' })
    expect(w.emitted('move')).toHaveLength(3)
  })
})

describe('BoxEditor', () => {
  it('selects elements, edits boxes in percent and adds elements without a pointer', async () => {
    const w = mount(BoxEditor, {
      props: { definition: definition(), selection: null, tees: [], disabled: false }
    })
    const select = w.find('[data-test="element-select"]')
    expect(select.findAll('option').map((o) => o.text())).toEqual(['None', 'Grid 1', 'Date'])
    expect(w.find('[data-test="box-form"]').exists()).toBe(false)
    await select.setValue('field:f1')
    await select.setValue('')
    expect(w.emitted('select')).toEqual([[{ kind: 'field', id: 'f1' }], [null]])
    await w.setProps({ selection: { kind: 'grid', id: 'g1' } })
    const inputs = w.findAll('[data-test="box-form"] input')
    expect((inputs[0]?.element as HTMLInputElement).value).toBe('10')
    await inputs[2]?.setValue('30')
    await w.find('[data-test="box-form"]').trigger('submit')
    expect(w.emitted('box')).toEqual([['grid', 'g1', { x: 0.1, y: 0.2, w: 0.3, h: 0.4 }]])
    await w.find('[data-test="add-grid"]').trigger('click')
    await w.find('[data-test="add-field"]').trigger('click')
    expect(w.emitted('add')).toEqual([['grid'], ['field']])
    await w.setProps({ selection: { kind: 'field', id: 'gone' }, disabled: true })
    await w.find('[data-test="box-form"]').trigger('submit')
    expect(w.emitted('box')).toHaveLength(1)
    expect(w.find('[data-test="add-grid"]').exists()).toBe(false)
  })
})

describe('GridRoleEditor', () => {
  const grid = makeGrid('g1', { x: 0, y: 0, w: 1, h: 1 }, 2, 3)

  it('edits roles, shape and orientation', async () => {
    const w = mount(GridRoleEditor, { attachTo: document.body, props: { grid, tees: [{ id: UUID, name: 'White' }], disabled: false } })
    expect(w.text()).toContain('Holes run across')
    expect(w.findAll('select')).toHaveLength(5)
    expect(w.find('select').text()).toContain('Lengths (White)')
    await w.findAll('select')[0]!.setValue('par')
    await w.findAll('select')[2]!.setValue('out')
    expect(w.emitted('role')).toEqual([
      ['lines', 0, 'par'],
      ['positions', 0, 'out']
    ])
    await w.find('[data-test="line-count"]').setValue(4)
    await w.find('[data-test="position-count"]').setValue(13)
    await w.find('form').trigger('submit')
    expect(w.emitted('shape')).toEqual([[4, 13]])
    await w.find('[data-test="line-count"]').setValue(0)
    await w.find('form').trigger('submit')
    await w.find('[data-test="line-count"]').setValue(2)
    await w.find('[data-test="position-count"]').setValue(99)
    await w.find('form').trigger('submit')
    expect(w.emitted('shape')).toHaveLength(1)
    await w.find('[data-test="orientation"]').trigger('click')
    await w.find('[data-test="remove-grid"]').trigger('click')
    expect(w.emitted('orientation')).toHaveLength(1)
    expect(w.emitted('remove')).toHaveLength(1)
    ;(w.vm as unknown as { focusRole: (l: string, i: number) => void }).focusRole('positions', 1)
    expect(document.activeElement?.id).toBe('role-g1-positions-1')
    ;(w.vm as unknown as { focusRole: (l: string, i: number) => void }).focusRole('lines', 99)
  })

  it('resyncs counts when the grid changes', async () => {
    const w = mount(GridRoleEditor, { props: { grid, tees: [], disabled: true } })
    await w.setProps({ grid: makeGrid('g1', { x: 0, y: 0, w: 1, h: 1 }, 5, 7, 'holes_down') })
    expect((w.find('[data-test="line-count"]').element as HTMLInputElement).value).toBe('5')
    expect(w.text()).toContain('Holes run down')
  })
})

describe('HolesTable', () => {
  it('edits pars and stroke indexes and blocks invalid saves', async () => {
    const w = mount(HolesTable, { props: { holes: defaultHoles(9), holesCount: 9, editable: true, busy: false } })
    expect(w.text()).toContain('Out 36 · In 0 · Total 36')
    await w.findAll('input')[0]!.setValue('5')
    expect(w.text()).toContain('Total 37')
    await w.find('[data-test="save-holes"]').trigger('click')
    expect((w.emitted('save')?.[0]?.[0] as { par: number }[])[0]?.par).toBe(5)
    await w.findAll('input')[1]!.setValue('2')
    expect(w.text()).toContain('Stroke indexes must use each number exactly once.')
    expect(w.find('[data-test="save-holes"]').attributes('disabled')).toBeDefined()
    ;(w.vm as unknown as { save: () => void }).save?.()
    expect(w.emitted('save')).toHaveLength(1)
    await w.setProps({ holes: defaultHoles(18), holesCount: 18 })
    expect(w.text()).toContain('In 36')
  })

  it('is read-only when not editable', () => {
    const w = mount(HolesTable, { props: { holes: defaultHoles(9), holesCount: 9, editable: false, busy: false } })
    expect(w.find('[data-test="save-holes"]').exists()).toBe(false)
  })
})

describe('TeeEditor', () => {
  const course = makeCourse({ holes: defaultHoles(9).slice(0, 2) })

  it('edits an existing tee and normalizes optional numbers', async () => {
    const w = mount(TeeEditor, { props: { course, tee: makeTee(), units: 'yards', busy: false } })
    expect(w.text()).toContain('Edit tee White')
    expect(w.text()).toContain('800 yd')
    const inputs = w.findAll('input[type="number"]')
    await inputs[2]!.setValue('36.2')
    await inputs[3]!.setValue('abc')
    await w.find('form').trigger('submit')
    const saved = w.emitted('save')?.[0]?.[0] as TeeWrite
    expect(saved.front9_course_rating).toBe(36.2)
    expect(saved.front9_slope_rating).toBeNull()
    await w.find('[data-test="tee-delete"]').trigger('click')
    expect(w.emitted('remove')).toHaveLength(1)
  })

  it('shows errors for a blank new tee only after submit', async () => {
    const w = mount(TeeEditor, { props: { course, tee: null, units: 'metres', busy: false } })
    expect(w.text()).toContain('New tee')
    expect(w.find('[data-test="tee-errors"]').exists()).toBe(false)
    expect(w.find('[data-test="tee-name"]').attributes('aria-invalid')).toBe('false')
    await w.find('form').trigger('submit')
    expect(w.find('[data-test="tee-errors"]').text()).toContain('name is required.')
    expect(w.find('[data-test="tee-name"]').attributes('aria-invalid')).toBe('true')
    expect(w.emitted('save')).toBeUndefined()
    expect(w.find('[data-test="tee-delete"]').exists()).toBe(false)
    await w.find('[data-test="tee-name"]').setValue('Red')
    const holeInputs = w.findAll('tbody input')
    await holeInputs[1]!.setValue('4')
    await w.find('form').trigger('submit')
    const saved = w.emitted('save')?.[0]?.[0] as { holes: { par_override: number | null }[] }
    expect(saved.holes[0]?.par_override).toBe(4)
    await w.find('button.btn:not(.btn--primary):not(.btn--danger)').trigger('click')
    expect(w.emitted('cancel')).toHaveLength(1)
  })
})

describe('LeaderboardTable', () => {
  it('shows the net column, count-back and division names', () => {
    const rows = [makeRow({ division_id: 'd1' }), makeRow({ round_id: 'r2', position: null, position_label: 'NR', countback: null, countback_decided: false, membership_number: null, division_id: null })]
    const w = mount(LeaderboardTable, { ...pinia(), props: { leaderboard: makeLeaderboard({ rows }), divisions: { d1: 'Div 1' } } })
    expect(w.text()).toContain('Div 1')
    expect(w.text()).toContain('L9 20')
    expect(w.text()).toContain('CB')
    expect(w.find('.is-unranked').text()).toContain('NR')
    expect(w.find('td.is-primary').text()).toBe('72')
  })

  it('switches the primary column by format and handles empty boards', () => {
    const stableford = mount(LeaderboardTable, { ...pinia(), props: { leaderboard: makeLeaderboard({ format: 'stableford' }) } })
    expect(stableford.find('td.is-primary').text()).toBe('38')
    const pb = mount(LeaderboardTable, { ...pinia(), props: { leaderboard: makeLeaderboard({ format: 'par_bogey', rows: [makeRow({ par_bogey: 2 })] }) } })
    expect(pb.find('td.is-primary').text()).toBe('+2')
    const gross = mount(LeaderboardTable, { ...pinia(), props: { leaderboard: makeLeaderboard({ scoring_basis: 'gross', division_id: 'd1', rows: [] }), divisions: { d1: 'A' } } })
    expect(gross.text()).toContain('No approved cards yet.')
    expect(gross.text()).not.toContain('Division')
  })
})

describe('HandicapChart', () => {
  it('renders the HI line and differential points', () => {
    const history = [
      { id: 'h1', handicap_index: 12.4, effective_date: '2026-01-01', source: 'manual' as const, note: null, created_at: 'x' },
      { id: 'h2', handicap_index: 11.9, effective_date: '2026-05-01', source: 'manual' as const, note: null, created_at: 'x' }
    ]
    const w = mount(HandicapChart, { ...pinia(), props: { history, rounds: [makeRound(), makeRound({ id: 'r2', score_differential: null })] } })
    expect(w.find('path').attributes('d')).toMatch(/^M/)
    expect(w.findAll('circle')).toHaveLength(2)
    expect(w.findAll('rect')).toHaveLength(1)
    expect(w.find('svg').attributes('aria-label')).toContain('2 handicap entries and 1 score differentials')
    expect(w.text()).toContain('Differential 6.4')
  })

  it('shows an empty state', () => {
    expect(mount(HandicapChart, { ...pinia(), props: { history: [], rounds: [] } }).text()).toContain('No handicap history')
  })
})

describe('CompetitionForm', () => {
  const courses = [makeCourse(), makeCourse({ id: 'nine', name: 'Nine', holes_count: 9, tees: [] })]

  it('validates and submits a new competition', async () => {
    const w = mount(CompetitionForm, { props: { initial: null, courses, defaultAllowance: 90, busy: false } })
    await w.find('form').trigger('submit')
    expect(w.find('[data-test="comp-errors"]').text()).toContain('Enter a name.')
    expect(w.emitted('submit')).toBeUndefined()
    await w.find('[data-test="comp-name"]').setValue('Medal')
    await w.find('[data-test="tee-tee-1"]').setValue(true)
    await w.find('[data-test="add-division"]').trigger('click')
    const divInputs = w.findAll('fieldset')[1]!.findAll('input')
    await divInputs[0]!.setValue('Div 1')
    await divInputs[1]!.setValue('+2.0')
    await divInputs[2]!.setValue('18')
    await w.find('form').trigger('submit')
    const body = w.emitted('submit')?.[0]?.[0] as CompetitionWrite
    expect(body).toMatchObject({ name: 'Medal', course_id: 'course-1', tee_ids: ['tee-1'], allowance_pct: 90, holes: 18, nine: null })
    expect(body.divisions).toEqual([{ name: 'Div 1', min_handicap_index: -2, max_handicap_index: 18, sort_order: 0 }])
  })

  it('handles nine-hole rounds, tee toggling, invalid ranges and cancel', async () => {
    const w = mount(CompetitionForm, { props: { initial: null, courses, defaultAllowance: 95, busy: false } })
    await w.find('[data-test="comp-name"]').setValue('Nine')
    await w.find('[data-test="tee-tee-1"]').setValue(true)
    await w.find('[data-test="tee-tee-1"]').setValue(false)
    await w.find('[data-test="tee-tee-1"]').setValue(true)
    await w.findAll('select')[3]!.setValue('9')
    expect(w.find('[data-test="comp-nine"]').exists()).toBe(true)
    await w.find('[data-test="comp-nine"]').setValue('back')
    await w.find('[data-test="add-division"]').trigger('click')
    const divInputs = w.findAll('fieldset')[1]!.findAll('input')
    await divInputs[1]!.setValue('20')
    await divInputs[2]!.setValue('')
    const numbers = w.findAll('input[type="number"]')
    await numbers[0]!.setValue(150)
    await numbers[1]!.setValue(9)
    await w.find('form').trigger('submit')
    const errors = w.find('[data-test="comp-errors"]').text()
    expect(errors).toContain('between 0 and 100')
    expect(errors).toContain('PCC')
    expect(errors).toContain('valid handicap range')
    await w.findAll('fieldset')[1]!.find('button').trigger('click')
    await numbers[0]!.setValue(95)
    await numbers[1]!.setValue(0)
    await w.find('form').trigger('submit')
    expect((w.emitted('submit')?.[0]?.[0] as { nine: string }).nine).toBe('back')
    await w.find('[data-test="comp-course"]').setValue('nine')
    expect(w.text()).toContain('This course has no tees yet.')
    await w.find('form').trigger('submit')
    expect(w.find('[data-test="comp-errors"]').text()).toContain('Choose at least one tee.')
    await w.find('.form-actions .btn:not(.btn--primary)').trigger('click')
    expect(w.emitted('cancel')).toHaveLength(1)
  })

  it('pre-fills from an existing competition and copes with no courses', async () => {
    const initial = makeCompetition({ divisions: [{ id: 'd1', name: 'A', min_handicap_index: -10, max_handicap_index: 54, sort_order: 0 }] })
    const w = mount(CompetitionForm, { props: { initial, courses, defaultAllowance: 95, busy: true } })
    expect((w.find('[data-test="comp-name"]').element as HTMLInputElement).value).toBe('Monthly Medal')
    await w.find('form').trigger('submit')
    expect((w.emitted('submit')?.[0]?.[0] as { divisions: { id?: string }[] }).divisions[0]?.id).toBe('d1')
    const empty = mount(CompetitionForm, { props: { initial: null, courses: [], defaultAllowance: 95, busy: false } })
    await empty.find('form').trigger('submit')
    expect(empty.find('[data-test="comp-errors"]').text()).toContain('Choose a course.')
    await empty.find('[data-test="comp-course"]').trigger('change')
  })
})

describe('AccuracyReport', () => {
  it('renders totals and breakdowns', () => {
    const report = {
      scans_reviewed: 410,
      cells_total: 29520,
      cells_corrected: 236,
      cell_accuracy: 0.992,
      auto_approved_scans: 120,
      by_band: { green: { total: 100, corrected: 1 }, red: { total: 0, corrected: 0 } },
      by_kind: { score: { total: 200, corrected: 2 } },
      by_template: [{ template_id: 't', course_name: 'Championship', version: 3, total: 50, corrected: 5 }],
      weekly: [{ week_start: '2026-04-27', cells_total: 10, cells_corrected: 1 }, { week_start: '2026-05-04', cells_total: 0, cells_corrected: 0 }]
    }
    const w = mount(AccuracyReport, { ...pinia(), props: { report } })
    expect(w.text()).toContain('99.2%')
    expect(w.text()).toContain('High confidence')
    expect(w.text()).toContain('Strokes')
    expect(w.text()).toContain('90.0%')
    expect(w.text()).toContain('–')
  })
})
