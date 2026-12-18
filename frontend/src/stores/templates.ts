import { defineStore } from 'pinia'
import { computed, ref, shallowRef, toRaw } from 'vue'
import { isApiError } from '../api/client'
import { templatesApi } from '../api/endpoints/templates'
import { uploadsApi } from '../api/endpoints/uploads'
import type {
  Box,
  FieldType,
  Template,
  TemplateDefinition,
  TemplateField,
  TemplateGrid,
  TemplateSummary,
  TemplateValidationError
} from '../api/types'
import { debounce } from '../lib/debounce'
import {
  emptyDefinition,
  makeGrid,
  moveDivider,
  nextId,
  setGridShape,
  toggleOrientation,
  validateDefinition
} from '../lib/geometry'
import { createHistory, type History } from '../lib/history'

export const SAVE_DEBOUNCE_MS = 1000

export type EditorTool = 'select' | 'grid' | 'field'
export type Selection = { kind: 'grid' | 'field'; id: string } | null
export type SaveState = 'idle' | 'pending' | 'saving' | 'saved' | 'error'

export const useTemplatesStore = defineStore('templates', () => {
  const list = ref<TemplateSummary[]>([])
  const template = ref<Template | null>(null)
  const definition = ref<TemplateDefinition>(emptyDefinition())
  const history = shallowRef<History<TemplateDefinition>>(createHistory(emptyDefinition()))
  const historyVersion = ref(0)
  const selection = ref<Selection>(null)
  const tool = ref<EditorTool>('select')
  const saveState = ref<SaveState>('idle')
  const serverErrors = ref<TemplateValidationError[]>([])
  const lastError = ref<unknown>(null)

  const isDraft = computed(() => template.value?.status === 'draft')
  const localErrors = computed(() => validateDefinition(definition.value))
  // The history object mutates internally; reading historyVersion makes these computeds re-evaluate.
  const canUndo = computed(() => {
    void historyVersion.value
    return history.value.canUndo
  })
  const canRedo = computed(() => {
    void historyVersion.value
    return history.value.canRedo
  })
  const selectedGrid = computed(() =>
    selection.value?.kind === 'grid' ? definition.value.grids.find((g) => g.id === selection.value?.id) ?? null : null
  )
  const selectedField = computed(() =>
    selection.value?.kind === 'field'
      ? definition.value.fields.find((f) => f.id === selection.value?.id) ?? null
      : null
  )

  async function loadList(courseId: string): Promise<TemplateSummary[]> {
    list.value = await templatesApi.list(courseId)
    return list.value
  }

  function adopt(next: Template): void {
    template.value = next
    definition.value = structuredClone(toRaw(next.definition))
    history.value = createHistory(toRaw(next.definition))
    historyVersion.value++
    serverErrors.value = []
    saveState.value = 'idle'
    selection.value = null
  }

  async function open(templateId: string): Promise<Template> {
    saver.cancel()
    const loaded = await templatesApi.get(templateId)
    adopt(loaded)
    return loaded
  }

  async function save(): Promise<void> {
    const current = template.value
    if (!current || current.status !== 'draft') {
      return
    }
    saveState.value = 'saving'
    try {
      template.value = await templatesApi.save(current.id, definition.value)
      serverErrors.value = []
      saveState.value = 'saved'
    } catch (error) {
      saveState.value = 'error'
      lastError.value = error
      if (isApiError(error) && error.code === 'template_definition_invalid') {
        serverErrors.value = (error.details.errors as TemplateValidationError[] | undefined) ?? []
      }
    }
  }

  const saver = debounce(() => {
    void save()
  }, SAVE_DEBOUNCE_MS)

  function commit(next: TemplateDefinition): void {
    if (!isDraft.value) {
      return
    }
    history.value.push(next)
    historyVersion.value++
    definition.value = next
    saveState.value = 'pending'
    saver.call()
  }

  function mutate(fn: (draft: TemplateDefinition) => void): void {
    const draft = structuredClone(toRaw(definition.value))
    fn(draft)
    commit(draft)
  }

  function undo(): void {
    if (!isDraft.value || !history.value.canUndo) {
      return
    }
    definition.value = history.value.undo()
    historyVersion.value++
    saveState.value = 'pending'
    saver.call()
  }

  function redo(): void {
    if (!isDraft.value || !history.value.canRedo) {
      return
    }
    definition.value = history.value.redo()
    historyVersion.value++
    saveState.value = 'pending'
    saver.call()
  }

  function addGrid(box: Box, lineCount: number, positionCount: number): string {
    const id = nextId('g', definition.value.grids.map((g) => g.id))
    mutate((d) => {
      d.grids.push(makeGrid(id, { ...box }, lineCount, positionCount))
    })
    selection.value = { kind: 'grid', id }
    tool.value = 'select'
    return id
  }

  function addField(box: Box, type: FieldType, key: string): string {
    const id = nextId('f', definition.value.fields.map((f) => f.id))
    mutate((d) => {
      d.fields.push({ id, key, type, box: { ...box } })
    })
    selection.value = { kind: 'field', id }
    tool.value = 'select'
    return id
  }

  function updateGrid(id: string, fn: (grid: TemplateGrid) => TemplateGrid): void {
    mutate((d) => {
      d.grids = d.grids.map((g) => (g.id === id ? fn(g) : g))
    })
  }

  function updateField(id: string, patch: Partial<Omit<TemplateField, 'id'>>): void {
    mutate((d) => {
      d.fields = d.fields.map((f) =>
        f.id === id ? { ...f, ...patch, box: { ...(patch.box ?? f.box) } } : f
      )
    })
  }

  function setGridBox(id: string, box: Box): void {
    updateGrid(id, (g) => ({ ...g, box: { ...box } }))
  }

  function dragDivider(id: string, axis: 'row' | 'col', index: number, value: number): void {
    updateGrid(id, (g) =>
      axis === 'row'
        ? { ...g, row_dividers: moveDivider(g.row_dividers, index, value) }
        : { ...g, col_dividers: moveDivider(g.col_dividers, index, value) }
    )
  }

  function setRole(id: string, list: 'lines' | 'positions', index: number, role: string): void {
    updateGrid(id, (g) => {
      const roles = g[list].slice()
      roles[index] = role
      return { ...g, [list]: roles }
    })
  }

  function setShape(id: string, lineCount: number, positionCount: number): void {
    updateGrid(id, (g) => setGridShape(g, lineCount, positionCount))
  }

  function flipOrientation(id: string): void {
    updateGrid(id, toggleOrientation)
  }

  function removeSelected(): void {
    const sel = selection.value
    if (!sel) {
      return
    }
    mutate((d) => {
      if (sel.kind === 'grid') {
        d.grids = d.grids.filter((g) => g.id !== sel.id)
      } else {
        d.fields = d.fields.filter((f) => f.id !== sel.id)
      }
    })
    selection.value = null
  }

  function select(next: Selection): void {
    selection.value = next
  }

  async function flushSave(): Promise<void> {
    if (saver.pending) {
      saver.cancel()
      await save()
    }
  }

  async function activate(): Promise<Template> {
    await flushSave()
    const current = template.value as Template
    const activated = await templatesApi.activate(current.id)
    template.value = activated
    list.value = list.value.map((t) =>
      t.id === activated.id ? activated : t.status === 'active' ? { ...t, status: 'archived' } : t
    )
    return activated
  }

  async function cloneToDraft(): Promise<Template> {
    const current = template.value as Template
    const clone = await templatesApi.clone(current.id)
    list.value = [clone, ...list.value]
    adopt(clone)
    return clone
  }

  async function discardDraft(): Promise<void> {
    saver.cancel()
    const current = template.value as Template
    await templatesApi.remove(current.id)
    list.value = list.value.filter((t) => t.id !== current.id)
    template.value = null
  }

  /** Upload a blank card photo and create a manual or auto-layout draft (FR-3.1, FR-3.4). */
  async function createFromImage(courseId: string, blob: Blob, mode: 'manual' | 'auto'): Promise<Template> {
    const uploadId = await uploadsApi.uploadImage(blob, 'template_reference', courseId)
    const created =
      mode === 'auto'
        ? await templatesApi.autoLayout(courseId, uploadId)
        : await templatesApi.create(courseId, uploadId, null)
    list.value = [created, ...list.value]
    return created
  }

  function setTool(next: EditorTool): void {
    tool.value = next
  }

  return {
    list,
    template,
    definition,
    selection,
    tool,
    saveState,
    serverErrors,
    lastError,
    isDraft,
    localErrors,
    canUndo,
    canRedo,
    selectedGrid,
    selectedField,
    loadList,
    open,
    save,
    flushSave,
    undo,
    redo,
    addGrid,
    addField,
    updateField,
    setGridBox,
    dragDivider,
    setRole,
    setShape,
    flipOrientation,
    removeSelected,
    select,
    activate,
    cloneToDraft,
    discardDraft,
    createFromImage,
    setTool
  }
})
