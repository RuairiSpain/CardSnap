<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { useLocaleFormat } from '../composables/useLocaleFormat'
import { buildTrend, DEFAULT_BOX, type TrendPoint } from '../lib/trend'

const props = withDefaults(defineProps<{ points: TrendPoint[]; label: string; mode?: 'bars' | 'line' }>(), { mode: 'bars' })
const { t } = useI18n()
const fmt = useLocaleFormat()
const box = DEFAULT_BOX
const model = computed(() => buildTrend(props.points, box))
const total = computed(() => props.points.reduce((sum, p) => sum + p.value, 0))
</script>

<template>
  <figure class="trend" data-test="trend-chart">
    <figcaption class="trend__caption">
      {{ label }} <span class="muted">· {{ t('platform.total') }} {{ fmt.number(total) }}</span>
    </figcaption>
    <p v-if="model.empty" class="muted">{{ t('platform.noData') }}</p>
    <svg
      v-else
      :viewBox="`0 0 ${box.width} ${box.height}`"
      class="trend__svg"
      role="img"
      :aria-label="t('platform.chartAria', { label, total: fmt.number(total) })"
      preserveAspectRatio="none"
    >
      <g class="trend__grid">
        <line v-for="tick in model.yTicks" :key="tick.value" :x1="box.padding.left" :x2="box.width - box.padding.right" :y1="tick.y" :y2="tick.y" />
        <text v-for="tick in model.yTicks" :key="`l${tick.value}`" :x="box.padding.left - 6" :y="tick.y + 4" text-anchor="end">
          {{ fmt.number(tick.value) }}
        </text>
      </g>
      <template v-if="mode === 'bars'">
        <rect
          v-for="bar in model.bars"
          :key="bar.period"
          class="trend__bar"
          :x="bar.x"
          :y="bar.y"
          :width="bar.width"
          :height="bar.height"
        >
          <title>{{ fmt.date(bar.period) }}: {{ fmt.number(bar.value) }}</title>
        </rect>
      </template>
      <template v-else>
        <path class="trend__area" :d="model.area" />
        <path class="trend__line" :d="model.line" />
      </template>
      <text v-for="lbl in model.xLabels" :key="lbl.period" class="trend__x" :x="lbl.x" :y="box.height - 8" text-anchor="middle">
        {{ fmt.date(lbl.period) }}
      </text>
    </svg>
    <table class="visually-hidden">
      <caption>{{ label }}</caption>
      <tbody>
        <tr v-for="p in points" :key="p.period">
          <th scope="row">{{ fmt.date(p.period) }}</th>
          <td>{{ p.value }}</td>
        </tr>
      </tbody>
    </table>
  </figure>
</template>
