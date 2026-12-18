import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '@/api/client'
import { scansApi } from '@/api/endpoints/scans'
import { uploadsApi } from '@/api/endpoints/uploads'
import type { CaptureRecord, CaptureStore } from '@/lib/idb'
import { useAuthStore } from '@/stores/auth'
import { setCaptureStore, useOfflineQueueStore } from '@/stores/offlineQueue'
import { makeMe, makeSummary } from '../../fixtures'

function memoryStore(): CaptureStore & { data: Map<string, CaptureRecord> } {
  const data = new Map<string, CaptureRecord>()
  return {
    data,
    put: vi.fn(async (r: CaptureRecord) => {
      data.set(r.id, {
        ...r,
        meta: { ...r.meta },
        lastError: r.lastError ? { ...r.lastError } : null
      })
    }),
    get: vi.fn(async (id: string, ownerId: string) => {
      const record = data.get(id)
      return record?.ownerId === ownerId ? record : undefined
    }),
    list: vi.fn(async (ownerId: string) =>
      [...data.values()].filter((record) => record.ownerId === ownerId).sort((a, b) => a.createdAt - b.createdAt)
    ),
    remove: vi.fn(async (id: string, ownerId: string) => {
      if (data.get(id)?.ownerId === ownerId) {
        data.delete(id)
      }
    })
  }
}

const META = { course_id: 'course-1', tee_id: null, competition_id: null, played_on: '2026-05-01', score_mode: 'auto' as const }
let store: ReturnType<typeof memoryStore>

beforeEach(() => {
  setActivePinia(createPinia())
  const auth = useAuthStore()
  auth.authenticated = true
  auth.me = makeMe({ id: 'owner-1' })
  store = memoryStore()
  setCaptureStore(store)
})

afterEach(() => {
  setCaptureStore(null)
  Object.defineProperty(navigator, 'onLine', { value: true, configurable: true })
})

async function enqueueTwo() {
  const queue = useOfflineQueueStore()
  const now = vi.spyOn(Date, 'now')
  now.mockReturnValueOnce(1)
  await queue.enqueue({ clubId: 'club-1', blob: new Blob(['a']), width: 2000, height: 1250, meta: META })
  now.mockReturnValueOnce(2)
  await queue.enqueue({ clubId: 'club-2', blob: new Blob(['b']), width: 2000, height: 1250, meta: META })
  return queue
}

describe('offline queue', () => {
  it('enqueues captures with a client capture id', async () => {
    const queue = await enqueueTwo()
    expect(queue.items.every((record) => record.ownerId === 'owner-1')).toBe(true)
    expect(queue.items).toHaveLength(2)
    expect(queue.items[0]?.id).toMatch(/^[0-9a-f-]{36}$/)
    expect(queue.pendingCount).toBe(2)
    expect(queue.failedCount).toBe(0)
    await queue.load()
    expect(queue.items).toHaveLength(2)
  })

  it('flushes FIFO with the capture id and the capture club', async () => {
    const queue = await enqueueTwo()
    const [first, second] = queue.items
    const upload = vi.spyOn(uploadsApi, 'uploadImage').mockResolvedValueOnce('u1').mockResolvedValueOnce('u2')
    const create = vi.spyOn(scansApi, 'create').mockResolvedValue(makeSummary())
    const result = await queue.flush()
    expect(result).toEqual({ uploaded: 2, failed: 0 })
    expect(upload.mock.calls[0]?.[3]).toBe('club-1')
    expect(create).toHaveBeenNthCalledWith(1, { ...META, upload_id: 'u1', client_capture_id: first!.id }, 'club-1')
    expect(create).toHaveBeenNthCalledWith(2, { ...META, upload_id: 'u2', client_capture_id: second!.id }, 'club-2')
    expect(queue.items).toHaveLength(0)
    expect(queue.lastFlush).toEqual({ uploaded: 2, failed: 0 })
  })

  it('stops and keeps captures pending when the network drops', async () => {
    const queue = await enqueueTwo()
    vi.spyOn(uploadsApi, 'uploadImage').mockRejectedValue(new ApiError({ code: 'network_error', status: 0, requestId: 'r' }))
    const result = await queue.flush()
    expect(result).toEqual({ uploaded: 0, failed: 0 })
    expect(queue.items[0]).toMatchObject({ status: 'pending', attempts: 1, lastError: { code: 'network_error', requestId: 'r' } })
    expect(uploadsApi.uploadImage).toHaveBeenCalledTimes(1)
  })

  it('keeps captures pending on 429 rate_limited and 5xx', async () => {
    const queue = await enqueueTwo()
    vi.spyOn(uploadsApi, 'uploadImage').mockRejectedValueOnce(
      new ApiError({ code: 'rate_limited', status: 429, details: { retry_after: 7 } })
    )
    expect(await queue.flush()).toEqual({ uploaded: 0, failed: 0 })
    expect(queue.items[0]).toMatchObject({ status: 'pending', lastError: { code: 'rate_limited' } })
    vi.spyOn(uploadsApi, 'uploadImage').mockRejectedValueOnce(
      new ApiError({ code: 'internal_error', status: 503 })
    )
    expect(await queue.flush()).toEqual({ uploaded: 0, failed: 0 })
    expect(queue.pendingCount).toBe(2)
  })

  it('marks failures, continuing for ordinary errors and stopping on 402', async () => {
    const queue = await enqueueTwo()
    vi.spyOn(uploadsApi, 'uploadImage')
      .mockRejectedValueOnce(new Error('weird'))
      .mockRejectedValueOnce(new ApiError({ code: 'trial_limit_reached', status: 402 }))
    const result = await queue.flush()
    expect(result).toEqual({ uploaded: 0, failed: 2 })
    expect(queue.failedCount).toBe(2)
    expect(queue.items[0]?.lastError).toEqual({ code: 'unknown', requestId: null })
    expect(queue.items[1]?.lastError?.code).toBe('trial_limit_reached')
    const again = await queue.flush()
    expect(again).toEqual({ uploaded: 0, failed: 0 })
  })

  it('does not flush while offline or already syncing', async () => {
    const queue = await enqueueTwo()
    const upload = vi.spyOn(uploadsApi, 'uploadImage')
    Object.defineProperty(navigator, 'onLine', { value: false, configurable: true })
    expect(await queue.flush()).toEqual({ uploaded: 0, failed: 0 })
    Object.defineProperty(navigator, 'onLine', { value: true, configurable: true })
    queue.syncing = true
    expect(await queue.flush()).toEqual({ uploaded: 0, failed: 0 })
    expect(upload).not.toHaveBeenCalled()
  })

  it('retries a failed capture and removes captures', async () => {
    const queue = await enqueueTwo()
    vi
      .spyOn(uploadsApi, 'uploadImage')
      .mockRejectedValueOnce(new ApiError({ code: 'upload_failed', status: 400 }))
      .mockRejectedValueOnce(new ApiError({ code: 'upload_failed', status: 400 }))
    await queue.flush()
    expect(queue.failedCount).toBe(2)
    vi.mocked(uploadsApi.uploadImage).mockResolvedValue('u3')
    vi.spyOn(scansApi, 'create').mockResolvedValue(makeSummary())
    const id = queue.items[0]!.id
    const result = await queue.retry(id)
    expect(result.uploaded).toBe(1)
    expect(queue.items).toHaveLength(1)
    await queue.retry('missing')
    await queue.remove(queue.items[0]!.id)
    expect(queue.items).toHaveLength(0)
  })

  it('creates the IndexedDB store lazily when none is injected', async () => {
    setCaptureStore(null)
    const queue = useOfflineQueueStore()
    await queue.load()
    expect(queue.items).toEqual([])
  })

  it('isolates retained queues when accounts switch on a shared browser', async () => {
    const queue = await enqueueTwo()
    expect(queue.items).toHaveLength(2)

    const auth = useAuthStore()
    auth.me = makeMe({ id: 'owner-2' })
    await queue.load()
    expect(queue.items).toEqual([])
    const upload = vi.spyOn(uploadsApi, 'uploadImage').mockResolvedValue('upload-2')
    expect(await queue.flush()).toEqual({ uploaded: 0, failed: 0 })
    expect(upload).not.toHaveBeenCalled()
    await expect(queue.enqueue({ clubId: 'club-1', blob: new Blob(['b']), width: 1, height: 1, meta: META })).resolves.toMatchObject({
      ownerId: 'owner-2'
    })
    expect(queue.items.every((record) => record.ownerId === 'owner-2')).toBe(true)

    auth.me = makeMe({ id: 'owner-1' })
    await queue.load()
    expect(queue.items).toHaveLength(2)
    expect(queue.items.every((record) => record.ownerId === 'owner-1')).toBe(true)
  })

  it('clears the visible queue on logout without deleting its retained records', async () => {
    const queue = await enqueueTwo()
    const auth = useAuthStore()
    auth.authenticated = false
    auth.me = null
    await queue.load()
    expect(queue.items).toEqual([])
    expect(store.data.size).toBe(2)
    await expect(queue.enqueue({ clubId: 'club-1', blob: new Blob(), width: 1, height: 1, meta: META })).rejects.toThrow(
      'authenticated owner'
    )
  })

  it('stops an in-flight flush from continuing after the owner changes', async () => {
    const queue = await enqueueTwo()
    let finishUpload!: (id: string) => void
    vi.spyOn(uploadsApi, 'uploadImage').mockReturnValue(
      new Promise((resolve) => {
        finishUpload = resolve
      })
    )
    const create = vi.spyOn(scansApi, 'create').mockResolvedValue(makeSummary())
    const flushing = queue.flush()
    await vi.waitFor(() => expect(uploadsApi.uploadImage).toHaveBeenCalledTimes(1))
    useAuthStore().me = makeMe({ id: 'owner-2' })
    finishUpload('upload-1')

    await expect(flushing).resolves.toEqual({ uploaded: 0, failed: 0 })
    expect(create).not.toHaveBeenCalled()
    expect(store.data.get(queue.items[0]!.id)?.status).toBe('pending')
  })
})
