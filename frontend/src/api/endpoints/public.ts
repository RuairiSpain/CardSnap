import { api } from '../client'
import type { LeaderboardType, PublicLeaderboard } from '../types'

/** Unauthenticated share-link view — API §17 (no auth header, no X-Club-Id). */
export const publicApi = {
  leaderboard: (token: string, params: { type?: LeaderboardType | null; division_id?: string | null } = {}) =>
    api.get<PublicLeaderboard>(`/public/leaderboards/${encodeURIComponent(token)}`, {
      auth: false,
      tenant: false,
      query: { type: params.type, division_id: params.division_id }
    })
}
