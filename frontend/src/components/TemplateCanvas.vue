<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import type { Box, TemplateDefinition } from '../api/types'
import { useTemplateLabels, type TeeOption } from '../composables/useTemplateLabels'
import {
  clamp01,
  lineDividers,
  NUDGE_STEP,
  NUDGE_STEP_COARSE,
  nudgeBox,
  positionDividers,
  rectFromPoints,
  resizeBox,
  zoomAt
} from '../lib/geometry'
import type { EditorTool, Selection } from '../stores/templates'

const props = defineProps<{
  imageUrl: string | null
  imageWidth: number
  imageHeight: number
  definition: TemplateDefinition
  selection: Selection
  tool: EditorTool
  disabled: boolean
  tees: TeeOption[]
}>()
const emit = defineEmits<{
  create: [box: Box]
  select: [selection: Selection]
  divider: [gridId: string, axis: 'row' | 'col', index: number, value: number]
  move: [kind: 'grid' | 'field', id: string, box: Box]
  roleFocus: [gridId: string, list: 'lines' | 'positions', index: number]
}>()
const { t } = useI18n()
const labels = useTemplateLabels(() => props.tees)

/** Minimal shape of the Konva event objects we use (keeps the component testable without a canvas). */
interface KNode {
  x(): number
  y(): number
  position(pos: { x: number; y: number }): void
  getStage(): KStage | null
}
interface KStage extends KNode {
  getPointerPosition(): { x: number; y: number } | null
}
interface KEvent<E = Event> {
  target: KNode
  evt: E
}

const container = ref<HTMLElement | null>(null)
const width = ref(0)
const zoom = ref(1)
const offset = ref({ x: 0, y: 0 })
const spaceDown = ref(false)
const draft = ref<{ start: { x: number; y: number }; end: { x: number; y: number } } | null>(null)
const htmlImage = ref<HTMLImageElement | null>(null)

const displayW = computed(() => width.value)
const displayH = computed(() => (props.imageWidth > 0 ? Math.round((width.value * props.imageHeight) / props.imageWidth) : 0))
const editable = computed(() => props.tool === 'select' && !props.disabled)

const stageConfig = computed(() => ({
  width: displayW.value,
  height: displayH.value,
  scaleX: zoom.value,
  scaleY: zoom.value,
  x: offset.value.x,
  y: offset.value.y,
  draggable: spaceDown.value
}))

function px(box: Box) {
  return { x: box.x * displayW.value, y: box.y * displayH.value, width: box.w * displayW.value, height: box.h * displayH.value }
}

function isSelected(kind: 'grid' | 'field', id: string): boolean {
  return props.selection?.kind === kind && props.selection.id === id
}

const grids = computed(() =>
  props.definition.grids.map((grid) => {
    const p = px(grid.box)
    const across = grid.orientation === 'holes_across'
    const rows = grid.row_dividers
    const cols = grid.col_dividers
    const rowLines = rows.slice(1, -1).map((d, i) => ({ index: i + 1, points: [p.x, p.y + d * p.height, p.x + p.width, p.y + d * p.height] }))
    const colLines = cols.slice(1, -1).map((d, i) => ({ index: i + 1, points: [p.x + d * p.width, p.y, p.x + d * p.width, p.y + p.height] }))
    const lineStarts = lineDividers(grid)
    const positionStarts = positionDividers(grid)
    const lineLabels = grid.lines.map((role, i) => {
      const start = lineStarts[i] as number
      return across
        ? { index: i, text: labels.lineLabel(role), x: p.x + 2, y: p.y + start * p.height + 2 }
        : { index: i, text: labels.lineLabel(role), x: p.x + start * p.width + 2, y: p.y + 2 }
    })
    const positionLabels = grid.positions.map((role, i) => {
      const start = positionStarts[i] as number
      return across
        ? { index: i, text: labels.positionLabel(role), x: p.x + start * p.width + 2, y: p.y - 12 }
        : { index: i, text: labels.positionLabel(role), x: p.x - 40, y: p.y + start * p.height + 2 }
    })
    return { grid, rect: p, rowLines, colLines, lineLabels, positionLabels, selected: isSelected('grid', grid.id) }
  })
)

const fields = computed(() =>
  props.definition.fields.map((field) => ({
    field,
    rect: px(field.box),
    label: labels.fieldLabel(field.key),
    selected: isSelected('field', field.id)
  }))
)

const draftRect = computed(() => {
  if (!draft.value) {
    return null
  }
  return px(rectFromPoints(draft.value.start, draft.value.end))
})

function pointer(event: KEvent): { x: number; y: number } | null {
  const pos = event.target.getStage()?.getPointerPosition()
  if (!pos || displayW.value === 0) {
    return null
  }
  return {
    x: clamp01((pos.x - offset.value.x) / zoom.value / displayW.value),
    y: clamp01((pos.y - offset.value.y) / zoom.value / displayH.value)
  }
}

function onMouseDown(event: KEvent<MouseEvent>): void {
  if (spaceDown.value || props.disabled) {
    return
  }
  if (props.tool === 'select') {
    if (event.target === event.target.getStage()) {
      emit('select', null)
    }
    return
  }
  const start = pointer(event)
  if (start) {
    draft.value = { start, end: start }
  }
}

function onMouseMove(event: KEvent<MouseEvent>): void {
  if (!draft.value) {
    return
  }
  const end = pointer(event)
  if (end) {
    draft.value = { ...draft.value, end }
  }
}

function onMouseUp(): void {
  const current = draft.value
  draft.value = null
  if (!current) {
    return
  }
  const box = rectFromPoints(current.start, current.end)
  if (box.w > 0.01 && box.h > 0.01) {
    emit('create', box)
  }
}

function onWheel(event: KEvent<WheelEvent>): void {
  event.evt.preventDefault()
  const pos = event.target.getStage()?.getPointerPosition() ?? { x: displayW.value / 2, y: displayH.value / 2 }
  const next = zoomAt(zoom.value, offset.value, pos, event.evt.deltaY)
  zoom.value = next.scale
  offset.value = next.position
}

function onStageDragEnd(event: KEvent): void {
  if (event.target === event.target.getStage()) {
    offset.value = { x: event.target.x(), y: event.target.y() }
  }
}

function zoomBy(direction: 1 | -1): void {
  const next = zoomAt(zoom.value, offset.value, { x: displayW.value / 2, y: displayH.value / 2 }, -direction)
  zoom.value = next.scale
  offset.value = next.position
}

function resetView(): void {
  zoom.value = 1
  offset.value = { x: 0, y: 0 }
}

function onDividerDragEnd(event: KEvent, gridId: string, axis: 'row' | 'col', index: number): void {
  const grid = props.definition.grids.find((g) => g.id === gridId)
  if (!grid) {
    return
  }
  const p = px(grid.box)
  const dividers = axis === 'row' ? grid.row_dividers : grid.col_dividers
  const original = dividers[index] as number
  const moved = axis === 'row' ? event.target.y() : event.target.x()
  event.target.position({ x: 0, y: 0 })
  const size = axis === 'row' ? p.height : p.width
  emit('divider', gridId, axis, index, original + moved / size)
}

function onDividerDragMove(event: KEvent, axis: 'row' | 'col'): void {
  const node = event.target
  node.position(axis === 'row' ? { x: 0, y: node.y() } : { x: node.x(), y: 0 })
}

function onBoxDragEnd(event: KEvent, kind: 'grid' | 'field', id: string, box: Box): void {
  const node = event.target
  emit('move', kind, id, {
    ...box,
    x: clamp01(node.x() / displayW.value),
    y: clamp01(node.y() / displayH.value)
  })
}

function isTyping(target: EventTarget | null): boolean {
  return target instanceof HTMLInputElement || target instanceof HTMLSelectElement || target instanceof HTMLTextAreaElement
}

function onKeyDown(event: KeyboardEvent): void {
  if (event.code === 'Space' && !isTyping(event.target)) {
    event.preventDefault()
    spaceDown.value = true
  }
}

const ARROWS: Record<string, [number, number]> = {
  ArrowLeft: [-1, 0],
  ArrowRight: [1, 0],
  ArrowUp: [0, -1],
  ArrowDown: [0, 1]
}

/** Keyboard alternative to dragging (focused canvas): arrows move the selection, Shift = coarse, Alt = resize. */
function onStageKey(event: KeyboardEvent): void {
  const direction = ARROWS[event.key]
  const sel = props.selection
  if (!direction || !sel || props.disabled) {
    return
  }
  const items = sel.kind === 'grid' ? props.definition.grids : props.definition.fields
  const box = items.find((item) => item.id === sel.id)?.box
  if (!box) {
    return
  }
  event.preventDefault()
  const step = event.shiftKey ? NUDGE_STEP_COARSE : NUDGE_STEP
  const [dx, dy] = direction
  const next = event.altKey ? resizeBox(box, dx * step, dy * step) : nudgeBox(box, dx * step, dy * step)
  emit('move', sel.kind, sel.id, next)
}

function onKeyUp(event: KeyboardEvent): void {
  if (event.code === 'Space') {
    spaceDown.value = false
  }
}

function measure(): void {
  width.value = container.value?.clientWidth ?? 0
}

function loadImage(url: string | null): void {
  htmlImage.value = null
  if (!url) {
    return
  }
  const img = new Image()
  img.crossOrigin = 'anonymous'
  img.onload = () => {
    htmlImage.value = img
  }
  img.src = url
}

watch(() => props.imageUrl, loadImage, { immediate: true })

onMounted(() => {
  measure()
  window.addEventListener('resize', measure)
  window.addEventListener('keydown', onKeyDown)
  window.addEventListener('keyup', onKeyUp)
})
onBeforeUnmount(() => {
  window.removeEventListener('resize', measure)
  window.removeEventListener('keydown', onKeyDown)
  window.removeEventListener('keyup', onKeyUp)
})

defineExpose({
  measure,
  zoom,
  offset,
  onMouseDown,
  onMouseMove,
  onMouseUp,
  onWheel,
  onStageDragEnd,
  onDividerDragEnd,
  onKeyDown,
  onKeyUp,
  onStageKey
})
</script>

<template>
  <div class="template-canvas">
    <div class="toolbar" role="toolbar" :aria-label="t('template.viewTools')">
      <button type="button" class="btn btn--small" :aria-label="t('template.zoomIn')" data-test="zoom-in" @click="zoomBy(1)">+</button>
      <button type="button" class="btn btn--small" :aria-label="t('template.zoomOut')" data-test="zoom-out" @click="zoomBy(-1)">−</button>
      <button type="button" class="btn btn--small" data-test="zoom-reset" @click="resetView">{{ t('template.resetView') }}</button>
      <span class="muted">{{ t('template.panHint') }}</span>
    </div>
    <div
      ref="container"
      class="template-canvas__stage"
      :class="{ 'is-panning': spaceDown }"
      role="application"
      tabindex="0"
      :aria-label="t('template.canvasLabel')"
      aria-describedby="template-keyboard-hint"
      data-test="canvas-stage"
      @keydown="onStageKey"
    >
      <v-stage
        v-if="displayW > 0"
        :config="stageConfig"
        @mousedown="onMouseDown"
        @touchstart="onMouseDown"
        @mousemove="onMouseMove"
        @touchmove="onMouseMove"
        @mouseup="onMouseUp"
        @touchend="onMouseUp"
        @wheel="onWheel"
        @dragend="onStageDragEnd"
      >
        <v-layer>
          <v-image v-if="htmlImage" :config="{ image: htmlImage, width: displayW, height: displayH, listening: false }" />
          <template v-for="g in grids" :key="g.grid.id">
            <v-rect
              :config="{
                ...g.rect,
                stroke: g.selected ? '#0D47A1' : '#1B5E20',
                strokeWidth: (g.selected ? 3 : 2) / zoom,
                fill: 'rgba(27, 94, 32, 0.06)',
                draggable: editable && g.selected
              }"
              @click="emit('select', { kind: 'grid', id: g.grid.id })"
              @tap="emit('select', { kind: 'grid', id: g.grid.id })"
              @dragend="onBoxDragEnd($event, 'grid', g.grid.id, g.grid.box)"
            />
            <v-line
              v-for="line in g.rowLines"
              :key="`r${line.index}`"
              :config="{ points: line.points, stroke: '#1B5E20', strokeWidth: 2 / zoom, hitStrokeWidth: 10, draggable: editable && g.selected }"
              @dragmove="onDividerDragMove($event, 'row')"
              @dragend="onDividerDragEnd($event, g.grid.id, 'row', line.index)"
            />
            <v-line
              v-for="line in g.colLines"
              :key="`c${line.index}`"
              :config="{ points: line.points, stroke: '#1B5E20', strokeWidth: 2 / zoom, hitStrokeWidth: 10, draggable: editable && g.selected }"
              @dragmove="onDividerDragMove($event, 'col')"
              @dragend="onDividerDragEnd($event, g.grid.id, 'col', line.index)"
            />
            <template v-if="g.selected">
              <v-text
                v-for="label in g.lineLabels"
                :key="`l${label.index}`"
                :config="{ x: label.x, y: label.y, text: label.text, fontSize: 10 / zoom, fill: '#0D47A1' }"
                @click="emit('roleFocus', g.grid.id, 'lines', label.index)"
              />
              <v-text
                v-for="label in g.positionLabels"
                :key="`p${label.index}`"
                :config="{ x: label.x, y: label.y, text: label.text, fontSize: 10 / zoom, fill: '#0D47A1' }"
                @click="emit('roleFocus', g.grid.id, 'positions', label.index)"
              />
            </template>
          </template>
          <template v-for="f in fields" :key="f.field.id">
            <v-rect
              :config="{
                ...f.rect,
                stroke: f.selected ? '#0D47A1' : '#6A1B9A',
                dash: [6, 4],
                strokeWidth: 2 / zoom,
                fill: 'rgba(106, 27, 154, 0.06)',
                draggable: editable && f.selected
              }"
              @click="emit('select', { kind: 'field', id: f.field.id })"
              @tap="emit('select', { kind: 'field', id: f.field.id })"
              @dragend="onBoxDragEnd($event, 'field', f.field.id, f.field.box)"
            />
            <v-text :config="{ x: f.rect.x + 2, y: f.rect.y + 2, text: f.label, fontSize: 10 / zoom, fill: '#6A1B9A', listening: false }" />
          </template>
          <v-rect v-if="draftRect" :config="{ ...draftRect, stroke: '#0D47A1', dash: [4, 4], strokeWidth: 1 / zoom, listening: false }" />
        </v-layer>
      </v-stage>
    </div>
  </div>
</template>
