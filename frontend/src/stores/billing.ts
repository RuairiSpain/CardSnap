import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { billingApi } from '../api/endpoints/billing'
import { metaApi } from '../api/endpoints/meta'
import type { BillingInfo, BillingInterval, Currency, PaidPlanCode, Plan, UsageMonth } from '../api/types'
import { redirectTo } from '../lib/navigation'
import { sortPlans, trialOffer } from '../lib/plans'

export const useBillingStore = defineStore('billing', () => {
  const plans = ref<Plan[]>([])
  const billing = ref<BillingInfo | null>(null)
  const usageHistory = ref<UsageMonth[]>([])
  const redirecting = ref(false)
  let plansPromise: Promise<Plan[]> | null = null

  const trial = computed(() => trialOffer(plans.value))

  /** GET /meta/plans once per session; failures fall back to the trial defaults and can be retried. */
  function loadPlans(): Promise<Plan[]> {
    plansPromise ??= metaApi
      .plans()
      .then((items) => {
        plans.value = sortPlans(items)
        return plans.value
      })
      .catch((error: unknown) => {
        plansPromise = null
        throw error
      })
    return plansPromise
  }

  async function load(): Promise<void> {
    const [info, history] = await Promise.all([billingApi.get(), billingApi.usageHistory(12), loadPlans()])
    billing.value = info
    usageHistory.value = history
  }

  async function checkout(planCode: PaidPlanCode, interval: BillingInterval, currency: Currency): Promise<void> {
    redirecting.value = true
    try {
      const { url } = await billingApi.checkout({ plan_code: planCode, interval, currency })
      redirectTo(url)
    } finally {
      redirecting.value = false
    }
  }

  async function openPortal(): Promise<void> {
    redirecting.value = true
    try {
      const { url } = await billingApi.portal()
      redirectTo(url)
    } finally {
      redirecting.value = false
    }
  }

  return { plans, billing, usageHistory, redirecting, trial, loadPlans, load, checkout, openPortal }
})
