import { describe, expect, it } from 'vitest'
import { SHARE_EXPIRY_DAYS, shareExpiresAt, shareState, withoutSecret } from '@/lib/share'

const base = {
  id: 's1',
  competition_id: 'c1',
  created_at: '2026-05-15T09:00:00Z',
  expires_at: null,
  revoked_at: null,
  last_viewed_at: null,
  view_count: 0,
  active: true
}

describe('share links', () => {
  it('computes expiry timestamps within the API limit', () => {
    const now = new Date('2026-05-15T09:00:00Z')
    expect(shareExpiresAt(null, now)).toBeNull()
    expect(shareExpiresAt(7, now)).toBe('2026-05-22T09:00:00.000Z')
    expect(Math.max(...SHARE_EXPIRY_DAYS.filter((d): d is number => d !== null))).toBeLessThanOrEqual(366)
  })

  it('tells revoked and expired links apart', () => {
    expect(shareState(base)).toBe('active')
    expect(shareState({ ...base, active: false, expires_at: '2026-05-16T00:00:00Z' })).toBe('expired')
    expect(shareState({ ...base, active: false, revoked_at: '2026-05-16T00:00:00Z' })).toBe('revoked')
  })

  it('drops the secret token and url from list entries', () => {
    const listed = withoutSecret({ ...base, token: 'secret', url: 'https://app/p/leaderboards/secret' })
    expect(listed).toEqual(base)
    expect(JSON.stringify(listed)).not.toContain('secret')
  })
})
