import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { configureClient, resetClient } from '@/api/client'
import { adminApi } from '@/api/endpoints/admin'
import { analyticsApi } from '@/api/endpoints/analytics'
import { billingApi } from '@/api/endpoints/billing'
import { competitionsApi } from '@/api/endpoints/competitions'
import { coursesApi } from '@/api/endpoints/courses'
import { golfersApi } from '@/api/endpoints/golfers'
import { exportsApi, webhooksApi } from '@/api/endpoints/integrations'
import { clubsApi, meApi } from '@/api/endpoints/me'
import { metaApi } from '@/api/endpoints/meta'
import { isScanDetail, scansApi } from '@/api/endpoints/scans'
import { teamApi } from '@/api/endpoints/team'
import { templatesApi } from '@/api/endpoints/templates'
import { uploadsApi } from '@/api/endpoints/uploads'
import { makeScan, makeSummary, makeTee } from '../../fixtures'

let fetchImpl: ReturnType<typeof vi.fn>

function respond(body: unknown = { items: [{ id: 'x' }], next_cursor: null, url: 'https://stripe.test' }) {
  fetchImpl.mockImplementation(async () => new Response(JSON.stringify(body), { status: 200 }))
}

function lastCall(): { url: string; method: string; body: unknown; headers: Record<string, string> } {
  const [url, init] = fetchImpl.mock.calls[fetchImpl.mock.calls.length - 1] as [string, RequestInit]
  return {
    url: url.replace('http://api.test/api/v1', ''),
    method: String(init.method),
    body: typeof init.body === 'string' ? JSON.parse(init.body) : init.body,
    headers: init.headers as Record<string, string>
  }
}

beforeEach(() => {
  fetchImpl = vi.fn()
  respond()
  configureClient({
    baseUrl: 'http://api.test',
    getAuthHeaders: async () => ({}),
    getClubId: () => 'club-1',
    fetchImpl: fetchImpl as unknown as typeof fetch
  })
})

afterEach(() => resetClient())

const CASES: [string, () => Promise<unknown>, string, string][] = [
  ['health', () => metaApi.health(), 'GET', '/health'],
  ['me', () => meApi.get(), 'GET', '/me'],
  ['me update', () => meApi.update({ locale: 'es' }), 'PATCH', '/me'],
  ['club create', () => clubsApi.create({ name: 'X', country: 'ES', timezone: 'UTC', units: 'metres', default_locale: 'es' }), 'POST', '/clubs'],
  ['club', () => clubsApi.current('club-2'), 'GET', '/club'],
  ['club update', () => clubsApi.update({ name: 'Y' }), 'PATCH', '/club'],
  ['dashboard', () => clubsApi.dashboard(), 'GET', '/dashboard'],
  ['member role', () => teamApi.updateMember('m1', 'admin'), 'PATCH', '/members/m1'],
  ['member delete', () => teamApi.removeMember('m1'), 'DELETE', '/members/m1'],
  ['invite', () => teamApi.invite('a', 'staff'), 'POST', '/invites'],
  ['invite revoke', () => teamApi.revokeInvite('i1'), 'DELETE', '/invites/i1'],
  ['invite lookup', () => teamApi.lookupInvite('tok'), 'GET', '/invites/lookup?token=tok'],
  ['invite accept', () => teamApi.acceptInvite('tok'), 'POST', '/invites/accept'],
  ['course create', () => coursesApi.create({ name: 'C', holes_count: 9 }), 'POST', '/courses'],
  ['course get', () => coursesApi.get('c1'), 'GET', '/courses/c1'],
  ['course update', () => coursesApi.update('c1', { archived: true }), 'PATCH', '/courses/c1'],
  ['course holes', () => coursesApi.putHoles('c1', []), 'PUT', '/courses/c1/holes'],
  ['tee create', () => coursesApi.createTee('c1', {} as never), 'POST', '/courses/c1/tees'],
  ['tee update', () => coursesApi.updateTee('c1', 't1', { name: 'Red' }), 'PATCH', '/courses/c1/tees/t1'],
  ['tee delete', () => coursesApi.deleteTee('c1', 't1'), 'DELETE', '/courses/c1/tees/t1'],
  ['template create', () => templatesApi.create('c1', 'u1'), 'POST', '/courses/c1/templates'],
  ['template auto', () => templatesApi.autoLayout('c1', 'u1'), 'POST', '/courses/c1/templates/auto-layout'],
  ['template get', () => templatesApi.get('t1'), 'GET', '/templates/t1'],
  ['template save', () => templatesApi.save('t1', { schema_version: 1, fields: [], grids: [] }), 'PUT', '/templates/t1'],
  ['template activate', () => templatesApi.activate('t1'), 'POST', '/templates/t1/activate'],
  ['template clone', () => templatesApi.clone('t1'), 'POST', '/templates/t1/clone'],
  ['template delete', () => templatesApi.remove('t1'), 'DELETE', '/templates/t1'],
  ['scans list', () => scansApi.list({ status: ['needs_review'], q: 'Ana', limit: 50 }), 'GET', '/scans?status=needs_review&q=Ana&limit=50'],
  ['scans list default', () => scansApi.list(), 'GET', '/scans'],
  ['scan counts', () => scansApi.counts(), 'GET', '/scans/counts'],
  ['scan get', () => scansApi.get('s1'), 'GET', '/scans/s1'],
  ['scan update', () => scansApi.update('s1', { played_on: '2026-05-01' }), 'PATCH', '/scans/s1'],
  ['scan delete', () => scansApi.remove('s1'), 'DELETE', '/scans/s1'],
  ['scan cells', () => scansApi.editCells('s1', [{ cell_id: 'c', value: '5' }]), 'PATCH', '/scans/s1/cells'],
  ['scan player', () => scansApi.updatePlayer('s1', 2, { golfer_id: null }), 'PATCH', '/scans/s1/players/2'],
  ['scan approve', () => scansApi.approve('s1', []), 'POST', '/scans/s1/approve'],
  ['scan reject', () => scansApi.reject('s1', 'other', null), 'POST', '/scans/s1/reject'],
  ['scan reprocess', () => scansApi.reprocess('s1'), 'POST', '/scans/s1/reprocess'],
  ['scan reopen', () => scansApi.reopen('s1'), 'POST', '/scans/s1/reopen'],
  ['golfers list', () => golfersApi.list({ q: 'J', active: true }), 'GET', '/golfers?q=J&active=true'],
  ['golfers list default', () => golfersApi.list(), 'GET', '/golfers'],
  ['golfer create', () => golfersApi.create({ display_name: 'A' }), 'POST', '/golfers'],
  ['golfer match', () => golfersApi.match('J Smith'), 'GET', '/golfers/match?name=J+Smith&limit=5'],
  ['golfer get', () => golfersApi.get('g1'), 'GET', '/golfers/g1'],
  ['golfer update', () => golfersApi.update('g1', { active: false }), 'PATCH', '/golfers/g1'],
  ['alias add', () => golfersApi.addAlias('g1', 'JS'), 'POST', '/golfers/g1/aliases'],
  ['alias delete', () => golfersApi.removeAlias('g1', 'a1'), 'DELETE', '/golfers/g1/aliases/a1'],
  ['history', () => golfersApi.history('g1'), 'GET', '/golfers/g1/handicap-history'],
  ['history add', () => golfersApi.addHistory('g1', { handicap_index: 1, effective_date: '2026-05-01', note: null }), 'POST', '/golfers/g1/handicap-history'],
  ['rounds', () => golfersApi.rounds('g1', { limit: 50 }), 'GET', '/golfers/g1/rounds?limit=50'],
  ['rounds default', () => golfersApi.rounds('g1'), 'GET', '/golfers/g1/rounds'],
  ['export', () => golfersApi.exportData('g1'), 'GET', '/golfers/g1/export'],
  ['erase', () => golfersApi.erase('g1'), 'POST', '/golfers/g1/erase'],
  ['competitions', () => competitionsApi.list({ status: 'open' }), 'GET', '/competitions?status=open'],
  ['competitions default', () => competitionsApi.list(), 'GET', '/competitions'],
  ['competition create', () => competitionsApi.create({} as never), 'POST', '/competitions'],
  ['competition get', () => competitionsApi.get('k1'), 'GET', '/competitions/k1'],
  ['competition update', () => competitionsApi.update('k1', { pcc: 1 }), 'PATCH', '/competitions/k1'],
  ['competition delete', () => competitionsApi.remove('k1'), 'DELETE', '/competitions/k1'],
  ['competition close', () => competitionsApi.close('k1'), 'POST', '/competitions/k1/close'],
  ['competition reopen', () => competitionsApi.reopen('k1'), 'POST', '/competitions/k1/reopen'],
  ['competition publish', () => competitionsApi.publish('k1'), 'POST', '/competitions/k1/publish'],
  ['leaderboard', () => competitionsApi.leaderboard('k1', 'd1'), 'GET', '/competitions/k1/leaderboard?division_id=d1'],
  ['leaderboard default', () => competitionsApi.leaderboard('k1'), 'GET', '/competitions/k1/leaderboard'],
  ['results csv', () => competitionsApi.resultsCsv('k1'), 'GET', '/competitions/k1/results.csv'],
  ['billing', () => billingApi.get(), 'GET', '/billing'],
  ['checkout', () => billingApi.checkout({ plan_code: 'pro', interval: 'month', currency: 'EUR' }), 'POST', '/billing/checkout-session'],
  ['portal', () => billingApi.portal(), 'POST', '/billing/portal-session'],
  ['usage history', () => billingApi.usageHistory(), 'GET', '/usage/history?months=12'],
  ['rounds csv', () => exportsApi.roundsCsv({ from: '2026-01-01' }), 'GET', '/exports/rounds.csv?from=2026-01-01'],
  ['webhook create', () => webhooksApi.create('https://x', ['scan.approved']), 'POST', '/webhooks'],
  ['webhook update', () => webhooksApi.update('w1', { active: false }), 'PATCH', '/webhooks/w1'],
  ['webhook delete', () => webhooksApi.remove('w1'), 'DELETE', '/webhooks/w1'],
  ['webhook rotate', () => webhooksApi.rotateSecret('w1'), 'POST', '/webhooks/w1/rotate-secret'],
  ['webhook test', () => webhooksApi.test('w1'), 'POST', '/webhooks/w1/test'],
  ['webhook deliveries', () => webhooksApi.deliveries('w1', { limit: 20 }), 'GET', '/webhooks/w1/deliveries?limit=20'],
  ['webhook deliveries default', () => webhooksApi.deliveries('w1'), 'GET', '/webhooks/w1/deliveries'],
  ['accuracy', () => analyticsApi.accuracy({ from: '2026-01-01' }), 'GET', '/analytics/accuracy?from=2026-01-01'],
  ['accuracy default', () => analyticsApi.accuracy(), 'GET', '/analytics/accuracy'],
  ['audit', () => analyticsApi.auditLog({ entity_type: 'scan' }), 'GET', '/audit-log?entity_type=scan'],
  ['audit default', () => analyticsApi.auditLog(), 'GET', '/audit-log'],
  ['admin clubs', () => adminApi.clubs({ q: 'x' }), 'GET', '/admin/clubs?q=x'],
  ['admin clubs default', () => adminApi.clubs(), 'GET', '/admin/clubs'],
  ['admin club', () => adminApi.club('c9'), 'GET', '/admin/clubs/c9'],
  ['extend trial', () => adminApi.extendTrial('c9', 14), 'POST', '/admin/clubs/c9/extend-trial'],
  ['grant cards', () => adminApi.grantCards('c9', 100, 'goodwill'), 'POST', '/admin/clubs/c9/grant-cards'],
  ['admin accuracy', () => adminApi.accuracy({ to: '2026-02-01' }), 'GET', '/admin/accuracy?to=2026-02-01'],
  ['admin accuracy default', () => adminApi.accuracy(), 'GET', '/admin/accuracy'],
  ['dataset', () => adminApi.evaluationDataset(), 'GET', '/admin/evaluation-dataset'],
  ['dataset range', () => adminApi.evaluationDataset({ from: '2026-01-01' }), 'GET', '/admin/evaluation-dataset?from=2026-01-01']
]

describe('endpoints follow the API.md route inventory', () => {
  for (const [name, call, method, path] of CASES) {
    it(name, async () => {
      await call()
      const last = lastCall()
      expect(`${last.method} ${last.url}`).toBe(`${method} ${path}`)
    })
  }
})

describe('endpoint specifics', () => {
  it('unwraps list items', async () => {
    respond({ items: [{ code: 'pro' }] })
    await expect(metaApi.plans()).resolves.toEqual([{ code: 'pro' }])
    await expect(clubsApi.list()).resolves.toEqual([{ code: 'pro' }])
    await expect(teamApi.members()).resolves.toHaveLength(1)
    await expect(teamApi.invites()).resolves.toHaveLength(1)
    await expect(coursesApi.list(true)).resolves.toHaveLength(1)
    expect(lastCall().url).toBe('/courses?include_archived=true')
    await expect(coursesApi.list()).resolves.toHaveLength(1)
    await expect(templatesApi.list('c1')).resolves.toHaveLength(1)
    await expect(webhooksApi.list()).resolves.toHaveLength(1)
    await expect(billingApi.usageHistory(6)).resolves.toHaveLength(1)
  })

  it('sends public and user-scoped calls without the club header', async () => {
    await metaApi.plans()
    expect(lastCall().headers['X-Club-Id']).toBeUndefined()
    await meApi.get()
    expect(lastCall().headers['X-Club-Id']).toBeUndefined()
    await adminApi.clubs()
    expect(lastCall().headers['X-Club-Id']).toBeUndefined()
    await clubsApi.current('club-2')
    expect(lastCall().headers['X-Club-Id']).toBe('club-2')
  })

  it('sends Idempotency-Key for offline captures and an explicit club', async () => {
    const body = { upload_id: 'u', course_id: null, tee_id: null, competition_id: null, played_on: null, score_mode: 'auto' as const }
    await scansApi.create({ ...body, client_capture_id: 'cap-1' }, 'club-7')
    expect(lastCall().headers['Idempotency-Key']).toBe('cap-1')
    expect(lastCall().headers['X-Club-Id']).toBe('club-7')
    await scansApi.create(body)
    expect(lastCall().headers['Idempotency-Key']).toBeUndefined()
  })

  it('distinguishes ScanDetail from a 202 ScanSummary', () => {
    expect(isScanDetail(makeScan())).toBe(true)
    expect(isScanDetail(makeSummary())).toBe(false)
  })

  it('posts golfer imports as multipart form data', async () => {
    await golfersApi.importCsv(new Blob(['a']))
    expect(lastCall().body).toBeInstanceOf(FormData)
    await golfersApi.importCsv(new Blob(['a']), 'mine.csv')
    expect((lastCall().body as FormData).get('file')).toBeTruthy()
  })

  it('sends the erase confirmation and update bodies', async () => {
    await golfersApi.erase('g1')
    expect(lastCall().body).toEqual({ confirm: 'ERASE' })
    await coursesApi.updateTee('c1', 't1', { name: makeTee().name })
    expect(lastCall().body).toEqual({ name: 'White' })
  })

  it('uploads images: POST /uploads then PUT to the SAS URL', async () => {
    fetchImpl
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            upload_id: 'u1',
            upload_url: 'https://blob.test/x?sas',
            method: 'PUT',
            headers: { 'x-ms-blob-type': 'BlockBlob' },
            blob_path: 'x',
            expires_at: 'z'
          })
        )
      )
      .mockResolvedValueOnce(new Response(null, { status: 201 }))
    const id = await uploadsApi.uploadImage(new Blob(['x'], { type: 'image/png' }), 'template_reference', 'c1', 'club-3')
    expect(id).toBe('u1')
    const [, init] = fetchImpl.mock.calls[0] as [string, RequestInit]
    expect(JSON.parse(String(init.body))).toEqual({ purpose: 'template_reference', content_type: 'image/png', size_bytes: 1, course_id: 'c1' })
    expect((init.headers as Record<string, string>)['X-Club-Id']).toBe('club-3')
    expect((fetchImpl.mock.calls[1] as [string])[0]).toBe('https://blob.test/x?sas')
  })

  it('defaults uploads to JPEG scans', async () => {
    fetchImpl
      .mockResolvedValueOnce(new Response(JSON.stringify({ upload_id: 'u2', upload_url: 'https://b', method: 'PUT', headers: {}, blob_path: 'x', expires_at: 'z' })))
      .mockResolvedValueOnce(new Response(null, { status: 201 }))
    await uploadsApi.uploadImage(new Blob(['x']), 'scan')
    const body = JSON.parse(String((fetchImpl.mock.calls[0] as [string, RequestInit])[1].body))
    expect(body).toEqual({ purpose: 'scan', content_type: 'image/jpeg', size_bytes: 1, course_id: null })
  })
})
