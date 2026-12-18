import { api } from '../client'
import type {
  Alias,
  Golfer,
  GolferExport,
  GolferImportResult,
  GolferMatch,
  GolferUpdate,
  GolferWrite,
  HandicapHistoryCreate,
  HandicapHistoryEntry,
  ItemsResponse,
  Page,
  Round
} from '../types'

export const golfersApi = {
  list: (params: { q?: string; active?: boolean; limit?: number; cursor?: string } = {}) =>
    api.get<Page<Golfer>>('/golfers', { query: params }),
  create: (body: GolferWrite) => api.post<Golfer>('/golfers', body),
  match: async (name: string, limit = 5): Promise<GolferMatch[]> =>
    (await api.get<ItemsResponse<GolferMatch>>('/golfers/match', { query: { name, limit } })).items,
  get: (golferId: string) => api.get<Golfer>(`/golfers/${golferId}`),
  update: (golferId: string, body: GolferUpdate) => api.patch<Golfer>(`/golfers/${golferId}`, body),
  addAlias: (golferId: string, alias: string) => api.post<Alias>(`/golfers/${golferId}/aliases`, { alias }),
  removeAlias: (golferId: string, aliasId: string) => api.del(`/golfers/${golferId}/aliases/${aliasId}`),
  history: async (golferId: string): Promise<HandicapHistoryEntry[]> =>
    (await api.get<ItemsResponse<HandicapHistoryEntry>>(`/golfers/${golferId}/handicap-history`)).items,
  addHistory: (golferId: string, body: HandicapHistoryCreate) =>
    api.post<HandicapHistoryEntry>(`/golfers/${golferId}/handicap-history`, body),
  rounds: (golferId: string, params: { limit?: number; cursor?: string } = {}) =>
    api.get<Page<Round>>(`/golfers/${golferId}/rounds`, { query: params }),
  exportData: (golferId: string) => api.get<GolferExport>(`/golfers/${golferId}/export`),
  erase: (golferId: string) => api.post<Golfer>(`/golfers/${golferId}/erase`, { confirm: 'ERASE' }),
  importCsv: (file: Blob, filename = 'golfers.csv') => {
    const form = new FormData()
    form.append('file', file, filename)
    return api.post<GolferImportResult>('/golfers/import', undefined, { form })
  }
}
