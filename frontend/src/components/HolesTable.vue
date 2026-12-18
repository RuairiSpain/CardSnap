<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import type { CourseHole } from '../api/types'
import { validateHoles } from '../lib/course'

const props = defineProps<{ holes: CourseHole[]; holesCount: number; editable: boolean; busy: boolean }>()
const emit = defineEmits<{ save: [holes: CourseHole[]] }>()
const { t } = useI18n()

const rows = ref<CourseHole[]>(props.holes.map((hole) => ({ ...hole })))
watch(
  () => props.holes,
  (holes) => {
    rows.value = holes.map((hole) => ({ ...hole }))
  }
)

const errors = computed(() => validateHoles(rows.value, props.holesCount))
const parOut = computed(() => rows.value.filter((h) => h.number <= 9).reduce((s, h) => s + Number(h.par), 0))
const parIn = computed(() => rows.value.filter((h) => h.number >= 10).reduce((s, h) => s + Number(h.par), 0))

function update(index: number, key: 'par' | 'stroke_index', event: Event): void {
  const value = Number((event.target as HTMLInputElement).value)
  rows.value = rows.value.map((h, i) => (i === index ? { ...h, [key]: value } : h))
}

function save(): void {
  if (errors.value.length === 0) {
    emit('save', rows.value)
  }
}
</script>

<template>
  <section class="panel">
    <h2>{{ t('courses.holes') }}</h2>
    <div class="table-wrap">
      <table class="table table--compact" data-test="holes-table">
        <thead>
          <tr>
            <th scope="col">{{ t('courses.hole') }}</th>
            <th scope="col">{{ t('courses.par') }}</th>
            <th scope="col">{{ t('courses.strokeIndex') }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(hole, i) in rows" :key="hole.number">
            <th scope="row">{{ hole.number }}</th>
            <td>
              <input
                type="number"
                min="3"
                max="6"
                :value="hole.par"
                :disabled="!editable"
                :aria-label="t('courses.parForHole', { n: hole.number })"
                @input="update(i, 'par', $event)"
              />
            </td>
            <td>
              <input
                type="number"
                min="1"
                :max="holesCount"
                :value="hole.stroke_index"
                :disabled="!editable"
                :aria-label="t('courses.siForHole', { n: hole.number })"
                @input="update(i, 'stroke_index', $event)"
              />
            </td>
          </tr>
        </tbody>
        <tfoot>
          <tr>
            <th scope="row">{{ t('courses.parTotals') }}</th>
            <td colspan="2">{{ t('courses.parSummary', { out: parOut, in: parIn, total: parOut + parIn }) }}</td>
          </tr>
        </tfoot>
      </table>
    </div>
    <ul v-if="errors.length" class="alert alert--error list-plain" role="alert">
      <li v-for="code in errors" :key="code">{{ t(`courses.holeErrors.${code}`) }}</li>
    </ul>
    <button
      v-if="editable"
      type="button"
      class="btn btn--primary"
      :disabled="busy || errors.length > 0"
      data-test="save-holes"
      @click="save"
    >
      {{ t('common.save') }}
    </button>
  </section>
</template>
