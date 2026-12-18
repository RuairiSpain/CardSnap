import { api } from '../client'
import type {
  Accuracy,
  AdminClubDetail,
  AdminClubSummary,
  Club,
  DateRange,
  Page,
  UsageSummary
} from '../types'

const platform = { tenant: false }

export const adminApi = {
  clubs: (params: { q?: string; limit?: number; cursor?: string } = {}) =>
    api.get<Page<AdminClubSummary>>('/admin/clubs', { ...platform, query: params }),
  club: (clubId: string) => api.get<AdminClubDetail>(`/admin/clubs/${clubId}`, platform),
  extendTrial: (clubId: string, days: number) =>
    api.post<Club>(`/admin/clubs/${clubId}/extend-trial`, { days }, platform),
  grantCards: (clubId: string, cards: number, reason: string) =>
    api.post<UsageSummary>(`/admin/clubs/${clubId}/grant-cards`, { cards, reason }, platform),
  accuracy: (range: DateRange = {}) =>
    api.get<Accuracy>('/admin/accuracy', { ...platform, query: { from: range.from, to: range.to } }),
  evaluationDataset: (range: DateRange = {}) =>
    api.get<Blob>('/admin/evaluation-dataset', {
      ...platform,
      query: { from: range.from, to: range.to },
      responseType: 'blob',
      headers: { Accept: 'application/x-ndjson' }
    })
}
