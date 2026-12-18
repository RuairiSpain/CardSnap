import { api } from '../client'
import type {
  Competition,
  CompetitionFilters,
  DashboardClub,
  DashboardCountry,
  DashboardRegion,
  DashboardRegions,
  DashboardSummary,
  DashboardTimeseries,
  Leaderboard,
  LeaderboardType,
  Page,
  Scorecard
} from '../types'

const platform = { tenant: false }
/** Ids come from route params: encode them so a crafted link cannot traverse to another API path ("."/".." stay
 * dot segments even when percent-encoded, so they become an invalid id instead). */
const seg = (value: string): string => (/^\.{1,2}$/.test(value) ? '-' : encodeURIComponent(value))

export interface DashboardQuery {
  from?: string
  to?: string
  region?: string
  country?: string
  club_id?: string
  granularity?: 'day' | 'week' | 'month'
}

/** Platform owner dashboard — API §15 (platform admin or support). */
export const dashboardApi = {
  summary: (query: DashboardQuery = {}) =>
    api.get<DashboardSummary>('/admin/dashboard/summary', { ...platform, query: { ...query } }),
  timeseries: (query: DashboardQuery = {}) =>
    api.get<DashboardTimeseries>('/admin/dashboard/timeseries', { ...platform, query: { ...query } }),
  regions: (query: DashboardQuery = {}) =>
    api.get<DashboardRegions>('/admin/dashboard/regions', { ...platform, query: { ...query } }),
  region: (region: string, query: DashboardQuery = {}) =>
    api.get<DashboardRegion>(`/admin/dashboard/regions/${encodeURIComponent(region)}`, { ...platform, query: { ...query } }),
  country: (country: string, query: DashboardQuery = {}) =>
    api.get<DashboardCountry>(`/admin/dashboard/countries/${encodeURIComponent(country)}`, { ...platform, query: { ...query } }),
  club: (clubId: string, query: DashboardQuery = {}) =>
    api.get<DashboardClub>(`/admin/dashboard/clubs/${seg(clubId)}`, { ...platform, query: { ...query } })
}

/** Read-only, audited competition drill-down for platform staff — API §15.7. */
export const adminCompetitionsApi = {
  list: (clubId: string, filters: CompetitionFilters = {}) =>
    api.get<Page<Competition>>(`/admin/clubs/${seg(clubId)}/competitions`, { ...platform, query: { ...filters } }),
  get: (clubId: string, id: string) => api.get<Competition>(`/admin/clubs/${seg(clubId)}/competitions/${seg(id)}`, platform),
  leaderboard: (clubId: string, id: string, divisionId: string | null = null, type: LeaderboardType | null = null) =>
    api.get<Leaderboard>(`/admin/clubs/${seg(clubId)}/competitions/${seg(id)}/leaderboard`, {
      ...platform,
      query: { division_id: divisionId, type }
    }),
  scorecard: (clubId: string, id: string, roundId: string) =>
    api.get<Scorecard>(`/admin/clubs/${seg(clubId)}/competitions/${seg(id)}/entries/${seg(roundId)}/scorecard`, platform)
}
