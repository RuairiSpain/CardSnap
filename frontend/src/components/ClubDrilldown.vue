<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { DashboardClub } from '../api/types'
import { useLocaleFormat } from '../composables/useLocaleFormat'
import { csatTone, csvFilename, npsTone, toCsv } from '../lib/dashboard'
import { downloadBlob } from '../lib/download'
import FeedbackList from './FeedbackList.vue'
import KpiCard from './KpiCard.vue'
import TrendChart from './TrendChart.vue'
import UsageMeter from './UsageMeter.vue'

/** Platform view of one club: profile, plan, usage vs cap, scans trend, accuracy, satisfaction and feedback. */
const props = defineProps<{ data: DashboardClub }>()
const { t } = useI18n()
const fmt = useLocaleFormat()

const points = computed(() => props.data.series.map((p) => ({ period: p.period, value: p.cards })))

function exportSeries(): void {
  const rows = props.data.series.map((p) => [p.period, p.cards, p.approved, p.auto_approved, p.feedback])
  const csv = toCsv(['period', 'cards', 'approved', 'auto_approved', 'feedback'], rows)
  downloadBlob(new Blob([csv], { type: 'text/csv;charset=utf-8' }), csvFilename(['cardsnap', props.data.club.name, 'scans']))
}
</script>

<template>
  <div class="club-drilldown" data-test="club-drilldown">
    <section class="panel">
      <h2>{{ data.club.name }}</h2>
      <dl class="stats">
        <div>
          <dt>{{ t('platform.country') }}</dt>
          <dd>{{ data.club.country }} · {{ t(`regions.${data.club.region}`) }}</dd>
        </div>
        <div>
          <dt>{{ t('platform.plan') }}</dt>
          <dd>
            {{ t(`plans.${data.subscription.plan_code}`) }}
            <span class="badge" :class="`badge--lc-${data.subscription.lifecycle}`">{{ t(`platform.lifecycle.${data.subscription.lifecycle}`) }}</span>
          </dd>
        </div>
        <div>
          <dt>{{ t('platform.mrr') }}</dt>
          <dd>{{ data.club.currency ? fmt.money(data.subscription.mrr_minor, data.club.currency) : '–' }}</dd>
        </div>
        <div>
          <dt>{{ t('platform.members') }}</dt>
          <dd>{{ fmt.number(data.members_count) }}</dd>
        </div>
        <div>
          <dt>{{ t('platform.golfers') }}</dt>
          <dd>{{ fmt.number(data.golfers_count) }}</dd>
        </div>
        <div>
          <dt>{{ t('platform.competitions') }}</dt>
          <dd>
            <RouterLink :to="{ name: 'admin-club-competitions', params: { clubId: data.club.id } }" data-test="club-competitions-link">
              {{ fmt.number(data.competitions_count) }}
            </RouterLink>
          </dd>
        </div>
        <div>
          <dt>{{ t('platform.lastActivity') }}</dt>
          <dd>{{ fmt.dateTime(data.last_activity_at) }}</dd>
        </div>
        <div>
          <dt>{{ t('platform.createdAt') }}</dt>
          <dd>{{ fmt.date(data.club.created_at) }}</dd>
        </div>
      </dl>
      <UsageMeter :usage="data.usage" />
    </section>

    <div class="kpi-grid">
      <KpiCard :label="t('platform.cardsInRange')" :value="fmt.number(data.cards_in_range)" />
      <KpiCard :label="t('platform.autoApproveRate')" :value="fmt.percent(data.quality.auto_approve_rate)" />
      <KpiCard :label="t('platform.avgConfidence')" :value="fmt.percent(data.quality.avg_confidence)" />
      <KpiCard :label="t('platform.correctionRate')" :value="fmt.percent(data.quality.correction_rate)" />
      <KpiCard
        :label="t('platform.csat')"
        :value="data.satisfaction.csat_avg === null ? '–' : fmt.decimal1(data.satisfaction.csat_avg)"
        :hint="t('platform.responses', data.satisfaction.responses)"
        :tone="csatTone(data.satisfaction.csat_avg)"
      />
      <KpiCard :label="t('platform.nps')" :value="data.satisfaction.nps === null ? '–' : String(data.satisfaction.nps)" :tone="npsTone(data.satisfaction.nps)" />
      <KpiCard :label="t('platform.openFeedback')" :value="fmt.number(data.satisfaction.open_feedback)" />
    </div>

    <section class="panel">
      <div class="toolbar">
        <h2>{{ t('platform.scansTrend') }}</h2>
        <button type="button" class="btn btn--small" data-test="export-series" @click="exportSeries">{{ t('platform.exportCsv') }}</button>
      </div>
      <TrendChart :points="points" :label="t('platform.cards')" />
      <ul class="list-plain status-counts">
        <li v-for="(n, status) in data.scans_by_status" :key="status">{{ t(`scanStatus.${status}`) }}: {{ fmt.number(n) }}</li>
      </ul>
    </section>

    <section class="panel">
      <h2>{{ t('platform.feedback') }}</h2>
      <FeedbackList :items="data.feedback" />
    </section>
  </div>
</template>
