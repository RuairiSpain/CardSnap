<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { DashboardSummary } from '../api/types'
import { useLocaleFormat } from '../composables/useLocaleFormat'
import { csatTone, npsTone } from '../lib/dashboard'
import KpiCard from './KpiCard.vue'

const props = defineProps<{ summary: DashboardSummary }>()
const { t } = useI18n()
const fmt = useLocaleFormat()

const s = computed(() => props.summary)
const mrr = computed(() => s.value.revenue.mrr.map((m) => fmt.money(m.amount_minor, m.currency)).join(' · ') || '–')
const arr = computed(() => s.value.revenue.arr.map((m) => fmt.money(m.amount_minor, m.currency)).join(' · ') || '–')
</script>

<template>
  <div class="dashboard-kpis" data-test="dashboard-kpis">
    <h2 class="visually-hidden">{{ t('platform.kpis') }}</h2>
    <div class="kpi-grid">
      <KpiCard
        :label="t('platform.clubs')"
        :value="fmt.number(s.clubs.total)"
        :hint="t('platform.clubsHint', { active: s.clubs.active, trial: s.clubs.trial, paid: s.clubs.paid, churned: s.clubs.churned })"
      />
      <KpiCard :label="t('platform.newClubs')" :value="fmt.number(s.clubs.new_in_range)" />
      <KpiCard :label="t('platform.staffUsers')" :value="fmt.number(s.staff_users)" />
      <KpiCard :label="t('platform.cardsToday')" :value="fmt.number(s.cards.today)" />
      <KpiCard :label="t('platform.cards7d')" :value="fmt.number(s.cards.last_7_days)" />
      <KpiCard :label="t('platform.cards30d')" :value="fmt.number(s.cards.last_30_days)" />
      <KpiCard :label="t('platform.cardsMtd')" :value="fmt.number(s.cards.month_to_date)" />
      <KpiCard :label="t('platform.cards12m')" :value="fmt.number(s.cards.last_12_months)" />
      <KpiCard :label="t('platform.mrr')" :value="mrr" :hint="t('platform.eurEquivalent', { amount: fmt.money(s.revenue.mrr_eur_minor, 'EUR') })" />
      <KpiCard :label="t('platform.arr')" :value="arr" :hint="t('platform.eurEquivalent', { amount: fmt.money(s.revenue.arr_eur_minor, 'EUR') })" />
      <KpiCard
        :label="t('platform.trialConversion')"
        :value="fmt.percent(s.trial_conversion.rate)"
        :hint="t('platform.conversionHint', { converted: s.trial_conversion.converted, cohort: s.trial_conversion.cohort })"
      />
      <KpiCard
        :label="t('platform.aiCost30d')"
        :value="fmt.money(s.costs.ai_cost_last_30_days_eur_minor, 'EUR')"
        :hint="t('platform.grossMargin', { pct: fmt.percent(s.costs.gross_margin) })"
      />
      <KpiCard :label="t('platform.autoApproveRate')" :value="fmt.percent(s.quality.auto_approve_rate)" />
      <KpiCard :label="t('platform.avgConfidence')" :value="fmt.percent(s.quality.avg_confidence)" />
      <KpiCard :label="t('platform.correctionRate')" :value="fmt.percent(s.quality.correction_rate)" />
      <KpiCard
        :label="t('platform.csat')"
        :value="s.satisfaction.csat_avg === null ? '–' : fmt.decimal1(s.satisfaction.csat_avg)"
        :hint="t('platform.responses', s.satisfaction.responses)"
        :tone="csatTone(s.satisfaction.csat_avg)"
      />
      <KpiCard
        :label="t('platform.nps')"
        :value="s.satisfaction.nps === null ? '–' : String(s.satisfaction.nps)"
        :hint="t('platform.responses', s.satisfaction.nps_responses)"
        :tone="npsTone(s.satisfaction.nps)"
      />
      <KpiCard :label="t('platform.openFeedback')" :value="fmt.number(s.satisfaction.open_feedback)" />
    </div>
    <div class="grid-2">
      <section class="panel">
        <h2>{{ t('platform.scansByStatus') }}</h2>
        <ul class="list-plain status-counts" data-test="scans-by-status">
          <li v-for="(n, status) in s.scans_by_status" :key="status">{{ t(`scanStatus.${status}`) }}: {{ fmt.number(n) }}</li>
        </ul>
      </section>
      <section class="panel">
        <h2>{{ t('platform.planMix') }}</h2>
        <ul class="list-plain" data-test="plan-mix">
          <li v-for="p in s.plan_mix" :key="p.plan_code">{{ t(`plans.${p.plan_code}`) }}: {{ fmt.number(p.clubs) }}</li>
        </ul>
        <ul v-if="s.revenue.by_plan.length" class="list-plain muted">
          <li v-for="p in s.revenue.by_plan" :key="`${p.plan_code}-${p.currency}`">
            {{ t(`plans.${p.plan_code}`) }} ({{ p.currency }}): {{ fmt.money(p.mrr_minor, p.currency) }} · {{ t('platform.clubsCount', p.clubs) }}
          </li>
        </ul>
      </section>
    </div>
  </div>
</template>
