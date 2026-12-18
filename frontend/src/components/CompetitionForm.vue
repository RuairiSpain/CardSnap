<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import type { Competition, CompetitionWrite, Course, Division } from '../api/types'
import { todayIso } from '../lib/format'
import { formatHandicap, parseHandicap } from '../lib/handicap'

const props = defineProps<{
  initial: Competition | null
  courses: Course[]
  defaultAllowance: number
  busy: boolean
}>()
const emit = defineEmits<{ submit: [body: CompetitionWrite]; cancel: [] }>()
const { t } = useI18n()

interface DivisionRow {
  id?: string
  name: string
  min: string
  max: string
}

const name = ref(props.initial?.name ?? '')
const playedOn = ref(props.initial?.played_on ?? todayIso())
const courseId = ref(props.initial?.course_id ?? props.courses[0]?.id ?? '')
const teeIds = ref<string[]>(props.initial?.tee_ids.slice() ?? [])
const format = ref(props.initial?.format ?? 'stableford')
const basis = ref(props.initial?.scoring_basis ?? 'net')
const allowance = ref(props.initial?.allowance_pct ?? props.defaultAllowance)
const holes = ref<9 | 18>(props.initial?.holes ?? 18)
const nine = ref(props.initial?.nine ?? 'front')
const pcc = ref(props.initial?.pcc ?? 0)
const divisions = ref<DivisionRow[]>(
  (props.initial?.divisions ?? []).map((d) => ({
    id: d.id,
    name: d.name,
    min: formatHandicap(d.min_handicap_index),
    max: formatHandicap(d.max_handicap_index)
  }))
)
const submitted = ref(false)

const course = computed(() => props.courses.find((c) => c.id === courseId.value))
const needsNine = computed(() => holes.value === 9 && course.value?.holes_count === 18)

function toggleTee(id: string, checked: boolean): void {
  teeIds.value = checked ? [...teeIds.value, id] : teeIds.value.filter((x) => x !== id)
}

function onCourse(): void {
  teeIds.value = []
  holes.value = course.value?.holes_count ?? 18
}

function parseDivisionBound(value: string): number | null {
  return value.trim() === '' ? null : parseHandicap(value)
}

const errors = computed(() => {
  const list: string[] = []
  if (!name.value.trim()) {
    list.push('name')
  }
  if (!courseId.value) {
    list.push('course')
  }
  if (teeIds.value.length === 0) {
    list.push('tees')
  }
  if (!(allowance.value >= 0 && allowance.value <= 100)) {
    list.push('allowance')
  }
  if (!(pcc.value >= -1 && pcc.value <= 3)) {
    list.push('pcc')
  }
  if (
    divisions.value.some((d) => {
      const min = parseDivisionBound(d.min)
      const max = parseDivisionBound(d.max)
      return !d.name.trim() || min === null || max === null || min > max
    })
  ) {
    list.push('divisions')
  }
  return list
})

function addDivision(): void {
  divisions.value = [...divisions.value, { name: '', min: '+10', max: '54' }]
}

function removeDivision(index: number): void {
  divisions.value = divisions.value.filter((_, i) => i !== index)
}

function submit(): void {
  submitted.value = true
  if (errors.value.length) {
    return
  }
  const body: CompetitionWrite = {
    name: name.value.trim(),
    played_on: playedOn.value,
    course_id: courseId.value,
    tee_ids: teeIds.value,
    format: format.value,
    scoring_basis: basis.value,
    allowance_pct: Number(allowance.value),
    holes: holes.value,
    nine: needsNine.value ? nine.value : null,
    pcc: Number(pcc.value),
    divisions: divisions.value.map(
      (d, i): Division => ({
        ...(d.id ? { id: d.id } : {}),
        name: d.name.trim(),
        min_handicap_index: parseDivisionBound(d.min) as number,
        max_handicap_index: parseDivisionBound(d.max) as number,
        sort_order: i
      })
    )
  }
  emit('submit', body)
}
</script>

<template>
  <form class="panel" novalidate data-test="competition-form" @submit.prevent="submit">
    <div class="form-grid">
      <label class="field">
        <span>{{ t('common.name') }}</span>
        <input v-model="name" type="text" required maxlength="120" data-test="comp-name" />
      </label>
      <label class="field">
        <span>{{ t('common.date') }}</span>
        <input v-model="playedOn" type="date" required />
      </label>
      <label class="field">
        <span>{{ t('competitions.course') }}</span>
        <select v-model="courseId" data-test="comp-course" @change="onCourse">
          <option v-for="c in courses" :key="c.id" :value="c.id">{{ c.name }}</option>
        </select>
      </label>
      <fieldset class="field">
        <legend>{{ t('competitions.tees') }}</legend>
        <label v-for="tee in course?.tees ?? []" :key="tee.id" class="check">
          <input
            type="checkbox"
            :checked="teeIds.includes(tee.id)"
            :data-test="`tee-${tee.id}`"
            @change="toggleTee(tee.id, ($event.target as HTMLInputElement).checked)"
          />
          {{ tee.name }}
        </label>
        <p v-if="(course?.tees ?? []).length === 0" class="muted">{{ t('competitions.noTees') }}</p>
      </fieldset>
      <label class="field">
        <span>{{ t('competitions.format') }}</span>
        <select v-model="format">
          <option value="stroke">{{ t('format.stroke') }}</option>
          <option value="stableford">{{ t('format.stableford') }}</option>
          <option value="par_bogey">{{ t('format.par_bogey') }}</option>
        </select>
      </label>
      <label class="field">
        <span>{{ t('competitions.basis') }}</span>
        <select v-model="basis">
          <option value="net">{{ t('basis.net') }}</option>
          <option value="gross">{{ t('basis.gross') }}</option>
        </select>
      </label>
      <label class="field">
        <span>{{ t('competitions.allowance') }}</span>
        <input v-model.number="allowance" type="number" min="0" max="100" />
      </label>
      <label class="field">
        <span>{{ t('competitions.holes') }}</span>
        <select v-model.number="holes">
          <option :value="18">18</option>
          <option :value="9">9</option>
        </select>
      </label>
      <label v-if="needsNine" class="field">
        <span>{{ t('competitions.nine') }}</span>
        <select v-model="nine" data-test="comp-nine">
          <option value="front">{{ t('nine.front') }}</option>
          <option value="back">{{ t('nine.back') }}</option>
        </select>
      </label>
      <label class="field">
        <span>{{ t('competitions.pcc') }}</span>
        <input v-model.number="pcc" type="number" min="-1" max="3" />
      </label>
    </div>

    <fieldset class="field">
      <legend>{{ t('competitions.divisions') }}</legend>
      <div v-for="(d, i) in divisions" :key="i" class="inline-form">
        <label class="field">
          <span>{{ t('common.name') }}</span>
          <input v-model="d.name" type="text" maxlength="60" />
        </label>
        <label class="field">
          <span>{{ t('competitions.minHi') }}</span>
          <input v-model="d.min" type="text" inputmode="decimal" />
        </label>
        <label class="field">
          <span>{{ t('competitions.maxHi') }}</span>
          <input v-model="d.max" type="text" inputmode="decimal" />
        </label>
        <button type="button" class="btn btn--small" :aria-label="t('competitions.removeDivision')" @click="removeDivision(i)">
          {{ t('common.delete') }}
        </button>
      </div>
      <button type="button" class="btn btn--small" data-test="add-division" @click="addDivision">
        {{ t('competitions.addDivision') }}
      </button>
    </fieldset>

    <ul v-if="submitted && errors.length" class="alert alert--error list-plain" role="alert" data-test="comp-errors">
      <li v-for="e in errors" :key="e">{{ t(`competitions.formErrors.${e}`) }}</li>
    </ul>
    <div class="form-actions">
      <button type="submit" class="btn btn--primary" :disabled="busy" data-test="comp-submit">{{ t('common.save') }}</button>
      <button type="button" class="btn" @click="emit('cancel')">{{ t('common.cancel') }}</button>
    </div>
  </form>
</template>
