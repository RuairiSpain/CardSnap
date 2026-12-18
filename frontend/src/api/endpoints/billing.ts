import { api } from '../client'
import type { BillingInfo, CheckoutRequest, ItemsResponse, RedirectUrl, UsageMonth } from '../types'

export const billingApi = {
  get: () => api.get<BillingInfo>('/billing'),
  checkout: (body: CheckoutRequest) => api.post<RedirectUrl>('/billing/checkout-session', body),
  portal: () => api.post<RedirectUrl>('/billing/portal-session'),
  usageHistory: async (months = 12): Promise<UsageMonth[]> =>
    (await api.get<ItemsResponse<UsageMonth>>('/usage/history', { query: { months } })).items
}
