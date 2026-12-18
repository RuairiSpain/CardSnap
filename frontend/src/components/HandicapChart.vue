<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { HandicapHistoryEntry, Round } from '../api/types'
import { useLocaleFormat } from '../composables/useLocaleFormat'
import { buildHandicapChart } from '../lib/chart'

const props = defineProps<{ history: HandicapHistoryEntry[]; rounds: Round[] }>()
const { t } = useI18n()
const fmt = useLocaleFormat()

const WIDTH = 640
const HEIGHT = 240
const PADDING = { top: 16, right: 16, bottom: 28, left: 44 }

const model = computed(() =>
  buildHandicapChart(
    props.history.map((h) => ({ date: h.effective_date, value: h.handicap_index })),
    props.rounds
      .filter((r) => r.score_differential !== null)
      .map((r) => ({ date: r.played_on, value: r.score_differential as number })),
    { width: WIDTH, height: HEIGHT, padding: PADDING }
  )
)
</script>

<template>
  <figure class="hcp-chart" data-test="handicap-chart">
    <p v-if="model.empty" class="muted">{{ t('golfers.chartEmpty') }}</p>
    <svg
      v-else
      :viewBox="`0 0 ${WIDTH} ${HEIGHT}`"
      role="img"
      :aria-label="t('golfers.chartLabel', { entries: history.length, rounds: model.diffPoints.length })"
      preserveAspectRatio="xMidYMid meet"
    >
      <g class="hcp-chart__grid">
        <g v-for="tick in model.yTicks" :key="tick.value">
          <line :x1="PADDING.left" :x2="WIDTH - PADDING.right" :y1="tick.y" :y2="tick.y" />
          <text :x="PADDING.left - 6" :y="tick.y + 4" text-anchor="end">{{ fmt.decimal1(tick.value) }}</text>
        </g>
        <text v-for="tick in model.xTicks" :key="tick.date" :x="tick.x" :y="HEIGHT - 8" text-anchor="middle">
          {{ fmt.date(tick.date) }}
        </text>
      </g>
      <path class="hcp-chart__line" :d="model.hiPath" fill="none" />
      <circle v-for="p in model.hiPoints" :key="`h${p.date}${p.value}`" class="hcp-chart__hi" :cx="p.x" :cy="p.y" r="3">
        <title>{{ t('golfers.chartHiPoint', { date: fmt.date(p.date), value: fmt.handicap(p.value) }) }}</title>
      </circle>
      <rect
        v-for="(p, i) in model.diffPoints"
        :key="`d${i}`"
        class="hcp-chart__diff"
        :x="p.x - 3"
        :y="p.y - 3"
        width="6"
        height="6"
      >
        <title>{{ t('golfers.chartDiffPoint', { date: fmt.date(p.date), value: fmt.decimal1(p.value) }) }}</title>
      </rect>
    </svg>
    <figcaption class="hcp-chart__legend">
      <span class="legend legend--hi">{{ t('golfers.legendHi') }}</span>
      <span class="legend legend--diff">{{ t('golfers.legendDiff') }}</span>
    </figcaption>
  </figure>
</template>
