import { api } from '../client'
import type { Health, ItemsResponse, Plan } from '../types'

export const metaApi = {
  health: () => api.get<Health>('/health', { auth: false, tenant: false }),
  plans: async (): Promise<Plan[]> =>
    (await api.get<ItemsResponse<Plan>>('/meta/plans', { auth: false, tenant: false })).items
}
