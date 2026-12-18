import { api } from '../client'
import type { Club, ClubCreate, ClubSummary, ClubUpdate, Dashboard, ItemsResponse, Me, MeUpdate } from '../types'

const userScope = { tenant: false }

export const meApi = {
  get: () => api.get<Me>('/me', userScope),
  update: (body: MeUpdate) => api.patch<Me>('/me', body, userScope)
}

export const clubsApi = {
  create: (body: ClubCreate) => api.post<Club>('/clubs', body, userScope),
  list: async (): Promise<ClubSummary[]> => (await api.get<ItemsResponse<ClubSummary>>('/clubs', userScope)).items,
  current: (clubId?: string) => api.get<Club>('/club', { clubId }),
  update: (body: ClubUpdate) => api.patch<Club>('/club', body),
  dashboard: () => api.get<Dashboard>('/dashboard')
}
