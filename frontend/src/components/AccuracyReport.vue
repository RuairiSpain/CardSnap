<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { Accuracy, CountTotal } from '../api/types'
import { useLocaleFormat } from '../composables/useLocaleFormat'

const props = defineProps<{ report: Accuracy }>()
const { t } = useI18n()
const fmt = useLocaleFormat()

function accuracy(row: CountTotal | { total: number; corrected: number }): number | null {
  return row.total > 0 ? 1 - row.corrected / row.total : null
}

const bands = computed(() => Object.entries(props.report.by_band) as [string, CountTotal][])
const kinds = computed(() => Object.entries(props.report.by_kind) as [string, CountTotal][])
</script>

<template>
  <div class="stack" data-test="accuracy-report">
    <dl class="stats stats--big">
      <div><dt>{{ t('accuracy.scansReviewed') }}</dt><dd>{{ fmt.number(report.scans_reviewed) }}</dd></div>
      <div><dt>{{ t('accuracy.cellsTotal') }}</dt><dd>{{ fmt.number(report.cells_total) }}</dd></div>
      <div><dt>{{ t('accuracy.cellsCorrected') }}</dt><dd>{{ fmt.number(report.cells_corrected) }}</dd></div>
      <div><dt>{{ t('accuracy.cellAccuracy') }}</dt><dd>{{ fmt.percent(report.cell_accuracy) }}</dd></div>
      <div><dt>{{ t('accuracy.autoApproved') }}</dt><dd>{{ fmt.number(report.auto_approved_scans) }}</dd></div>
    </dl>
    <div class="grid-2">
      <table class="table table--compact">
        <caption>{{ t('accuracy.byBand') }}</caption>
        <thead>
          <tr><th scope="col">{{ t('accuracy.band') }}</th><th scope="col">{{ t('accuracy.cellsTotal') }}</th><th scope="col">{{ t('accuracy.cellsCorrected') }}</th><th scope="col">{{ t('accuracy.cellAccuracy') }}</th></tr>
        </thead>
        <tbody>
          <tr v-for="[band, row] in bands" :key="band">
            <th scope="row">{{ t(`band.${band}`) }}</th>
            <td>{{ fmt.number(row.total) }}</td>
            <td>{{ fmt.number(row.corrected) }}</td>
            <td>{{ fmt.percent(accuracy(row)) }}</td>
          </tr>
        </tbody>
      </table>
      <table class="table table--compact">
        <caption>{{ t('accuracy.byKind') }}</caption>
        <thead>
          <tr><th scope="col">{{ t('accuracy.kind') }}</th><th scope="col">{{ t('accuracy.cellsTotal') }}</th><th scope="col">{{ t('accuracy.cellsCorrected') }}</th><th scope="col">{{ t('accuracy.cellAccuracy') }}</th></tr>
        </thead>
        <tbody>
          <tr v-for="[kind, row] in kinds" :key="kind">
            <th scope="row">{{ t(`cellKind.${kind}`) }}</th>
            <td>{{ fmt.number(row.total) }}</td>
            <td>{{ fmt.number(row.corrected) }}</td>
            <td>{{ fmt.percent(accuracy(row)) }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <table class="table table--compact">
      <caption>{{ t('accuracy.byTemplate') }}</caption>
      <thead>
        <tr><th scope="col">{{ t('capture.course') }}</th><th scope="col">{{ t('template.version') }}</th><th scope="col">{{ t('accuracy.cellsTotal') }}</th><th scope="col">{{ t('accuracy.cellAccuracy') }}</th></tr>
      </thead>
      <tbody>
        <tr v-for="row in report.by_template" :key="row.template_id">
          <th scope="row">{{ row.course_name }}</th>
          <td>{{ row.version }}</td>
          <td>{{ fmt.number(row.total) }}</td>
          <td>{{ fmt.percent(accuracy(row)) }}</td>
        </tr>
      </tbody>
    </table>
    <table class="table table--compact">
      <caption>{{ t('accuracy.weekly') }}</caption>
      <thead>
        <tr><th scope="col">{{ t('accuracy.weekStart') }}</th><th scope="col">{{ t('accuracy.cellsTotal') }}</th><th scope="col">{{ t('accuracy.cellAccuracy') }}</th></tr>
      </thead>
      <tbody>
        <tr v-for="w in report.weekly" :key="w.week_start">
          <th scope="row">{{ fmt.date(w.week_start) }}</th>
          <td>{{ fmt.number(w.cells_total) }}</td>
          <td>
            <span class="bar" :style="{ width: `${(accuracy({ total: w.cells_total, corrected: w.cells_corrected }) ?? 0) * 100}%` }" aria-hidden="true" />
            {{ fmt.percent(accuracy({ total: w.cells_total, corrected: w.cells_corrected })) }}
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
