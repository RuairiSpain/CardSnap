<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { Scorecard, ScorecardHole, ScorecardTotal } from '../api/types'
import { useLocaleFormat } from '../composables/useLocaleFormat'
import { scoreClass, splitNines, strokeDots } from '../lib/scorecard'

/** Hole-by-hole card: one column per hole, OUT/IN/TOTAL; strokes received are shown as dots next to the SI. */
const props = defineProps<{ card: Scorecard }>()
const { t } = useI18n()
const fmt = useLocaleFormat()

const nines = computed(() => {
  const { out, in: back } = splitNines(props.card.holes)
  return [
    { key: 'out', holes: out, total: props.card.totals.out },
    { key: 'in', holes: back, total: props.card.totals.in }
  ].filter((n) => n.holes.length > 0)
})
const stableford = computed(() => props.card.competition.format === 'stableford')

function num(value: number | null): string {
  return value === null ? '–' : String(value)
}

function length(hole: ScorecardHole | ScorecardTotal): string {
  if (hole.length === null || !props.card.tee.length_unit) {
    return '–'
  }
  return fmt.length(hole.length, props.card.tee.length_unit)
}
</script>

<template>
  <div class="scorecard-grid" data-test="scorecard-grid">
    <div v-for="nine in nines" :key="nine.key" class="table-wrap">
      <table class="table table--compact scorecard">
        <caption class="visually-hidden">{{ t(`scorecard.${nine.key}`) }}</caption>
        <thead>
          <tr>
            <th scope="col">{{ t('scorecard.hole') }}</th>
            <th v-for="h in nine.holes" :key="h.hole" scope="col">{{ h.hole }}</th>
            <th scope="col">{{ t(`scorecard.${nine.key}`) }}</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <th scope="row">{{ t('scorecard.length') }}</th>
            <td v-for="h in nine.holes" :key="h.hole">{{ length(h) }}</td>
            <td>{{ length(nine.total) }}</td>
          </tr>
          <tr>
            <th scope="row">{{ t('scorecard.par') }}</th>
            <td v-for="h in nine.holes" :key="h.hole">{{ h.par }}</td>
            <td>{{ nine.total.par }}</td>
          </tr>
          <tr>
            <th scope="row">{{ t('scorecard.strokeIndex') }}</th>
            <td v-for="h in nine.holes" :key="h.hole">
              {{ h.stroke_index ?? '–' }}
              <span v-if="h.strokes_received" class="stroke-dots" :title="t('scorecard.strokesReceived', h.strokes_received)">
                {{ strokeDots(h.strokes_received) }}
              </span>
            </td>
            <td>{{ nine.total.strokes_received ? strokeDots(nine.total.strokes_received) : '' }}</td>
          </tr>
          <tr class="scorecard__gross">
            <th scope="row">{{ t('scorecard.gross') }}</th>
            <td v-for="h in nine.holes" :key="h.hole" :class="`score--${scoreClass(h.gross, h.par)}`" :data-test="`gross-${h.hole}`">
              {{ h.pickup && h.gross === null ? t('scorecard.pickup') : num(h.gross) }}
            </td>
            <td>{{ num(nine.total.gross) }}</td>
          </tr>
          <tr>
            <th scope="row">{{ t('scorecard.net') }}</th>
            <td v-for="h in nine.holes" :key="h.hole">{{ num(h.net) }}</td>
            <td>{{ num(nine.total.net) }}</td>
          </tr>
          <tr>
            <th scope="row">{{ stableford ? t('scorecard.points') : t('scorecard.netPoints') }}</th>
            <td v-for="h in nine.holes" :key="h.hole">{{ h.points }}</td>
            <td>{{ nine.total.points }}</td>
          </tr>
          <tr v-if="stableford">
            <th scope="row">{{ t('scorecard.grossPoints') }}</th>
            <td v-for="h in nine.holes" :key="h.hole">{{ h.gross_points }}</td>
            <td>{{ nine.total.gross_points }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <p class="scorecard__total" data-test="scorecard-total">
      {{ t('scorecard.totalLine', { gross: num(card.totals.total.gross), net: num(card.totals.total.net), points: card.totals.total.points }) }}
    </p>
  </div>
</template>
