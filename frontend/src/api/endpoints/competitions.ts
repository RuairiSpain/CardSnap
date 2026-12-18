import { api } from '../client'
import type {
  Competition,
  CompetitionFilters,
  CompetitionWrite,
  Leaderboard,
  LeaderboardShare,
  LeaderboardShareCreated,
  LeaderboardType,
  Page,
  Scorecard
} from '../types'

/** Ids come from route params: encode them so a crafted link cannot traverse to another API path ("."/".." stay
 * dot segments even when percent-encoded, so they become an invalid id instead). */
const seg = (value: string): string => (/^\.{1,2}$/.test(value) ? '-' : encodeURIComponent(value))

export const competitionsApi = {
  list: (filters: CompetitionFilters = {}) =>
    api.get<Page<Competition>>('/competitions', { query: { ...filters } }),
  create: (body: CompetitionWrite) => api.post<Competition>('/competitions', body),
  get: (id: string) => api.get<Competition>(`/competitions/${seg(id)}`),
  update: (id: string, body: Partial<CompetitionWrite>) => api.patch<Competition>(`/competitions/${seg(id)}`, body),
  remove: (id: string) => api.del(`/competitions/${seg(id)}`),
  close: (id: string) => api.post<Competition>(`/competitions/${seg(id)}/close`),
  reopen: (id: string) => api.post<Competition>(`/competitions/${seg(id)}/reopen`),
  publish: (id: string) => api.post<Competition>(`/competitions/${seg(id)}/publish`),
  leaderboard: (id: string, divisionId: string | null = null, type: LeaderboardType | null = null) =>
    api.get<Leaderboard>(`/competitions/${seg(id)}/leaderboard`, { query: { division_id: divisionId, type } }),
  scorecard: (id: string, roundId: string) => api.get<Scorecard>(`/competitions/${seg(id)}/entries/${seg(roundId)}/scorecard`),
  shares: (id: string) => api.get<{ items: LeaderboardShare[] }>(`/competitions/${seg(id)}/shares`),
  createShare: (id: string, expiresAt: string | null = null) =>
    api.post<LeaderboardShareCreated>(`/competitions/${seg(id)}/shares`, expiresAt ? { expires_at: expiresAt } : {}),
  revokeShare: (id: string, shareId: string) => api.del<LeaderboardShare>(`/competitions/${seg(id)}/shares/${seg(shareId)}`),
  resultsCsv: (id: string, divisionId: string | null = null, type: LeaderboardType | null = null) =>
    api.get<Blob>(`/competitions/${seg(id)}/results.csv`, {
      query: { division_id: divisionId, type },
      responseType: 'blob',
      headers: { Accept: 'text/csv' }
    })
}
