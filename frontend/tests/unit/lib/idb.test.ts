import { IDBFactory } from 'fake-indexeddb'
import { describe, expect, it } from 'vitest'
import { DB_NAME, STORE, createCaptureStore, openDatabase, type CaptureRecord } from '@/lib/idb'

function record(id: string, createdAt: number): CaptureRecord {
  return {
    id,
    clubId: 'club-1',
    createdAt,
    blob: new Blob(['x']),
    width: 2000,
    height: 1250,
    meta: { course_id: null, tee_id: null, competition_id: null, played_on: null, score_mode: 'auto' },
    status: 'pending',
    attempts: 0,
    lastError: null
  }
}

describe('capture store', () => {
  it('uses the spec database and store names', () => {
    expect(DB_NAME).toBe('cardsnap-offline')
    expect(STORE).toBe('captures')
  })

  it('stores, lists FIFO, reads and removes captures', async () => {
    const store = createCaptureStore(new IDBFactory())
    await store.put(record('b', 2))
    await store.put(record('a', 1))
    expect((await store.list()).map((r) => r.id)).toEqual(['a', 'b'])
    expect((await store.get('b'))?.createdAt).toBe(2)
    await store.remove('a')
    expect((await store.list()).map((r) => r.id)).toEqual(['b'])
    expect(await store.get('missing')).toBeUndefined()
  })

  it('reopens an existing database without recreating the store', async () => {
    const factory = new IDBFactory()
    ;(await openDatabase(factory)).close()
    const db = await openDatabase(factory)
    expect(db.objectStoreNames.contains(STORE)).toBe(true)
    db.close()
  })

  it('rejects when the database cannot be opened', async () => {
    const failing = {
      open: () => {
        const request: Record<string, unknown> = { error: new Error('blocked') }
        queueMicrotask(() => (request.onerror as () => void)())
        return request
      }
    }
    await expect(openDatabase(failing as never)).rejects.toThrow('blocked')
  })

  it('rejects failed requests', async () => {
    const store = createCaptureStore(new IDBFactory())
    await expect(store.put({ notAnId: true } as never)).rejects.toThrow()
  })
})
