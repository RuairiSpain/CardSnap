import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { billingApi } from '@/api/endpoints/billing'
import { metaApi } from '@/api/endpoints/meta'
import * as navigation from '@/lib/navigation'
import { useBillingStore } from '@/stores/billing'
import { makeBilling, makePlan, makeTrialPlan } from '../../fixtures'

beforeEach(() => setActivePinia(createPinia()))

describe('billing store', () => {
  it('falls back to the 10-card / 1-month trial before plans load', () => {
    expect(useBillingStore().trial).toEqual({ cards: 10, duration: { unit: 'month', count: 1 } })
  })

  it('loads plans once, sorted, and derives the trial offer from them', async () => {
    const plans = vi.spyOn(metaApi, 'plans').mockResolvedValue([makePlan(), makeTrialPlan({ included_cards: 12 })])
    const store = useBillingStore()
    await store.loadPlans()
    await store.loadPlans()
    expect(plans).toHaveBeenCalledTimes(1)
    expect(store.plans.map((p) => p.code)).toEqual(['trial', 'pro'])
    expect(store.trial.cards).toBe(12)
  })

  it('allows retrying after a failed plan load', async () => {
    const plans = vi.spyOn(metaApi, 'plans').mockRejectedValueOnce(new Error('x')).mockResolvedValueOnce([makePlan()])
    const store = useBillingStore()
    await expect(store.loadPlans()).rejects.toThrow('x')
    await store.loadPlans()
    expect(plans).toHaveBeenCalledTimes(2)
  })

  it('loads billing info and usage history', async () => {
    vi.spyOn(metaApi, 'plans').mockResolvedValue([])
    vi.spyOn(billingApi, 'get').mockResolvedValue(makeBilling())
    vi.spyOn(billingApi, 'usageHistory').mockResolvedValue([{ period: '2026-05', used_cards: 1, included_cards: 2, overage_cards: 0, overage_invoiced: false }])
    const store = useBillingStore()
    await store.load()
    expect(store.billing?.plan_code).toBe('pro')
    expect(store.usageHistory).toHaveLength(1)
  })

  it('redirects to Stripe Checkout and the portal', async () => {
    const redirect = vi.spyOn(navigation, 'redirectTo').mockImplementation(() => undefined)
    const checkout = vi.spyOn(billingApi, 'checkout').mockResolvedValue({ url: 'https://checkout.test' })
    vi.spyOn(billingApi, 'portal').mockResolvedValue({ url: 'https://portal.test' })
    const store = useBillingStore()
    await store.checkout('pro', 'year', 'GBP')
    expect(checkout).toHaveBeenCalledWith({ plan_code: 'pro', interval: 'year', currency: 'GBP' })
    expect(redirect).toHaveBeenCalledWith('https://checkout.test')
    await store.openPortal()
    expect(redirect).toHaveBeenLastCalledWith('https://portal.test')
    expect(store.redirecting).toBe(false)
  })

  it('clears the redirecting flag on errors', async () => {
    vi.spyOn(billingApi, 'checkout').mockRejectedValue(new Error('subscription_exists'))
    vi.spyOn(billingApi, 'portal').mockRejectedValue(new Error('no_customer'))
    const store = useBillingStore()
    await expect(store.checkout('pro', 'month', 'EUR')).rejects.toThrow('subscription_exists')
    await expect(store.openPortal()).rejects.toThrow('no_customer')
    expect(store.redirecting).toBe(false)
  })
})
