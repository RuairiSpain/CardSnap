import { IDBFactory } from 'fake-indexeddb'
import { describe, expect, it } from 'vitest'
import { DB_NAME, STORE, createCaptureStore, openDatabase, type CaptureRecord } from '@/lib/idb'

function record(id: string, createdAt: number): CaptureRecord {
  return {
    id,
    ownerId: 'owner-1',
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
    await store.put({ ...record('other', 3), ownerId: 'owner-2' })
    expect((await store.list('owner-1')).map((r) => r.id)).toEqual(['a', 'b'])
    expect((await store.get('b', 'owner-1'))?.createdAt).toBe(2)
    expect(await store.get('b', 'owner-2')).toBeUndefined()
    await store.remove('a', 'owner-2')
    expect(await store.get('a', 'owner-1')).toBeDefined()
    await store.remove('a', 'owner-1')
    expect((await store.list('owner-1')).map((r) => r.id)).toEqual(['b'])
    expect(await store.get('missing', 'owner-1')).toBeUndefined()
  })

  it('reopens an existing database without recreating the store', async () => {
    const factory = new IDBFactory()
    ;(await openDatabase(factory)).close()
    const db = await openDatabase(factory)
    expect(db.objectStoreNames.contains(STORE)).toBe(true)
    db.close()
  })

  it('quarantines ownerless v1 records during migration', async () => {
    const factory = new IDBFactory()
    const openV1 = factory.open(DB_NAME, 1)
    await new Promise<void>((resolve, reject) => {
      openV1.onupgradeneeded = () => {
        openV1.result.createObjectStore(STORE, { keyPath: 'id' })
      }
      openV1.onerror = () => reject(openV1.error)
      openV1.onsuccess = () => resolve()
    })
    const legacy = { ...record('legacy', 1) } as Partial<CaptureRecord>
    delete legacy.ownerId
    const db = openV1.result
    await new Promise<void>((resolve, reject) => {
      const request = db.transaction(STORE, 'readwrite').objectStore(STORE).put(legacy)
      request.onerror = () => reject(request.error)
      request.onsuccess = () => resolve()
    })
    db.close()

    const store = createCaptureStore(factory)
    expect(await store.list('owner-1')).toEqual([])

    const migrated = await openDatabase(factory)
    const raw = await new Promise<CaptureRecord>((resolve, reject) => {
      const request = migrated.transaction(STORE, 'readonly').objectStore(STORE).get('legacy')
      request.onerror = () => reject(request.error)
      request.onsuccess = () => resolve(request.result as CaptureRecord)
    })
    expect(raw.ownerId).toBeNull()
    migrated.close()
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
