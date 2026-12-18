import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { competitionsApi } from '@/api/endpoints/competitions'
import * as download from '@/lib/download'
import { useCompetitionsStore } from '@/stores/competitions'
import { makeCompetition, makeLeaderboard } from '../../fixtures'

beforeEach(() => setActivePinia(createPinia()))

async function opened() {
  vi.spyOn(competitionsApi, 'get').mockResolvedValue(makeCompetition())
  vi.spyOn(competitionsApi, 'leaderboard').mockResolvedValue(makeLeaderboard())
  const store = useCompetitionsStore()
  await store.open('comp-1')
  return store
}

describe('competitions store', () => {
  it('lists with a status filter and pages', async () => {
    const list = vi
      .spyOn(competitionsApi, 'list')
      .mockResolvedValueOnce({ items: [makeCompetition({ id: 'a' })], next_cursor: 'c' })
      .mockResolvedValueOnce({ items: [makeCompetition({ id: 'b' })], next_cursor: null })
    const store = useCompetitionsStore()
    store.statusFilter = 'open'
    await store.load()
    expect(list).toHaveBeenLastCalledWith({ status: 'open', year: undefined, q: undefined, limit: 50 })
    store.statusFilter = ''
    store.yearFilter = 2026
    store.search = '  spring  medal '
    await store.loadMore()
    expect(list).toHaveBeenLastCalledWith({ status: undefined, year: 2026, q: 'spring medal', limit: 50, cursor: 'c' })
    expect(store.items.map((c) => c.id)).toEqual(['a', 'b'])
    await store.loadMore()
    expect(list).toHaveBeenCalledTimes(2)
  })

  it('resets loading on failure', async () => {
    vi.spyOn(competitionsApi, 'list').mockRejectedValue(new Error('x'))
    const store = useCompetitionsStore()
    await expect(store.load()).rejects.toThrow('x')
    expect(store.loading).toBe(false)
  })

  it('lists open competitions for pickers', async () => {
    const list = vi.spyOn(competitionsApi, 'list').mockResolvedValue({ items: [makeCompetition()], next_cursor: null })
    await expect(useCompetitionsStore().openCompetitions()).resolves.toHaveLength(1)
    expect(list).toHaveBeenCalledWith({ status: 'open', limit: 50 })
  })

  it('opens a competition with its leaderboard and switches divisions', async () => {
    const store = await opened()
    expect(store.leaderboard?.rows).toHaveLength(1)
    expect(store.leaderboardType).toBe('handicap')
    await store.loadLeaderboard('div-1')
    expect(competitionsApi.leaderboard).toHaveBeenLastCalledWith('comp-1', 'div-1', 'handicap')
    expect(store.divisionId).toBe('div-1')
    await store.loadLeaderboard(null, 'scratch')
    expect(competitionsApi.leaderboard).toHaveBeenLastCalledWith('comp-1', null, 'scratch')
    expect(store.leaderboardType).toBe('scratch')
  })

  it('opens with an explicit board type and loads a scorecard', async () => {
    vi.spyOn(competitionsApi, 'get').mockResolvedValue(makeCompetition({ scoring_basis: 'gross' }))
    vi.spyOn(competitionsApi, 'leaderboard').mockResolvedValue(makeLeaderboard())
    const store = useCompetitionsStore()
    await store.open('comp-1')
    expect(store.leaderboardType).toBe('scratch')
    await store.open('comp-1', 'handicap')
    expect(store.leaderboardType).toBe('handicap')
    const card = vi.spyOn(competitionsApi, 'scorecard').mockResolvedValue({ round_id: 'r1' } as never)
    await expect(store.loadScorecard('comp-1', 'r1')).resolves.toMatchObject({ round_id: 'r1' })
    expect(card).toHaveBeenCalledWith('comp-1', 'r1')
    expect(store.scorecard?.round_id).toBe('r1')
  })

  it('creates, lists and revokes share links', async () => {
    const store = await opened()
    const share = { id: 's1', competition_id: 'comp-1', created_at: 'x', expires_at: null, revoked_at: null, last_viewed_at: null, view_count: 0, active: true }
    vi.spyOn(competitionsApi, 'shares').mockResolvedValue({ items: [share] })
    await store.loadShares()
    expect(store.shares).toHaveLength(1)
    vi.spyOn(competitionsApi, 'createShare').mockResolvedValue({ ...share, id: 's2', token: 't', url: 'https://x/p/leaderboards/t' })
    await store.createShare()
    expect(store.lastShare?.url).toContain('/p/leaderboards/t')
    expect(store.shares.map((s) => s.id)).toEqual(['s2', 's1'])
    expect(store.shares[0]).not.toHaveProperty('token')
    expect(store.shares[0]).not.toHaveProperty('url')
    vi.spyOn(competitionsApi, 'revokeShare').mockResolvedValue({ ...share, id: 's2', active: false })
    await store.revokeShare('s2')
    expect(store.lastShare).toBeNull()
    expect(store.shares[0]?.active).toBe(false)
    await store.revokeShare('s1')
    expect(store.shares).toHaveLength(2)
  })

  it('never carries a new link token over to another competition', async () => {
    const store = await opened()
    const created = { id: 's9', competition_id: 'comp-1', created_at: 'x', expires_at: null, revoked_at: null, last_viewed_at: null, view_count: 0, active: true, token: 't', url: 'u' }
    vi.spyOn(competitionsApi, 'createShare').mockResolvedValue(created)
    await store.createShare()
    expect(store.lastShare?.token).toBe('t')
    vi.spyOn(competitionsApi, 'get').mockResolvedValue(makeCompetition({ id: 'comp-2' }))
    await store.open('comp-2')
    expect(store.lastShare).toBeNull()
    expect(store.shares).toEqual([])
    store.lastShare = created
    vi.spyOn(competitionsApi, 'shares').mockResolvedValue({ items: [] })
    await store.loadShares()
    expect(store.lastShare).toBeNull()
  })

  it('creates, updates, transitions and removes', async () => {
    const store = await opened()
    vi.spyOn(competitionsApi, 'create').mockResolvedValue(makeCompetition({ id: 'new' }))
    await store.create({} as never)
    expect(store.items[0]?.id).toBe('new')
    vi.spyOn(competitionsApi, 'update').mockResolvedValue(makeCompetition({ pcc: 1 }))
    await store.update({ pcc: 1 })
    expect(store.current?.pcc).toBe(1)
    vi.spyOn(competitionsApi, 'publish').mockResolvedValue(makeCompetition({ status: 'published' }))
    await store.transition('publish')
    expect(store.current?.status).toBe('published')
    vi.spyOn(competitionsApi, 'remove').mockResolvedValue(undefined)
    store.items = [makeCompetition(), makeCompetition({ id: 'other' })]
    await store.remove()
    expect(store.current).toBeNull()
    expect(store.items.map((c) => c.id)).toEqual(['other'])
  })

  it('downloads the results CSV for the selected division', async () => {
    const store = await opened()
    vi.spyOn(competitionsApi, 'resultsCsv').mockResolvedValue(new Blob(['a']))
    const save = vi.spyOn(download, 'downloadBlob').mockImplementation(() => undefined)
    await store.downloadCsv()
    expect(save).toHaveBeenCalledWith(expect.any(Blob), 'results-2026-05-03-comp-1.csv')
  })
})
