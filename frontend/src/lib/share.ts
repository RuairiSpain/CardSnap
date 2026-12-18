/** Public leaderboard links (ADR-0029): expiry presets and the state shown in the share panel. */
import type { LeaderboardShare } from '../api/types'

/** Expiry choices offered in the UI; null = no expiry (revoke manually). The API refuses more than 366 days. */
export const SHARE_EXPIRY_DAYS: (number | null)[] = [null, 7, 30, 90, 365]
const DAY_MS = 86_400_000

export function shareExpiresAt(days: number | null, now: Date): string | null {
  return days === null ? null : new Date(now.getTime() + days * DAY_MS).toISOString()
}

export type ShareState = 'active' | 'expired' | 'revoked'

export function shareState(share: Pick<LeaderboardShare, 'active' | 'revoked_at' | 'expires_at'>): ShareState {
  if (share.revoked_at) {
    return 'revoked'
  }
  return share.active ? 'active' : 'expired'
}

/** The list keeps metadata only: the secret token/url of a new link lives in `lastShare` and nowhere else. */
export function withoutSecret<T extends LeaderboardShare>(share: T): LeaderboardShare {
  return {
    id: share.id,
    competition_id: share.competition_id,
    created_at: share.created_at,
    expires_at: share.expires_at,
    revoked_at: share.revoked_at,
    last_viewed_at: share.last_viewed_at,
    view_count: share.view_count,
    active: share.active
  }
}
