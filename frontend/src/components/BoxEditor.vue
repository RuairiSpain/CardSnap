<script setup lang="ts">
/**
 * Keyboard/pointer-free alternative to the Konva canvas (WCAG 2.1.1): pick an element, type its position and size in
 * percent, or add a grid/field at a default position. Arrow keys on the focused canvas nudge the selection.
 */
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import type { Box, TemplateDefinition } from '../api/types'
import { useTemplateLabels, type TeeOption } from '../composables/useTemplateLabels'
import { boxFromPercent } from '../lib/geometry'
import type { Selection } from '../stores/templates'

const props = defineProps<{
  definition: TemplateDefinition
  selection: Selection
  tees: TeeOption[]
  disabled: boolean
}>()
const emit = defineEmits<{
  select: [selection: Selection]
  box: [kind: 'grid' | 'field', id: string, box: Box]
  add: [kind: 'grid' | 'field']
}>()
const { t } = useI18n()
const labels = useTemplateLabels(() => props.tees)

const options = computed(() => [
  ...props.definition.grids.map((g, i) => ({
    value: `grid:${g.id}`,
    label: t('template.gridN', { n: i + 1 })
  })),
  ...props.definition.fields.map((f) => ({ value: `field:${f.id}`, label: labels.fieldLabel(f.key) }))
])

const selectedValue = computed(() => (props.selection ? `${props.selection.kind}:${props.selection.id}` : ''))

const selectedBox = computed<Box | null>(() => {
  const sel = props.selection
  if (!sel) {
    return null
  }
  const items = sel.kind === 'grid' ? props.definition.grids : props.definition.fields
  return items.find((item) => item.id === sel.id)?.box ?? null
})

const percent = (value: number): number => Math.round(value * 1000) / 10
const form = ref({ x: 0, y: 0, w: 0, h: 0 })

watch(
  selectedBox,
  (box) => {
    if (box) {
      form.value = { x: percent(box.x), y: percent(box.y), w: percent(box.w), h: percent(box.h) }
    }
  },
  { immediate: true }
)

function onSelect(event: Event): void {
  const [kind, id] = (event.target as HTMLSelectElement).value.split(':')
  emit('select', kind && id ? { kind: kind as 'grid' | 'field', id } : null)
}

function apply(): void {
  const sel = props.selection
  if (sel && !props.disabled) {
    emit('box', sel.kind, sel.id, boxFromPercent(form.value))
  }
}
</script>

<template>
  <section class="panel box-editor" :aria-label="t('template.boxEditor')" data-test="box-editor">
    <h3>{{ t('template.boxEditor') }}</h3>
    <label class="field">
      <span>{{ t('template.element') }}</span>
      <select :value="selectedValue" data-test="element-select" @change="onSelect">
        <option value="">{{ t('common.none') }}</option>
        <option v-for="o in options" :key="o.value" :value="o.value">{{ o.label }}</option>
      </select>
    </label>
    <form v-if="selection" class="box-editor__grid" data-test="box-form" @submit.prevent="apply">
      <label class="field">
        <span>{{ t('template.boxX') }}</span>
        <input v-model.number="form.x" type="number" min="0" max="100" step="0.1" :disabled="disabled" />
      </label>
      <label class="field">
        <span>{{ t('template.boxY') }}</span>
        <input v-model.number="form.y" type="number" min="0" max="100" step="0.1" :disabled="disabled" />
      </label>
      <label class="field">
        <span>{{ t('template.boxW') }}</span>
        <input v-model.number="form.w" type="number" min="0.5" max="100" step="0.1" :disabled="disabled" />
      </label>
      <label class="field">
        <span>{{ t('template.boxH') }}</span>
        <input v-model.number="form.h" type="number" min="0.5" max="100" step="0.1" :disabled="disabled" />
      </label>
      <button type="submit" class="btn btn--small" :disabled="disabled" data-test="box-apply">
        {{ t('common.apply') }}
      </button>
    </form>
    <div v-if="!disabled" class="toolbar">
      <button type="button" class="btn btn--small" data-test="add-grid" @click="emit('add', 'grid')">
        {{ t('template.addGrid') }}
      </button>
      <button type="button" class="btn btn--small" data-test="add-field" @click="emit('add', 'field')">
        {{ t('template.addField') }}
      </button>
    </div>
    <p id="template-keyboard-hint" class="muted">{{ t('template.keyboardHint') }}</p>
  </section>
</template>
