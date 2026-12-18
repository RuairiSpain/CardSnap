/** Plan helpers. Plan numbers always come from GET /meta/plans; the trial fallback is used only before load. */
import type { BillingInterval, Currency, PaidPlanCode, Plan, PlanCode, UsageSummary } from '../api/types'
import type { DurationParts } from './format'

export const PLAN_ORDER: PlanCode[] = ['trial', 'starter', 'club', 'pro', 'premier']
export const CURRENCIES: Currency[] = ['EUR', 'GBP', 'USD']

/** Product-owner decision: Trial = 10 free cards valid for 1 month. Only shown if /meta/plans is unavailable. */
export const TRIAL_FALLBACK = { cards: 10, duration: { unit: 'month', count: 1 } as DurationParts }

export interface TrialOffer {
  cards: number
  duration: DurationParts
}

export function sortPlans(plans: Plan[]): Plan[] {
  return plans.slice().sort((a, b) => PLAN_ORDER.indexOf(a.code) - PLAN_ORDER.indexOf(b.code))
}

export function paidPlans(plans: Plan[]): (Plan & { code: PaidPlanCode })[] {
  return sortPlans(plans).filter((p): p is Plan & { code: PaidPlanCode } => p.code !== 'trial')
}

export function trialOffer(plans: Plan[]): TrialOffer {
  const trial = plans.find((p) => p.code === 'trial')
  if (!trial) {
    return { cards: TRIAL_FALLBACK.cards, duration: { ...TRIAL_FALLBACK.duration } }
  }
  const duration: DurationParts = trial.trial_months
    ? { unit: 'month', count: trial.trial_months }
    : { ...TRIAL_FALLBACK.duration }
  return { cards: trial.included_cards, duration }
}

export function planPrice(plan: Plan, currency: Currency, interval: BillingInterval): number | null {
  const prices = plan.prices[currency]
  return prices ? prices[interval] : null
}

export function overagePrice(plan: Plan, currency: Currency): number | null {
  return plan.prices[currency]?.overage_per_card ?? null
}

/** Suggest a checkout currency: the club currency when locked, else from the club country. */
export function suggestCurrency(clubCurrency: Currency | null, country: string | null | undefined): Currency {
  if (clubCurrency) {
    return clubCurrency
  }
  const c = (country ?? '').toUpperCase()
  if (c === 'GB' || c === 'UK') {
    return 'GBP'
  }
  if (c === 'US') {
    return 'USD'
  }
  return 'EUR'
}

export function usagePercent(usage: UsageSummary): number {
  if (usage.included_cards <= 0) {
    return usage.used_cards > 0 ? 100 : 0
  }
  return Math.min(100, Math.round((usage.used_cards / usage.included_cards) * 100))
}

export type UsageLevel = 'ok' | 'warn' | 'over'

export function usageLevel(usage: UsageSummary): UsageLevel {
  if (usage.used_cards >= usage.included_cards) {
    return 'over'
  }
  return usagePercent(usage) >= 80 ? 'warn' : 'ok'
}

export function isUpgrade(current: PlanCode, target: PlanCode): boolean {
  return PLAN_ORDER.indexOf(target) > PLAN_ORDER.indexOf(current)
}
