<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute } from 'vue-router'
import type { BillingInterval, Currency, PaidPlanCode } from '../api/types'
import ErrorBanner from '../components/ErrorBanner.vue'
import UsageMeter from '../components/UsageMeter.vue'
import { useAsync } from '../composables/useAsync'
import { useLocaleFormat } from '../composables/useLocaleFormat'
import { CURRENCIES, overagePrice, paidPlans, planPrice, suggestCurrency } from '../lib/plans'
import { useBillingStore } from '../stores/billing'
import { useClubStore } from '../stores/club'

const { t } = useI18n()
const route = useRoute()
const billing = useBillingStore()
const club = useClubStore()
const fmt = useLocaleFormat()
const page = useAsync()
const action = useAsync()

const info = computed(() => billing.billing)
const canManage = computed(() => info.value?.can_manage === true)
const hasSubscription = computed(() => !!info.value && info.value.plan_code !== 'trial')
const currencyLocked = computed(() => info.value?.currency ?? club.club?.settings.currency ?? null)
const currency = ref<Currency>('EUR')
const interval = ref<BillingInterval>('month')
const plans = computed(() => paidPlans(billing.plans))
const checkoutState = computed(() => {
  const value = route.query.checkout
  return value === 'success' || value === 'cancel' ? value : null
})

watch(
  () => [currencyLocked.value, club.club?.country] as const,
  ([locked, country]) => {
    currency.value = suggestCurrency(locked, country)
  },
  { immediate: true }
)

function choose(code: PaidPlanCode): Promise<unknown> {
  return action.run(() => billing.checkout(code, interval.value, currency.value), { toast: true })
}

function limit(value: number | null): string {
  return value === null ? t('billing.unlimited') : fmt.number(value)
}

onMounted(() => page.run(() => billing.load()))
</script>

<template>
  <section class="page">
    <h1>{{ t('nav.billing') }}</h1>
    <p v-if="checkoutState === 'success'" class="alert alert--ok" role="status" data-test="checkout-success">{{ t('billing.checkoutSuccess') }}</p>
    <p v-if="checkoutState === 'cancel'" class="alert alert--info" role="status" data-test="checkout-cancel">{{ t('billing.checkoutCancel') }}</p>
    <ErrorBanner :error="page.error.value" />

    <template v-if="info">
      <p v-if="info.subscription_status === 'past_due'" class="alert alert--warn" role="alert" data-test="past-due">{{ t('billing.pastDue') }}</p>
      <div class="grid-2">
        <section class="panel" data-test="current-plan">
          <h2>{{ t('billing.currentPlan') }}</h2>
          <p class="lead">{{ t(`plans.${info.plan_code}`) }}</p>
          <dl class="stats">
            <div><dt>{{ t('common.status') }}</dt><dd>{{ t(`subscriptionStatus.${info.subscription_status}`) }}</dd></div>
            <div v-if="info.interval"><dt>{{ t('billing.interval') }}</dt><dd>{{ t(`billing.intervals.${info.interval}`) }}</dd></div>
            <div v-if="info.current_period_end"><dt>{{ t('billing.periodEnd') }}</dt><dd>{{ fmt.date(info.current_period_end) }}</dd></div>
            <div v-if="info.trial_ends_at"><dt>{{ t('billing.trialEnds') }}</dt><dd>{{ fmt.date(info.trial_ends_at) }}</dd></div>
          </dl>
          <p v-if="info.plan_code === 'trial'" data-test="trial-offer">
            {{ t('billing.trialSummary', { cards: billing.trial.cards, duration: t(`duration.${billing.trial.duration.unit}`, billing.trial.duration.count) }) }}
          </p>
          <p v-if="info.cancel_at_period_end" class="alert alert--warn">{{ t('billing.cancelAtPeriodEnd') }}</p>
          <button v-if="canManage && hasSubscription" type="button" class="btn" :disabled="billing.redirecting" data-test="portal" @click="action.run(() => billing.openPortal(), { toast: true })">
            {{ t('billing.manage') }}
          </button>
          <p v-if="!canManage" class="muted" data-test="read-only">{{ t('billing.ownerOnly') }}</p>
        </section>
        <UsageMeter :usage="info.usage" />
      </div>

      <section class="panel">
        <header class="page__header">
          <h2>{{ t('billing.plans') }}</h2>
          <label class="field field--inline">
            <span>{{ t('billing.currency') }}</span>
            <select v-model="currency" :disabled="!!currencyLocked" data-test="currency">
              <option v-for="c in CURRENCIES" :key="c" :value="c">{{ c }}</option>
            </select>
          </label>
          <div class="segmented" role="radiogroup" :aria-label="t('billing.interval')">
            <label class="check"><input v-model="interval" type="radio" value="month" /> {{ t('billing.intervals.month') }}</label>
            <label class="check"><input v-model="interval" type="radio" value="year" data-test="interval-year" /> {{ t('billing.intervals.year') }}</label>
          </div>
        </header>
        <p class="muted">{{ t('billing.pricesExclTax') }}</p>
        <ul class="plan-grid list-plain">
          <li v-for="plan in plans" :key="plan.code" class="plan-card" :class="{ 'is-current': plan.code === info.plan_code }" data-test="plan">
            <h3>{{ t(`plans.${plan.code}`) }}</h3>
            <p class="plan-card__price">
              <template v-if="planPrice(plan, currency, interval) !== null">
                {{ fmt.money(planPrice(plan, currency, interval) as number, currency) }}
                <span class="muted">/ {{ t(`billing.per.${interval}`) }}</span>
              </template>
              <template v-else>–</template>
            </p>
            <ul class="list-plain">
              <li>{{ t('billing.includedCards', { n: fmt.number(plan.included_cards) }) }}</li>
              <li>{{ t('billing.members', { n: limit(plan.max_members) }) }}</li>
              <li>{{ t('billing.courses', { n: limit(plan.max_courses) }) }}</li>
              <li v-if="plan.overage_allowed && overagePrice(plan, currency) !== null">
                {{ t('billing.overagePrice', { price: fmt.money(overagePrice(plan, currency) as number, currency) }) }}
              </li>
              <li>{{ plan.webhooks_enabled ? t('billing.webhooksIncluded') : t('billing.webhooksNotIncluded') }}</li>
            </ul>
            <p v-if="plan.code === info.plan_code" class="badge badge--ok">{{ t('billing.current') }}</p>
            <button
              v-else-if="canManage && !hasSubscription"
              type="button"
              class="btn btn--primary"
              :disabled="billing.redirecting"
              :data-test="`choose-${plan.code}`"
              @click="choose(plan.code)"
            >
              {{ t('billing.choose') }}
            </button>
            <button
              v-else-if="canManage"
              type="button"
              class="btn"
              :disabled="billing.redirecting"
              @click="action.run(() => billing.openPortal(), { toast: true })"
            >
              {{ t('billing.changeInPortal') }}
            </button>
          </li>
        </ul>
      </section>

      <section class="panel">
        <h2>{{ t('billing.usageHistory') }}</h2>
        <div class="table-wrap">
          <table class="table table--compact" data-test="usage-history">
            <thead>
              <tr>
                <th scope="col">{{ t('billing.period') }}</th>
                <th scope="col">{{ t('billing.used') }}</th>
                <th scope="col">{{ t('billing.included') }}</th>
                <th scope="col">{{ t('billing.overage') }}</th>
                <th scope="col">{{ t('billing.invoiced') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="m in billing.usageHistory" :key="m.period">
                <td>{{ fmt.period(m.period) }}</td>
                <td>{{ fmt.number(m.used_cards) }}</td>
                <td>{{ fmt.number(m.included_cards) }}</td>
                <td>{{ fmt.number(m.overage_cards) }}</td>
                <td>{{ m.overage_invoiced ? t('common.yes') : t('common.no') }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </template>
  </section>
</template>
