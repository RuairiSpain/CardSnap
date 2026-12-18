import { describe, expect, it, vi } from 'vitest'
import { nextTick } from 'vue'
import { coursesApi } from '@/api/endpoints/courses'
import { templatesApi } from '@/api/endpoints/templates'
import BoxEditor from '@/components/BoxEditor.vue'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import GridRoleEditor from '@/components/GridRoleEditor.vue'
import HolesTable from '@/components/HolesTable.vue'
import TeeEditor from '@/components/TeeEditor.vue'
import TemplateCanvas from '@/components/TemplateCanvas.vue'
import { useCoursesStore } from '@/stores/courses'
import { useTemplatesStore } from '@/stores/templates'
import CourseEditorView from '@/views/CourseEditorView.vue'
import CoursesView from '@/views/CoursesView.vue'
import TemplateEditorView from '@/views/TemplateEditorView.vue'
import { makeCourse, makeTee, makeTemplate } from '../../fixtures'
import { flushPromises, mountView, setupApp } from '../../helpers'

function setFile(input: Element, files: File[]): void {
  Object.defineProperty(input, 'files', { value: files, configurable: true })
}

describe('CoursesView', () => {
  it('lists courses for admins and creates a course', async () => {
    const ctx = await setupApp('/c/club-1/courses')
    const list = vi
      .spyOn(coursesApi, 'list')
      .mockResolvedValue([makeCourse(), makeCourse({ id: 'c2', name: 'Old', tees: [], active_template_id: null, archived: true })])
    const create = vi.spyOn(coursesApi, 'create').mockRejectedValueOnce(new Error('x')).mockResolvedValue(makeCourse({ id: 'c3' }))
    const w = await mountView(CoursesView, ctx)
    expect(w.findAll('[data-test="course-link"]')).toHaveLength(2)
    expect(w.text()).toContain('–')
    await w.find('[data-test="include-archived"]').setValue(true)
    await flushPromises()
    expect(list).toHaveBeenLastCalledWith(true)

    await w.find('[data-test="course-name"]').setValue('  New course ')
    await w.find('select').setValue('9')
    await w.find('[data-test="course-create"]').trigger('submit')
    await flushPromises()
    expect(w.findAll('[data-test="error-banner"]')).toHaveLength(1)
    expect(ctx.router.currentRoute.value.name).toBe('courses')
    await w.find('[data-test="course-create"]').trigger('submit')
    await flushPromises()
    expect(create.mock.calls[1]?.[0]).toMatchObject({ name: 'New course', holes_count: 9 })
    expect(create.mock.calls[1]?.[0].holes).toHaveLength(9)
    expect(ctx.router.currentRoute.value.params.courseId).toBe('c3')
  })

  it('shows plain names for staff and an empty state', async () => {
    const ctx = await setupApp('/c/club-1/courses', { role: 'staff' })
    vi.spyOn(coursesApi, 'list').mockResolvedValueOnce([makeCourse()])
    const w = await mountView(CoursesView, ctx)
    expect(w.find('[data-test="course-link"]').exists()).toBe(false)
    expect(w.find('[data-test="course-create"]').exists()).toBe(false)
    const ctx2 = await setupApp('/c/club-1/courses')
    vi.spyOn(coursesApi, 'list').mockResolvedValueOnce([])
    const w2 = await mountView(CoursesView, ctx2)
    expect(w2.find('.empty-state').exists()).toBe(true)
  })
})

describe('CourseEditorView', () => {
  async function mountEditor(course = makeCourse({ tees: [makeTee()] })) {
    const ctx = await setupApp('/c/club-1/courses/course-1')
    vi.spyOn(coursesApi, 'get').mockResolvedValue(course)
    vi.spyOn(templatesApi, 'list').mockResolvedValue([makeTemplate({ status: 'active' })])
    const w = await mountView(CourseEditorView, ctx)
    return { ctx, w, courses: useCoursesStore(), templates: useTemplatesStore() }
  }

  it('renames, archives and saves holes', async () => {
    const { w, courses } = await mountEditor()
    const update = vi.spyOn(courses, 'update').mockResolvedValue(makeCourse())
    const holes = vi.spyOn(courses, 'saveHoles').mockResolvedValue(makeCourse())
    expect(w.find('h1').text()).toBe('Championship')
    expect(w.findAll('[data-test="template-link"]')).toHaveLength(1)
    await w.find('[data-test="course-rename"]').setValue(' North ')
    await w.find('form.inline-form').trigger('submit')
    await w.find('[data-test="toggle-archive"]').trigger('click')
    courses.current = makeCourse({ archived: true })
    await nextTick()
    await w.find('[data-test="toggle-archive"]').trigger('click')
    w.findComponent(HolesTable).vm.$emit('save', [])
    await flushPromises()
    expect(update.mock.calls.map((c) => c[1])).toEqual([{ name: 'North' }, { archived: true }, { archived: false }])
    expect(holes).toHaveBeenCalledWith('course-1', [])
  })

  it('adds, edits and deletes tees', async () => {
    const { w, courses } = await mountEditor()
    const create = vi.spyOn(courses, 'createTee').mockRejectedValueOnce(new Error('x')).mockResolvedValue(makeTee())
    const update = vi.spyOn(courses, 'updateTee').mockResolvedValue(makeTee())
    const remove = vi.spyOn(courses, 'deleteTee').mockRejectedValueOnce(new Error('x')).mockResolvedValue(undefined)

    await w.find('[data-test="add-tee"]').trigger('click')
    let editor = w.findComponent(TeeEditor)
    editor.vm.$emit('remove')
    await nextTick()
    expect(w.findComponent(ConfirmDialog).props('open')).toBe(false)
    editor.vm.$emit('save', { name: 'Red' })
    await flushPromises()
    expect(w.findComponent(TeeEditor).exists()).toBe(true)
    editor.vm.$emit('save', { name: 'Red' })
    await flushPromises()
    expect(create).toHaveBeenCalledTimes(2)
    expect(w.findComponent(TeeEditor).exists()).toBe(false)

    await w.find('[data-test="edit-tee"]').trigger('click')
    editor = w.findComponent(TeeEditor)
    editor.vm.$emit('save', { name: 'White' })
    await flushPromises()
    expect(update).toHaveBeenCalledWith('course-1', 'tee-1', { name: 'White' })

    await w.find('[data-test="edit-tee"]').trigger('click')
    w.findComponent(TeeEditor).vm.$emit('cancel')
    await nextTick()
    expect(w.findComponent(TeeEditor).exists()).toBe(false)

    await w.find('[data-test="edit-tee"]').trigger('click')
    w.findComponent(TeeEditor).vm.$emit('remove')
    await nextTick()
    const dialog = w.findComponent(ConfirmDialog)
    dialog.vm.$emit('cancel')
    await nextTick()
    expect(dialog.props('open')).toBe(false)
    w.findComponent(TeeEditor).vm.$emit('remove')
    await nextTick()
    dialog.vm.$emit('confirm')
    await flushPromises()
    expect(w.findComponent(TeeEditor).exists()).toBe(true)
    w.findComponent(TeeEditor).vm.$emit('remove')
    await nextTick()
    dialog.vm.$emit('confirm')
    await flushPromises()
    expect(remove).toHaveBeenCalledTimes(2)
    expect(w.findComponent(TeeEditor).exists()).toBe(false)
  })

  it('creates templates from a blank card photo', async () => {
    const { w, ctx, templates } = await mountEditor()
    const createFromImage = vi
      .spyOn(templates, 'createFromImage')
      .mockRejectedValueOnce(new Error('x'))
      .mockResolvedValue(makeTemplate({ id: 'tpl-9' }))
    const input = w.find('[data-test="blank-card"]')
    setFile(input.element, [])
    await input.trigger('change')
    expect(w.find('[data-test="create-manual"]').attributes('disabled')).toBeDefined()
    const file = new File(['x'], 'blank.jpg')
    setFile(input.element, [file])
    await input.trigger('change')
    await w.find('[data-test="create-auto"]').trigger('click')
    await flushPromises()
    expect(ctx.router.currentRoute.value.name).toBe('course-editor')
    await w.find('[data-test="create-manual"]').trigger('click')
    await flushPromises()
    expect(createFromImage).toHaveBeenLastCalledWith('course-1', file, 'manual')
    expect(ctx.router.currentRoute.value.params.templateId).toBe('tpl-9')
  })

  it('shows the empty template list and load errors', async () => {
    const ctx = await setupApp('/c/club-1/courses/course-1')
    vi.spyOn(coursesApi, 'get').mockResolvedValueOnce(makeCourse())
    vi.spyOn(templatesApi, 'list').mockResolvedValueOnce([])
    const w = await mountView(CourseEditorView, ctx)
    expect(w.findAll('[data-test="template-link"]')).toHaveLength(0)
    expect(w.find('[data-test="create-auto"]').attributes('disabled')).toBeDefined()
    const ctx2 = await setupApp('/c/club-1/courses/course-1')
    vi.spyOn(coursesApi, 'get').mockRejectedValueOnce(new Error('x'))
    const w2 = await mountView(CourseEditorView, ctx2)
    expect(w2.find('[data-test="error-banner"]').exists()).toBe(true)
    expect(w2.find('[data-test="tees-table"]').exists()).toBe(false)
  })
})

describe('TemplateEditorView', () => {
  const PATH = '/c/club-1/courses/course-1/templates/tpl-1'

  async function mountTemplate(template = makeTemplate(), preloaded = false) {
    const ctx = await setupApp(PATH)
    const get = vi.spyOn(coursesApi, 'get').mockResolvedValue(makeCourse())
    if (preloaded) {
      useCoursesStore().current = makeCourse()
    }
    vi.spyOn(templatesApi, 'list').mockResolvedValue([template, makeTemplate({ id: 'tpl-2', version: 2, status: 'active' })])
    vi.spyOn(templatesApi, 'get').mockResolvedValue(template)
    vi.spyOn(templatesApi, 'save').mockResolvedValue(template)
    const w = await mountView(TemplateEditorView, ctx)
    return { ctx, w, store: useTemplatesStore(), get }
  }

  it('creates grids and fields through the canvas', async () => {
    const { w, store, get } = await mountTemplate()
    expect(get).toHaveBeenCalled()
    expect(w.find('[data-test="activate"]').exists()).toBe(true)
    const canvas = w.findComponent(TemplateCanvas)
    const dialog = w.findAllComponents(ConfirmDialog)[0]!
    canvas.vm.$emit('roleFocus', 'g-missing', 'lines', 0)
    expect(store.selection).toEqual({ kind: 'grid', id: 'g-missing' })
    canvas.vm.$emit('select', null)

    await w.find('[data-test="tool-grid"]').trigger('click')
    expect(w.find('[data-test="tool-grid"]').attributes('aria-pressed')).toBe('true')
    canvas.vm.$emit('create', { x: 0.1, y: 0.1, w: 0.5, h: 0.3 })
    await nextTick()
    dialog.vm.$emit('cancel')
    await nextTick()
    expect(dialog.props('open')).toBe(false)
    canvas.vm.$emit('create', { x: 0.1, y: 0.1, w: 0.5, h: 0.3 })
    await nextTick()
    await w.find('[data-test="new-rows"]').setValue(0)
    await w.find('[data-test="new-cols"]').setValue(10)
    dialog.vm.$emit('confirm')
    await nextTick()
    expect(store.definition.grids).toHaveLength(1)
    expect(w.findComponent(GridRoleEditor).exists()).toBe(true)

    const gridId = store.definition.grids[0]!.id
    const roleEditor = w.findComponent(GridRoleEditor)
    const setRole = vi.spyOn(store, 'setRole')
    const setShape = vi.spyOn(store, 'setShape')
    const flip = vi.spyOn(store, 'flipOrientation')
    roleEditor.vm.$emit('role', 'lines', 0, 'par')
    roleEditor.vm.$emit('shape', 4, 6)
    roleEditor.vm.$emit('orientation')
    expect(setRole).toHaveBeenCalledWith(gridId, 'lines', 0, 'par')
    expect(setShape).toHaveBeenCalledWith(gridId, 4, 6)
    expect(flip).toHaveBeenCalledWith(gridId)
    canvas.vm.$emit('roleFocus', gridId, 'positions', 0)
    expect(store.selection).toEqual({ kind: 'grid', id: gridId })
    canvas.vm.$emit('move', 'grid', gridId, { x: 0.2, y: 0.2, w: 0.5, h: 0.3 })
    expect(store.definition.grids[0]!.box.x).toBe(0.2)
    const drag = vi.spyOn(store, 'dragDivider')
    await nextTick()
    canvas.vm.$emit('divider', gridId, 'row', 0, 0.3)
    expect(drag).toHaveBeenCalled()
    roleEditor.vm.$emit('remove')
    await nextTick()
    expect(store.definition.grids).toHaveLength(0)

    await w.find('[data-test="tool-field"]').trigger('click')
    canvas.vm.$emit('create', { x: 0.6, y: 0.8, w: 0.2, h: 0.05 })
    await nextTick()
    await w.find('[data-test="new-field-type"]').setValue('date')
    await w.find('[data-test="new-field-key"]').setValue('custom')
    await w.find('[data-test="custom-slug"]').setValue('Tee Time!')
    dialog.vm.$emit('confirm')
    await nextTick()
    expect(store.definition.fields[0]).toMatchObject({ key: 'custom:tee-time', type: 'date' })
    expect(w.find('[data-test="field-editor"]').exists()).toBe(true)
    const fieldId = store.definition.fields[0]!.id
    await w.find('[data-test="field-key"]').setValue('date')
    await w.find('[data-test="field-editor"] select').setValue('text')
    expect(store.definition.fields[0]).toMatchObject({ key: 'date', type: 'text' })
    canvas.vm.$emit('move', 'field', fieldId, { x: 0.5, y: 0.8, w: 0.2, h: 0.05 })
    expect(store.definition.fields[0]!.box.x).toBe(0.5)

    await w.find('[data-test="tool-field"]').trigger('click')
    canvas.vm.$emit('create', { x: 0.1, y: 0.8, w: 0.2, h: 0.05 })
    await nextTick()
    await w.find('[data-test="new-field-key"]').setValue('custom')
    await w.find('[data-test="custom-slug"]').setValue('!!!')
    dialog.vm.$emit('confirm')
    await nextTick()
    expect(store.definition.fields[1]!.key).toBe('custom:field')
    await w.find('[data-test="tool-field"]').trigger('click')
    canvas.vm.$emit('create', { x: 0.3, y: 0.8, w: 0.2, h: 0.05 })
    await nextTick()
    await w.find('[data-test="new-field-key"]').setValue('marker_name')
    dialog.vm.$emit('confirm')
    await nextTick()
    expect(store.definition.fields[2]!.key).toBe('marker_name')

    await w.find('[data-test="field-editor"] .btn--danger').trigger('click')
    expect(store.definition.fields).toHaveLength(2)
    canvas.vm.$emit('select', null)
    await nextTick()
    expect(w.find('[data-test="field-editor"]').exists()).toBe(false)
    expect(w.findComponent(GridRoleEditor).exists()).toBe(false)

    await w.find('[data-test="undo"]').trigger('click')
    await w.find('[data-test="redo"]').trigger('click')
    expect(store.definition.fields).toHaveLength(2)
    await store.flushSave()
  })

  it('creates and positions elements without a pointer (BoxEditor)', async () => {
    const { w, store } = await mountTemplate()
    const boxEditor = w.findComponent(BoxEditor)
    const dialog = w.findAllComponents(ConfirmDialog)[0]!
    boxEditor.vm.$emit('add', 'grid')
    await nextTick()
    expect(store.tool).toBe('grid')
    expect(dialog.props('open')).toBe(true)
    dialog.vm.$emit('confirm')
    await nextTick()
    const grid = store.definition.grids[0]!
    expect(grid.box).toEqual({ x: 0.05, y: 0.25, w: 0.9, h: 0.5 })
    boxEditor.vm.$emit('box', 'grid', grid.id, { x: 0.1, y: 0.2, w: 0.8, h: 0.4 })
    expect(store.definition.grids[0]!.box).toEqual({ x: 0.1, y: 0.2, w: 0.8, h: 0.4 })
    boxEditor.vm.$emit('select', null)
    expect(store.selection).toBeNull()
    boxEditor.vm.$emit('add', 'field')
    await nextTick()
    dialog.vm.$emit('confirm')
    await nextTick()
    expect(store.definition.fields[0]!.box).toEqual({ x: 0.35, y: 0.05, w: 0.3, h: 0.06 })
    await store.flushSave()
  })

  it('handles keyboard shortcuts but ignores typing', async () => {
    const { w, store } = await mountTemplate()
    const undo = vi.spyOn(store, 'undo')
    const redo = vi.spyOn(store, 'redo')
    const remove = vi.spyOn(store, 'removeSelected')
    const press = (init: KeyboardEventInit) => window.dispatchEvent(new KeyboardEvent('keydown', init))
    press({ key: 'z', ctrlKey: true })
    press({ key: 'Z', metaKey: true, shiftKey: true })
    press({ key: 'y', ctrlKey: true })
    press({ key: 'Delete' })
    press({ key: 'Backspace' })
    press({ key: 'a' })
    press({ key: 'q', ctrlKey: true })
    expect(undo).toHaveBeenCalledTimes(1)
    expect(redo).toHaveBeenCalledTimes(2)
    expect(remove).toHaveBeenCalledTimes(2)
    for (const tag of ['input', 'select', 'textarea']) {
      const el = document.createElement(tag)
      document.body.appendChild(el)
      el.dispatchEvent(new KeyboardEvent('keydown', { key: 'z', ctrlKey: true, bubbles: true }))
      el.remove()
    }
    const onKeydown = (w.vm as unknown as { onKeydown: (e: unknown) => void }).onKeydown
    for (const tag of ['input', 'select', 'textarea']) {
      onKeydown({ target: document.createElement(tag), key: 'z', ctrlKey: true, metaKey: false, shiftKey: false })
    }
    expect(undo).toHaveBeenCalledTimes(1)
    w.unmount()
    press({ key: 'z', ctrlKey: true })
    expect(undo).toHaveBeenCalledTimes(1)
  })

  it('shows validation and save errors', async () => {
    const { w, store } = await mountTemplate(makeTemplate({ source: 'auto_layout', reference_image: null }), true)
    expect(w.find('[data-test="auto-banner"]').exists()).toBe(true)
    store.serverErrors = [
      { code: 'box_out_of_bounds', path: 'grids[0].box' },
      { code: 'box_out_of_bounds', path: 'grids[0].box' },
      { code: 'dividers_invalid', path: 'grids[0].row_dividers' }
    ]
    await nextTick()
    expect(w.find('[data-test="template-errors"]').findAll('li')).toHaveLength(2 + store.localErrors.length)
    store.serverErrors = []
    store.saveState = 'error'
    store.lastError = new Error('x')
    await nextTick()
    expect(w.find('[data-test="error-banner"]').exists()).toBe(true)
    expect(w.find('[data-test="save-state"]').text()).not.toBe('')
  })

  it('activates, clones, discards and switches versions', async () => {
    const { w, store, ctx } = await mountTemplate()
    const activate = vi.spyOn(store, 'activate').mockResolvedValue(makeTemplate({ status: 'active' }))
    const clone = vi
      .spyOn(store, 'cloneToDraft')
      .mockRejectedValueOnce(new Error('x'))
      .mockResolvedValue(makeTemplate({ id: 'tpl-3' }))
    const discard = vi.spyOn(store, 'discardDraft').mockRejectedValueOnce(new Error('x')).mockResolvedValue(undefined)
    const open = vi.spyOn(store, 'open')

    await w.find('[data-test="activate"]').trigger('click')
    await flushPromises()
    expect(activate).toHaveBeenCalled()

    await w.find('[data-test="clone"]').trigger('click')
    await flushPromises()
    expect(ctx.router.currentRoute.value.params.templateId).toBe('tpl-1')
    await w.find('[data-test="clone"]').trigger('click')
    await flushPromises()
    expect(clone).toHaveBeenCalledTimes(2)
    expect(ctx.router.currentRoute.value.params.templateId).toBe('tpl-3')
    expect(open).toHaveBeenCalledWith('tpl-3')

    await w.find('[data-test="version-select"]').setValue('tpl-2')
    await flushPromises()
    expect(ctx.router.currentRoute.value.params.templateId).toBe('tpl-2')

    const dialog = w.findAllComponents(ConfirmDialog)[1]!
    await w.find('[data-test="discard"]').trigger('click')
    dialog.vm.$emit('cancel')
    await nextTick()
    expect(dialog.props('open')).toBe(false)
    await w.find('[data-test="discard"]').trigger('click')
    dialog.vm.$emit('confirm')
    await flushPromises()
    expect(ctx.router.currentRoute.value.name).toBe('template-editor')
    await w.find('[data-test="discard"]').trigger('click')
    dialog.vm.$emit('confirm')
    await flushPromises()
    expect(discard).toHaveBeenCalledTimes(2)
    expect(ctx.router.currentRoute.value.name).toBe('course-editor')
  })

  it('is read-only for active versions and reports load errors', async () => {
    const { w } = await mountTemplate(makeTemplate({ status: 'active' }))
    expect(w.find('[data-test="readonly-banner"]').exists()).toBe(true)
    expect(w.find('[data-test="activate"]').exists()).toBe(false)
    expect(w.find('[data-test="tool-grid"]').exists()).toBe(false)
    const ctx = await setupApp(PATH)
    vi.spyOn(coursesApi, 'get').mockRejectedValueOnce(new Error('x'))
    const w2 = await mountView(TemplateEditorView, ctx)
    expect(w2.find('[data-test="error-banner"]').exists()).toBe(true)
    expect(w2.find('h1').text()).toBeTruthy()
  })
})
