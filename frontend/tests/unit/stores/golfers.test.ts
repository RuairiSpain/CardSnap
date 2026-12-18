import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { golfersApi } from '@/api/endpoints/golfers'
import * as download from '@/lib/download'
import { useGolfersStore } from '@/stores/golfers'
import { makeGolfer, makeRound } from '../../fixtures'

beforeEach(() => setActivePinia(createPinia()))

async function opened() {
  vi.spyOn(golfersApi, 'get').mockResolvedValue(makeGolfer())
  vi.spyOn(golfersApi, 'history').mockResolvedValue([])
  vi.spyOn(golfersApi, 'rounds').mockResolvedValue({ items: [makeRound()], next_cursor: 'r2' })
  const store = useGolfersStore()
  await store.open('golfer-1')
  return store
}

describe('golfers store', () => {
  it('searches active golfers and pages', async () => {
    const list = vi
      .spyOn(golfersApi, 'list')
      .mockResolvedValueOnce({ items: [makeGolfer({ id: 'a' })], next_cursor: 'c' })
      .mockResolvedValueOnce({ items: [makeGolfer({ id: 'b' })], next_cursor: null })
    const store = useGolfersStore()
    store.query = ' jo '
    await store.search()
    expect(list).toHaveBeenLastCalledWith({ q: 'jo', active: true, limit: 50 })
    store.activeOnly = false
    store.query = ''
    await store.loadMore()
    expect(list).toHaveBeenLastCalledWith({ q: undefined, active: undefined, limit: 50, cursor: 'c' })
    expect(store.items.map((g) => g.id)).toEqual(['a', 'b'])
    await store.loadMore()
    expect(list).toHaveBeenCalledTimes(2)
  })

  it('includes inactive golfers when asked and resets loading on failure', async () => {
    const list = vi.spyOn(golfersApi, 'list').mockRejectedValue(new Error('x'))
    const store = useGolfersStore()
    store.activeOnly = false
    await expect(store.search()).rejects.toThrow('x')
    expect(list).toHaveBeenCalledWith({ q: undefined, active: undefined, limit: 50 })
    expect(store.loading).toBe(false)
  })

  it('creates golfers sorted by name', async () => {
    const store = useGolfersStore()
    store.items = [makeGolfer({ id: 'z', display_name: 'Zed' })]
    vi.spyOn(golfersApi, 'create').mockResolvedValue(makeGolfer({ id: 'a', display_name: 'Ana' }))
    await store.create({ display_name: 'Ana' })
    expect(store.items.map((g) => g.id)).toEqual(['a', 'z'])
  })

  it('opens a golfer with history and rounds, and pages rounds', async () => {
    const store = await opened()
    expect(store.current?.id).toBe('golfer-1')
    expect(store.rounds).toHaveLength(1)
    vi.mocked(golfersApi.rounds).mockResolvedValueOnce({ items: [makeRound({ id: 'r2' })], next_cursor: null })
    await store.loadMoreRounds()
    expect(store.rounds.map((r) => r.id)).toEqual(['round-1', 'r2'])
    await store.loadMoreRounds()
    expect(golfersApi.rounds).toHaveBeenCalledTimes(2)
  })

  it('does not page rounds without a golfer', async () => {
    const rounds = vi.spyOn(golfersApi, 'rounds')
    await useGolfersStore().loadMoreRounds()
    expect(rounds).not.toHaveBeenCalled()
  })

  it('updates, manages aliases and handicap history', async () => {
    const store = await opened()
    vi.spyOn(golfersApi, 'update').mockResolvedValue(makeGolfer({ active: false }))
    await store.update({ active: false })
    expect(store.current?.active).toBe(false)
    vi.spyOn(golfersApi, 'addAlias').mockResolvedValue({ id: 'a2', alias: 'Johnny', source: 'manual', created_at: 'x' })
    await store.addAlias(' Johnny ')
    expect(golfersApi.addAlias).toHaveBeenCalledWith('golfer-1', 'Johnny')
    expect(store.current?.aliases.map((a) => a.id)).toEqual(['alias-1', 'a2'])
    vi.spyOn(golfersApi, 'removeAlias').mockResolvedValue(undefined)
    await store.removeAlias('alias-1')
    expect(store.current?.aliases.map((a) => a.id)).toEqual(['a2'])
    vi.spyOn(golfersApi, 'addHistory').mockResolvedValue({ id: 'h', handicap_index: 11.9, effective_date: 'd', source: 'manual', note: null, created_at: 'x' })
    vi.mocked(golfersApi.get).mockResolvedValue(makeGolfer({ handicap_index: 11.9 }))
    vi.mocked(golfersApi.history).mockResolvedValue([{ id: 'h', handicap_index: 11.9, effective_date: 'd', source: 'manual', note: null, created_at: 'x' }])
    await store.addHistory({ handicap_index: 11.9, effective_date: 'd', note: null })
    expect(store.current?.handicap_index).toBe(11.9)
    expect(store.history).toHaveLength(1)
  })

  it('exports, erases and imports', async () => {
    const store = await opened()
    vi.spyOn(golfersApi, 'exportData').mockResolvedValue({ golfer: makeGolfer(), handicap_history: [], rounds: [], scans: [], exported_at: 'x' })
    const save = vi.spyOn(download, 'downloadBlob').mockImplementation(() => undefined)
    await store.exportData()
    expect(save).toHaveBeenCalledWith(expect.any(Blob), 'golfer-golfer-1.json')
    vi.spyOn(golfersApi, 'erase').mockResolvedValue(makeGolfer({ erased: true, display_name: 'Erased golfer' }))
    await store.erase()
    expect(store.current?.erased).toBe(true)
    vi.spyOn(golfersApi, 'importCsv').mockResolvedValue({ created: 1, updated: 0, errors: [] })
    const file = new File(['a'], 'members.csv')
    await expect(store.importCsv(file)).resolves.toEqual({ created: 1, updated: 0, errors: [] })
    expect(golfersApi.importCsv).toHaveBeenCalledWith(file, 'members.csv')
  })
})
