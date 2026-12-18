<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import type { Course, LengthUnit, Tee, TeeWrite } from '../api/types'
import { blankTee, teeToWrite, totalLength, validateTee } from '../lib/course'

const props = defineProps<{ course: Course; tee: Tee | null; units: LengthUnit; busy: boolean }>()
const emit = defineEmits<{ save: [body: TeeWrite]; cancel: []; remove: [] }>()
const { t } = useI18n()

const form = ref<TeeWrite>(props.tee ? teeToWrite(props.tee) : blankTee(props.course, props.units))
const submitted = ref(false)

const NULLABLE = ['front9_course_rating', 'front9_slope_rating', 'back9_course_rating', 'back9_slope_rating'] as const

function toNumberOrNull(value: unknown): number | null {
  if (value === null || value === '' || value === undefined) {
    return null
  }
  const n = Number(value)
  return Number.isFinite(n) ? n : null
}

function normalized(): TeeWrite {
  const body: TeeWrite = {
    ...form.value,
    course_rating: Number(form.value.course_rating),
    slope_rating: Number(form.value.slope_rating),
    sort_order: Number(form.value.sort_order),
    holes: form.value.holes.map((h) => ({
      number: h.number,
      length: Number(h.length),
      par_override: toNumberOrNull(h.par_override),
      stroke_index_override: toNumberOrNull(h.stroke_index_override)
    }))
  }
  for (const key of NULLABLE) {
    body[key] = toNumberOrNull(form.value[key])
  }
  return body
}

const errors = computed(() => validateTee(normalized(), props.course))
const errorFields = computed(() => new Set(errors.value.map((e) => e.field)))
const total = computed(() => totalLength(normalized().holes))

function submit(): void {
  submitted.value = true
  if (errors.value.length === 0) {
    emit('save', normalized())
  }
}

function hasError(field: string): boolean {
  return submitted.value && errorFields.value.has(field)
}
</script>

<template>
  <form class="panel tee-editor" novalidate data-test="tee-editor" @submit.prevent="submit">
    <h3>{{ tee ? t('courses.editTee', { name: tee.name }) : t('courses.newTee') }}</h3>
    <div class="form-grid">
      <label class="field">
        <span>{{ t('common.name') }}</span>
        <input v-model="form.name" type="text" required maxlength="40" :aria-invalid="hasError('name')" data-test="tee-name" />
      </label>
      <label class="field">
        <span>{{ t('courses.colour') }}</span>
        <input v-model="form.colour" type="color" :aria-invalid="hasError('colour')" />
      </label>
      <label class="field">
        <span>{{ t('courses.gender') }}</span>
        <select v-model="form.gender">
          <option value="male">{{ t('teeGender.male') }}</option>
          <option value="female">{{ t('teeGender.female') }}</option>
          <option value="any">{{ t('teeGender.any') }}</option>
        </select>
      </label>
      <label class="field">
        <span>{{ t('courses.courseRating') }}</span>
        <input v-model.number="form.course_rating" type="number" step="0.1" min="20" max="90" :aria-invalid="hasError('course_rating')" />
      </label>
      <label class="field">
        <span>{{ t('courses.slopeRating') }}</span>
        <input v-model.number="form.slope_rating" type="number" min="55" max="155" :aria-invalid="hasError('slope_rating')" />
      </label>
      <label class="field">
        <span>{{ t('courses.front9Rating') }} ({{ t('common.optional') }})</span>
        <input v-model="form.front9_course_rating" type="number" step="0.1" :aria-invalid="hasError('front9_course_rating')" />
      </label>
      <label class="field">
        <span>{{ t('courses.front9Slope') }} ({{ t('common.optional') }})</span>
        <input v-model="form.front9_slope_rating" type="number" :aria-invalid="hasError('front9_slope_rating')" />
      </label>
      <label class="field">
        <span>{{ t('courses.back9Rating') }} ({{ t('common.optional') }})</span>
        <input v-model="form.back9_course_rating" type="number" step="0.1" :aria-invalid="hasError('back9_course_rating')" />
      </label>
      <label class="field">
        <span>{{ t('courses.back9Slope') }} ({{ t('common.optional') }})</span>
        <input v-model="form.back9_slope_rating" type="number" :aria-invalid="hasError('back9_slope_rating')" />
      </label>
      <label class="field">
        <span>{{ t('courses.lengthUnit') }}</span>
        <select v-model="form.length_unit">
          <option value="yards">{{ t('units.yards') }}</option>
          <option value="metres">{{ t('units.metres') }}</option>
        </select>
      </label>
      <label class="field">
        <span>{{ t('courses.sortOrder') }}</span>
        <input v-model.number="form.sort_order" type="number" min="0" />
      </label>
    </div>

    <div class="table-wrap">
      <table class="table table--compact">
        <thead>
          <tr>
            <th scope="col">{{ t('courses.hole') }}</th>
            <th scope="col">{{ t('courses.length') }} ({{ t(`units.short.${form.length_unit}`) }})</th>
            <th scope="col">{{ t('courses.parOverride') }}</th>
            <th scope="col">{{ t('courses.siOverride') }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="hole in form.holes" :key="hole.number">
            <th scope="row">{{ hole.number }}</th>
            <td>
              <input v-model.number="hole.length" type="number" min="0" max="999" :aria-label="t('courses.lengthForHole', { n: hole.number })" />
            </td>
            <td>
              <input v-model="hole.par_override" type="number" min="3" max="6" :aria-label="t('courses.parOverrideForHole', { n: hole.number })" />
            </td>
            <td>
              <input v-model="hole.stroke_index_override" type="number" min="1" :aria-label="t('courses.siOverrideForHole', { n: hole.number })" />
            </td>
          </tr>
        </tbody>
        <tfoot>
          <tr>
            <th scope="row">{{ t('courses.totalLength') }}</th>
            <td colspan="3">{{ total }} {{ t(`units.short.${form.length_unit}`) }}</td>
          </tr>
        </tfoot>
      </table>
    </div>

    <ul v-if="submitted && errors.length" class="alert alert--error list-plain" role="alert" data-test="tee-errors">
      <li v-for="(e, i) in errors" :key="i">{{ t(`courses.teeErrors.${e.code}`, { field: e.field }) }}</li>
    </ul>

    <div class="form-actions">
      <button type="submit" class="btn btn--primary" :disabled="busy" data-test="tee-save">{{ t('common.save') }}</button>
      <button type="button" class="btn" @click="emit('cancel')">{{ t('common.cancel') }}</button>
      <button v-if="tee" type="button" class="btn btn--danger" :disabled="busy" data-test="tee-delete" @click="emit('remove')">
        {{ t('common.delete') }}
      </button>
    </div>
  </form>
</template>
