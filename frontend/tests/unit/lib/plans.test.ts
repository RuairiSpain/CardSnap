import { describe, expect, it } from 'vitest'
import {
  CURRENCIES,
  PLAN_ORDER,
  TRIAL_FALLBACK,
  isUpgrade,
  overagePrice,
  paidPlans,
  planPrice,
  sortPlans,
  suggestCurrency,
  trialOffer,
  usageLevel,
  usagePercent
} from '@/lib/plans'
import { makePlan, makeTrialPlan, makeUsage } from '../../fixtures'

describe('plans', () => {
  it('orders plans and currencies', () => {
    expect(PLAN_ORDER).toEqual(['trial', 'starter', 'club', 'pro', 'premier'])
    expect(CURRENCIES).toEqual(['EUR', 'GBP', 'USD'])
    const sorted = sortPlans([makePlan({ code: 'premier' }), makeTrialPlan(), makePlan({ code: 'starter' })])
    expect(sorted.map((p) => p.code)).toEqual(['trial', 'starter', 'premier'])
    expect(paidPlans(sorted).map((p) => p.code)).toEqual(['starter', 'premier'])
  })

  it('falls back to the product-owner trial: 10 cards for 1 month', () => {
    expect(TRIAL_FALLBACK.cards).toBe(10)
    expect(trialOffer([])).toEqual({ cards: 10, duration: { unit: 'month', count: 1 } })
  })

  it('takes trial numbers from /meta/plans when available', () => {
    expect(trialOffer([makeTrialPlan({ included_cards: 12, trial_months: 1 })])).toEqual({
      cards: 12,
      duration: { unit: 'month', count: 1 }
    })
    expect(trialOffer([makeTrialPlan({ trial_months: 2 })]).duration).toEqual({ unit: 'month', count: 2 })
    expect(trialOffer([makeTrialPlan({ trial_months: null })]).duration).toEqual({ unit: 'month', count: 1 })
  })

  it('reads prices in minor units', () => {
    const pro = makePlan()
    expect(planPrice(pro, 'EUR', 'month')).toBe(6900)
    expect(planPrice(pro, 'USD', 'year')).toBe(75000)
    expect(planPrice(makeTrialPlan(), 'EUR', 'month')).toBeNull()
    expect(overagePrice(pro, 'GBP')).toBe(4)
    expect(overagePrice(makeTrialPlan(), 'GBP')).toBeNull()
  })

  it('suggests a checkout currency', () => {
    expect(suggestCurrency('USD', 'GB')).toBe('USD')
    expect(suggestCurrency(null, 'gb')).toBe('GBP')
    expect(suggestCurrency(null, 'UK')).toBe('GBP')
    expect(suggestCurrency(null, 'US')).toBe('USD')
    expect(suggestCurrency(null, 'ES')).toBe('EUR')
    expect(suggestCurrency(null, null)).toBe('EUR')
  })

  it('computes usage percent and level', () => {
    expect(usagePercent(makeUsage({ included_cards: 0, used_cards: 0 }))).toBe(0)
    expect(usagePercent(makeUsage({ included_cards: 0, used_cards: 5 }))).toBe(100)
    expect(usagePercent(makeUsage({ included_cards: 100, used_cards: 50 }))).toBe(50)
    expect(usagePercent(makeUsage({ included_cards: 100, used_cards: 150 }))).toBe(100)
    expect(usageLevel(makeUsage({ included_cards: 100, used_cards: 100 }))).toBe('over')
    expect(usageLevel(makeUsage({ included_cards: 100, used_cards: 80 }))).toBe('warn')
    expect(usageLevel(makeUsage({ included_cards: 100, used_cards: 10 }))).toBe('ok')
  })

  it('detects upgrades', () => {
    expect(isUpgrade('trial', 'pro')).toBe(true)
    expect(isUpgrade('pro', 'club')).toBe(false)
  })
})
