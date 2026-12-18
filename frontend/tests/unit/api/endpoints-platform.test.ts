import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { configureClient, resetClient } from '@/api/client'
import { competitionsApi } from '@/api/endpoints/competitions'
import { adminFeedbackApi, feedbackApi } from '@/api/endpoints/feedback'
import { adminCompetitionsApi, dashboardApi } from '@/api/endpoints/platform'
import { publicApi } from '@/api/endpoints/public'

let fetchImpl: ReturnType<typeof vi.fn>

beforeEach(() => {
  fetchImpl = vi.fn(async () => new Response(JSON.stringify({ items: [] }), { status: 200 }))
  configureClient({
    baseUrl: 'http://api.test',
    getAuthHeaders: async () => ({ Authorization: 'Bearer t' }),
    getClubId: () => 'club-1',
    fetchImpl: fetchImpl as unknown as typeof fetch
  })
})

afterEach(() => resetClient())

function last(): { url: string; method: string; headers: Record<string, string>; body: unknown } {
  const [url, init] = fetchImpl.mock.calls.at(-1) as [string, RequestInit]
  return {
    url: url.replace('http://api.test/api/v1', ''),
    method: String(init.method),
    headers: init.headers as Record<string, string>,
    body: typeof init.body === 'string' ? JSON.parse(init.body) : undefined
  }
}

const CASES: [string, () => Promise<unknown>, string, string, boolean][] = [
  ['summary', () => dashboardApi.summary({ from: '2026-05-01', to: '2026-05-31', region: 'europe' }), 'GET', '/admin/dashboard/summary?from=2026-05-01&to=2026-05-31&region=europe', false],
  ['timeseries', () => dashboardApi.timeseries({ granularity: 'week' }), 'GET', '/admin/dashboard/timeseries?granularity=week', false],
  ['regions', () => dashboardApi.regions(), 'GET', '/admin/dashboard/regions', false],
  ['region', () => dashboardApi.region('uk_ireland'), 'GET', '/admin/dashboard/regions/uk_ireland', false],
  ['country', () => dashboardApi.country('GB'), 'GET', '/admin/dashboard/countries/GB', false],
  ['club', () => dashboardApi.club('c9', { granularity: 'day' }), 'GET', '/admin/dashboard/clubs/c9?granularity=day', false],
  ['admin comps', () => adminCompetitionsApi.list('c9', { status: 'past', year: 2026, q: 'cup' }), 'GET', '/admin/clubs/c9/competitions?status=past&year=2026&q=cup', false],
  ['admin comp', () => adminCompetitionsApi.get('c9', 'k1'), 'GET', '/admin/clubs/c9/competitions/k1', false],
  ['admin board', () => adminCompetitionsApi.leaderboard('c9', 'k1', null, 'scratch'), 'GET', '/admin/clubs/c9/competitions/k1/leaderboard?type=scratch', false],
  ['admin card', () => adminCompetitionsApi.scorecard('c9', 'k1', 'r1'), 'GET', '/admin/clubs/c9/competitions/k1/entries/r1/scorecard', false],
  ['feedback create', () => feedbackApi.create({ rating: 5, category: 'other' }), 'POST', '/feedback', true],
  ['feedback list', () => feedbackApi.list({ limit: 1 }), 'GET', '/feedback?limit=1', true],
  ['inbox', () => adminFeedbackApi.list({ rating: 1, status: 'new' }), 'GET', '/admin/feedback?rating=1&status=new', false],
  ['triage', () => adminFeedbackApi.update('f1', { status: 'done' }), 'PATCH', '/admin/feedback/f1', false],
  ['board type', () => competitionsApi.leaderboard('k1', 'd1', 'handicap'), 'GET', '/competitions/k1/leaderboard?division_id=d1&type=handicap', true],
  ['scorecard', () => competitionsApi.scorecard('k1', 'r1'), 'GET', '/competitions/k1/entries/r1/scorecard', true],
  ['shares', () => competitionsApi.shares('k1'), 'GET', '/competitions/k1/shares', true],
  ['share create', () => competitionsApi.createShare('k1'), 'POST', '/competitions/k1/shares', true],
  ['share revoke', () => competitionsApi.revokeShare('k1', 's1'), 'DELETE', '/competitions/k1/shares/s1', true]
]

describe('platform, feedback and leaderboard endpoints', () => {
  for (const [name, call, method, url, tenant] of CASES) {
    it(name, async () => {
      await call()
      const req = last()
      expect(req.method).toBe(method)
      expect(req.url).toBe(url)
      expect('X-Club-Id' in req.headers).toBe(tenant)
    })
  }

  it('encodes ids taken from route params (no path traversal to other API routes)', async () => {
    await adminCompetitionsApi.scorecard('c9/../../feedback', 'k1', 'r1?x=1')
    expect(last().url).toBe('/admin/clubs/c9%2F..%2F..%2Ffeedback/competitions/k1/entries/r1%3Fx%3D1/scorecard')
    await adminCompetitionsApi.get('..', '.')
    expect(last().url).toBe('/admin/clubs/-/competitions/-')
    await competitionsApi.scorecard('..', 'r1')
    expect(last().url).toBe('/competitions/-/entries/r1/scorecard')
  })

  it('sends an expiry only when given', async () => {
    await competitionsApi.createShare('k1', '2026-12-31T00:00:00Z')
    expect(last().body).toEqual({ expires_at: '2026-12-31T00:00:00Z' })
    await competitionsApi.createShare('k1')
    expect(last().body).toEqual({})
  })

  it('reads public leaderboards without credentials or club header', async () => {
    await publicApi.leaderboard('tok_en-1', { type: 'scratch' })
    const req = last()
    expect(req.url).toBe('/public/leaderboards/tok_en-1?type=scratch')
    expect(req.headers.Authorization).toBeUndefined()
    expect(req.headers['X-Club-Id']).toBeUndefined()
    await publicApi.leaderboard('t')
    expect(last().url).toBe('/public/leaderboards/t')
  })
})
