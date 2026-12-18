import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '@/api/client'
import { templatesApi } from '@/api/endpoints/templates'
import { uploadsApi } from '@/api/endpoints/uploads'
import { SAVE_DEBOUNCE_MS, useTemplatesStore } from '@/stores/templates'
import { makeTemplate } from '../../fixtures'

beforeEach(() => setActivePinia(createPinia()))

async function opened(status: 'draft' | 'active' = 'draft') {
  vi.spyOn(templatesApi, 'get').mockResolvedValue(makeTemplate({ status }))
  const store = useTemplatesStore()
  await store.open('tpl-1')
  return store
}

const BOX = { x: 0.1, y: 0.1, w: 0.5, h: 0.3 }

describe('templates store: editing', () => {
  it('opens a template with a fresh history', async () => {
    const store = await opened()
    expect(store.isDraft).toBe(true)
    expect(store.canUndo).toBe(false)
    expect(store.saveState).toBe('idle')
    expect(store.localErrors).toEqual([])
  })

  it('adds grids and fields, selects them and saves after 1 s', async () => {
    vi.useFakeTimers()
    const store = await opened()
    const save = vi.spyOn(templatesApi, 'save').mockResolvedValue(makeTemplate())
    store.setTool('grid')
    const gridId = store.addGrid(BOX, 8, 13)
    expect(gridId).toBe('g1')
    expect(store.tool).toBe('select')
    expect(store.selectedGrid?.lines).toHaveLength(8)
    expect(store.selectedField).toBeNull()
    const fieldId = store.addField(BOX, 'date', 'date')
    expect(fieldId).toBe('f1')
    expect(store.selectedField?.key).toBe('date')
    expect(store.selectedGrid).toBeNull()
    expect(store.saveState).toBe('pending')
    vi.advanceTimersByTime(SAVE_DEBOUNCE_MS)
    await vi.runAllTimersAsync()
    expect(save).toHaveBeenCalledTimes(1)
    expect(store.saveState).toBe('saved')
    vi.useRealTimers()
  })

  it('edits grid geometry, roles, shape and orientation', async () => {
    const store = await opened()
    vi.spyOn(templatesApi, 'save').mockResolvedValue(makeTemplate())
    const id = store.addGrid(BOX, 2, 3)
    store.addGrid(BOX, 1, 1)
    store.setGridBox(id, { ...BOX, x: 0.2 })
    store.dragDivider(id, 'row', 1, 0.3)
    store.dragDivider(id, 'col', 1, 0.2)
    store.setRole(id, 'lines', 0, 'par')
    store.setRole(id, 'positions', 2, 'out')
    const grid = store.definition.grids[0]!
    expect(grid.box.x).toBe(0.2)
    expect(grid.row_dividers).toEqual([0, 0.3, 1])
    expect(grid.col_dividers[1]).toBe(0.2)
    expect(grid.lines[0]).toBe('par')
    expect(grid.positions[2]).toBe('out')
    store.setShape(id, 3, 3)
    expect(store.definition.grids[0]?.lines).toHaveLength(3)
    store.flipOrientation(id)
    expect(store.definition.grids[0]?.orientation).toBe('holes_down')
    expect(store.definition.grids[1]?.orientation).toBe('holes_across')
  })

  it('edits and removes fields and grids', async () => {
    const store = await opened()
    vi.spyOn(templatesApi, 'save').mockResolvedValue(makeTemplate())
    const fieldId = store.addField(BOX, 'text', 'date')
    store.addField({ ...BOX, y: 0.6 }, 'text', 'marker_name')
    store.updateField(fieldId, { key: 'competition_name' })
    expect(store.definition.fields[0]?.key).toBe('competition_name')
    expect(store.definition.fields[1]?.key).toBe('marker_name')
    store.select({ kind: 'field', id: fieldId })
    store.removeSelected()
    expect(store.definition.fields).toHaveLength(1)
    expect(store.selection).toBeNull()
    const gridId = store.addGrid(BOX, 1, 1)
    store.select({ kind: 'grid', id: gridId })
    store.removeSelected()
    expect(store.definition.grids).toHaveLength(0)
    store.removeSelected()
    expect(store.definition.fields).toHaveLength(1)
  })

  it('undoes and redoes changes', async () => {
    const store = await opened()
    vi.spyOn(templatesApi, 'save').mockResolvedValue(makeTemplate())
    store.redo()
    store.addGrid(BOX, 1, 1)
    expect(store.canUndo).toBe(true)
    store.undo()
    expect(store.definition.grids).toHaveLength(0)
    expect(store.canRedo).toBe(true)
    store.redo()
    expect(store.definition.grids).toHaveLength(1)
    store.redo()
    store.undo()
    store.undo()
    expect(store.definition.grids).toHaveLength(0)
  })

  it('ignores edits on non-draft templates', async () => {
    const store = await opened('active')
    store.addGrid(BOX, 1, 1)
    expect(store.definition.grids).toHaveLength(0)
    store.undo()
    store.redo()
    const save = vi.spyOn(templatesApi, 'save')
    await store.save()
    expect(save).not.toHaveBeenCalled()
  })

  it('does nothing when saving without a template', async () => {
    const save = vi.spyOn(templatesApi, 'save')
    await useTemplatesStore().save()
    expect(save).not.toHaveBeenCalled()
  })
})

describe('templates store: saving and versions', () => {
  it('shows server validation errors from 422 template_definition_invalid', async () => {
    const store = await opened()
    vi.spyOn(templatesApi, 'save')
      .mockRejectedValueOnce(
        new ApiError({ code: 'template_definition_invalid', status: 422, details: { errors: [{ code: 'duplicate_hole', path: 'grids[0].positions[5]' }] } })
      )
      .mockRejectedValueOnce(new ApiError({ code: 'template_definition_invalid', status: 422 }))
      .mockRejectedValueOnce(new Error('network_error'))
    await store.save()
    expect(store.saveState).toBe('error')
    expect(store.serverErrors).toEqual([{ code: 'duplicate_hole', path: 'grids[0].positions[5]' }])
    await store.save()
    expect(store.serverErrors).toEqual([])
    await store.save()
    expect(store.lastError).toBeInstanceOf(Error)
  })

  it('flushes a pending save before activating', async () => {
    vi.useFakeTimers()
    const store = await opened()
    store.list = [makeTemplate({ id: 'old', status: 'active' }), makeTemplate({ id: 'tpl-1' }), makeTemplate({ id: 'arch', status: 'archived' })]
    const save = vi.spyOn(templatesApi, 'save').mockResolvedValue(makeTemplate())
    vi.spyOn(templatesApi, 'activate').mockResolvedValue(makeTemplate({ status: 'active' }))
    store.addGrid(BOX, 1, 1)
    await store.activate()
    expect(save).toHaveBeenCalledTimes(1)
    expect(store.template?.status).toBe('active')
    expect(store.list.map((t) => t.status)).toEqual(['archived', 'active', 'archived'])
    await store.flushSave()
    expect(save).toHaveBeenCalledTimes(1)
    vi.useRealTimers()
  })

  it('clones to a new draft and discards drafts', async () => {
    const store = await opened()
    store.list = [makeTemplate()]
    vi.spyOn(templatesApi, 'clone').mockResolvedValue(makeTemplate({ id: 'tpl-2', version: 4 }))
    const clone = await store.cloneToDraft()
    expect(clone.id).toBe('tpl-2')
    expect(store.list.map((t) => t.id)).toEqual(['tpl-2', 'tpl-1'])
    vi.spyOn(templatesApi, 'remove').mockResolvedValue(undefined)
    await store.discardDraft()
    expect(store.template).toBeNull()
    expect(store.list.map((t) => t.id)).toEqual(['tpl-1'])
  })

  it('loads the version list', async () => {
    vi.spyOn(templatesApi, 'list').mockResolvedValue([makeTemplate()])
    await expect(useTemplatesStore().loadList('course-1')).resolves.toHaveLength(1)
  })

  it('creates manual and auto-layout drafts from a blank card photo', async () => {
    const upload = vi.spyOn(uploadsApi, 'uploadImage').mockResolvedValue('u1')
    const create = vi.spyOn(templatesApi, 'create').mockResolvedValue(makeTemplate({ id: 'm' }))
    const auto = vi.spyOn(templatesApi, 'autoLayout').mockResolvedValue(makeTemplate({ id: 'a', source: 'auto_layout' }))
    const store = useTemplatesStore()
    const blob = new Blob(['x'], { type: 'image/jpeg' })
    await store.createFromImage('course-1', blob, 'manual')
    expect(upload).toHaveBeenCalledWith(blob, 'template_reference', 'course-1')
    expect(create).toHaveBeenCalledWith('course-1', 'u1', null)
    await store.createFromImage('course-1', blob, 'auto')
    expect(auto).toHaveBeenCalledWith('course-1', 'u1')
    expect(store.list.map((t) => t.id)).toEqual(['a', 'm'])
  })
})
