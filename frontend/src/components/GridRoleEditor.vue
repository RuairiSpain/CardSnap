<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import type { TemplateGrid } from '../api/types'
import { useTemplateLabels, type TeeOption } from '../composables/useTemplateLabels'
import { lineDividers, lineRoleOptions, positionDividers, positionRoleOptions } from '../lib/geometry'

const props = defineProps<{ grid: TemplateGrid; tees: TeeOption[]; disabled: boolean }>()
const emit = defineEmits<{
  role: [list: 'lines' | 'positions', index: number, role: string]
  shape: [lines: number, positions: number]
  orientation: []
  remove: []
}>()
const { t } = useI18n()
const labels = useTemplateLabels(() => props.tees)

const lineCount = ref(lineDividers(props.grid).length - 1)
const positionCount = ref(positionDividers(props.grid).length - 1)

watch(
  () => props.grid,
  (grid) => {
    lineCount.value = lineDividers(grid).length - 1
    positionCount.value = positionDividers(grid).length - 1
  }
)

const lineOptions = computed(() => lineRoleOptions(props.tees.map((tee) => tee.id)))
const positionOptions = positionRoleOptions()

function applyShape(): void {
  const lines = Math.round(Number(lineCount.value))
  const positions = Math.round(Number(positionCount.value))
  if (lines >= 1 && lines <= 40 && positions >= 1 && positions <= 40) {
    emit('shape', lines, positions)
  }
}

function onRole(list: 'lines' | 'positions', index: number, event: Event): void {
  emit('role', list, index, (event.target as HTMLSelectElement).value)
}

function focusRole(list: 'lines' | 'positions', index: number): void {
  document.getElementById(`role-${props.grid.id}-${list}-${index}`)?.focus()
}

defineExpose({ focusRole })
</script>

<template>
  <section class="panel grid-roles" :aria-label="t('template.gridSettings')" data-test="grid-role-editor">
    <h3>{{ t('template.gridSettings') }}</h3>
    <p class="muted">
      {{ t(`template.orientation.${grid.orientation}`) }}
      <button type="button" class="btn btn--small" :disabled="disabled" data-test="orientation" @click="emit('orientation')">
        {{ t('template.toggleOrientation') }}
      </button>
    </p>
    <form class="inline-form" @submit.prevent="applyShape">
      <label class="field">
        <span>{{ t('template.lineCount') }}</span>
        <input v-model.number="lineCount" type="number" min="1" max="40" :disabled="disabled" data-test="line-count" />
      </label>
      <label class="field">
        <span>{{ t('template.positionCount') }}</span>
        <input v-model.number="positionCount" type="number" min="1" max="40" :disabled="disabled" data-test="position-count" />
      </label>
      <button type="submit" class="btn btn--small" :disabled="disabled" data-test="apply-shape">{{ t('common.apply') }}</button>
    </form>

    <h4>{{ t('template.lines') }}</h4>
    <ol class="role-list">
      <li v-for="(role, i) in grid.lines" :key="`l${i}`">
        <label class="field field--inline">
          <span>{{ t('template.lineN', { n: i + 1 }) }}</span>
          <select :id="`role-${grid.id}-lines-${i}`" :value="role" :disabled="disabled" @change="onRole('lines', i, $event)">
            <option v-for="opt in lineOptions" :key="opt" :value="opt">{{ labels.lineLabel(opt) }}</option>
          </select>
        </label>
      </li>
    </ol>

    <h4>{{ t('template.positions.title') }}</h4>
    <ol class="role-list">
      <li v-for="(role, i) in grid.positions" :key="`p${i}`">
        <label class="field field--inline">
          <span>{{ t('template.positionN', { n: i + 1 }) }}</span>
          <select :id="`role-${grid.id}-positions-${i}`" :value="role" :disabled="disabled" @change="onRole('positions', i, $event)">
            <option v-for="opt in positionOptions" :key="opt" :value="opt">{{ labels.positionLabel(opt) }}</option>
          </select>
        </label>
      </li>
    </ol>
    <button type="button" class="btn btn--danger btn--small" :disabled="disabled" data-test="remove-grid" @click="emit('remove')">
      {{ t('template.removeGrid') }}
    </button>
  </section>
</template>
