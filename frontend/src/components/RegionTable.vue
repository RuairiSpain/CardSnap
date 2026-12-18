<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import type { DashboardGroupRow } from '../api/types'
import { useLocaleFormat } from '../composables/useLocaleFormat'
import { csvFilename, sortRows, toCsv, type SortDir } from '../lib/dashboard'
import { downloadBlob } from '../lib/download'
import { countryName } from '../lib/regions'

const props = defineProps<{ rows: DashboardGroupRow[]; kind: 'region' | 'country'; filenameHint?: string }>()
const emit = defineEmits<{ select: [string] }>()
const { t, locale } = useI18n()
const fmt = useLocaleFormat()

type Key = 'key' | 'clubs' | 'paid' | 'trial' | 'churned' | 'cards' | 'mrr_eur_minor' | 'auto_approve_rate' | 'csat_avg' | 'nps'
const COLUMNS: { key: Key; label: string }[] = [
  { key: 'clubs', label: 'platform.clubs' },
  { key: 'paid', label: 'platform.paid' },
  { key: 'trial', label: 'platform.trial' },
  { key: 'churned', label: 'platform.churned' },
  { key: 'cards', label: 'platform.cards' },
  { key: 'mrr_eur_minor', label: 'platform.mrrEur' },
  { key: 'auto_approve_rate', label: 'platform.autoApproveRate' },
  { key: 'csat_avg', label: 'platform.csat' },
  { key: 'nps', label: 'platform.nps' }
]
const sortKey = ref<Key>('cards')
const sortDir = ref<SortDir>('desc')

function name(key: string): string {
  return props.kind === 'region' ? t(`regions.${key}`) : countryName(key, String(locale.value))
}

const sorted = computed(() =>
  sortRows(
    props.rows.map((r) => ({ ...r, label: name(r.key) })) as (DashboardGroupRow & { label: string })[],
    sortKey.value === 'key' ? 'label' : sortKey.value,
    sortDir.value
  )
)

function sortBy(key: Key): void {
  if (sortKey.value === key) {
    sortDir.value = sortDir.value === 'asc' ? 'desc' : 'asc'
  } else {
    sortKey.value = key
    sortDir.value = key === 'key' ? 'asc' : 'desc'
  }
}

function ariaSort(key: Key): 'ascending' | 'descending' | 'none' {
  if (sortKey.value !== key) {
    return 'none'
  }
  return sortDir.value === 'asc' ? 'ascending' : 'descending'
}

function exportCsv(): void {
  const header = [props.kind, ...COLUMNS.map((c) => c.key)]
  const rows = sorted.value.map((r) => [r.key, ...COLUMNS.map((c) => r[c.key])])
  downloadBlob(new Blob([toCsv(header, rows)], { type: 'text/csv;charset=utf-8' }), csvFilename(['cardsnap', props.kind, props.filenameHint]))
}

function cell(row: DashboardGroupRow, key: Key): string {
  switch (key) {
    case 'mrr_eur_minor':
      return fmt.money(row.mrr_eur_minor, 'EUR')
    case 'auto_approve_rate':
      return fmt.percent(row.auto_approve_rate)
    case 'csat_avg':
      return row.csat_avg === null ? '–' : fmt.decimal1(row.csat_avg)
    case 'nps':
      return row.nps === null ? '–' : String(row.nps)
    default:
      return fmt.number(row[key] as number)
  }
}
</script>

<template>
  <div class="panel">
    <div class="toolbar">
      <h2>{{ kind === 'region' ? t('platform.byRegion') : t('platform.byCountry') }}</h2>
      <button type="button" class="btn btn--small" data-test="export-csv" @click="exportCsv">{{ t('platform.exportCsv') }}</button>
    </div>
    <div class="table-wrap">
      <table class="table table--compact" :data-test="`${kind}-table`">
        <thead>
          <tr>
            <th scope="col" :aria-sort="ariaSort('key')">
              <button type="button" class="btn btn--ghost btn--small" @click="sortBy('key')">
                {{ kind === 'region' ? t('platform.region') : t('platform.country') }}
              </button>
            </th>
            <th v-for="col in COLUMNS" :key="col.key" scope="col" :aria-sort="ariaSort(col.key)">
              <button type="button" class="btn btn--ghost btn--small" :data-test="`sort-${col.key}`" @click="sortBy(col.key)">
                {{ t(col.label) }}
              </button>
            </th>
          </tr>
        </thead>
        <tbody>
          <tr v-if="rows.length === 0">
            <td :colspan="COLUMNS.length + 1" class="muted">{{ t('platform.noData') }}</td>
          </tr>
          <tr v-for="row in sorted" :key="row.key">
            <th scope="row">
              <button type="button" class="btn btn--ghost btn--small" :data-test="`drill-${row.key}`" @click="emit('select', row.key)">
                {{ row.label }}
              </button>
            </th>
            <td v-for="col in COLUMNS" :key="col.key">{{ cell(row, col.key) }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
