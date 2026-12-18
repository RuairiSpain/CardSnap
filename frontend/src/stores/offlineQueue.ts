/** Offline capture queue (X3, FR-4.5): captures go to IndexedDB first and are flushed FIFO when online. */
import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { isApiError } from '../api/client'
import { scansApi } from '../api/endpoints/scans'
import { uploadsApi } from '../api/endpoints/uploads'
import { createCaptureStore, type CaptureMeta, type CaptureRecord, type CaptureStore } from '../lib/idb'
import { uuid } from '../lib/uuid'
import { useAuthStore } from './auth'

let storeImpl: CaptureStore | null = null

export function setCaptureStore(next: CaptureStore | null): void {
  storeImpl = next
}

function captureStore(): CaptureStore {
  storeImpl ??= createCaptureStore()
  return storeImpl
}

export interface EnqueueInput {
  clubId: string
  blob: Blob
  width: number
  height: number
  meta: CaptureMeta
}

export interface FlushResult {
  uploaded: number
  failed: number
}

function isOnline(): boolean {
  return navigator.onLine !== false
}

export const useOfflineQueueStore = defineStore('offlineQueue', () => {
  const auth = useAuthStore()
  const items = ref<CaptureRecord[]>([])
  const syncing = ref(false)
  const lastFlush = ref<FlushResult | null>(null)

  const pendingCount = computed(() => items.value.filter((i) => i.status !== 'failed').length)
  const failedCount = computed(() => items.value.filter((i) => i.status === 'failed').length)

  function currentOwnerId(): string | null {
    return auth.authenticated ? auth.me?.id ?? null : null
  }

  function requireOwnerId(): string {
    const ownerId = currentOwnerId()
    if (!ownerId) {
      throw new Error('Cannot access offline captures without an authenticated owner')
    }
    return ownerId
  }

  async function load(): Promise<void> {
    const ownerId = currentOwnerId()
    if (!ownerId) {
      items.value = []
      return
    }
    // Hide the previous account immediately; IndexedDB may take time to open.
    items.value = items.value.filter((record) => record.ownerId === ownerId)
    const ownerItems = await captureStore().list(ownerId)
    // An account may switch while IndexedDB is open. Never publish stale account data.
    if (currentOwnerId() === ownerId) {
      items.value = ownerItems
    }
  }

  async function save(record: CaptureRecord): Promise<void> {
    await captureStore().put(record)
    if (currentOwnerId() === record.ownerId) {
      items.value = items.value.map((i) => (i.id === record.id ? record : i))
    }
  }

  async function enqueue(input: EnqueueInput): Promise<CaptureRecord> {
    const ownerId = requireOwnerId()
    const record: CaptureRecord = {
      id: uuid(),
      ownerId,
      clubId: input.clubId,
      createdAt: Date.now(),
      blob: input.blob,
      width: input.width,
      height: input.height,
      meta: input.meta,
      status: 'pending',
      attempts: 0,
      lastError: null
    }
    await captureStore().put(record)
    if (currentOwnerId() === ownerId) {
      items.value = [...items.value, record]
    }
    return record
  }

  async function uploadOne(record: CaptureRecord, ownerId: string): Promise<void> {
    if (currentOwnerId() !== ownerId) {
      throw new Error('offline_queue_owner_changed')
    }
    const uploadId = await uploadsApi.uploadImage(record.blob, 'scan', null, record.clubId)
    if (currentOwnerId() !== ownerId) {
      throw new Error('offline_queue_owner_changed')
    }
    await scansApi.create({ ...record.meta, upload_id: uploadId, client_capture_id: record.id }, record.clubId)
  }

  /** Upload pending captures oldest-first. Stops on a transient error (offline, 429, 5xx) or a plan (402) error. */
  async function flush(): Promise<FlushResult> {
    const result: FlushResult = { uploaded: 0, failed: 0 }
    const ownerId = currentOwnerId()
    if (!ownerId || syncing.value || !isOnline()) {
      return result
    }
    syncing.value = true
    try {
      const ownerItems = await captureStore().list(ownerId)
      if (currentOwnerId() !== ownerId) {
        return result
      }
      const queue = ownerItems.filter((i) => i.ownerId === ownerId && i.status !== 'failed')
      items.value = ownerItems.filter((i) => i.ownerId === ownerId)
      for (const record of queue) {
        if (currentOwnerId() !== ownerId) {
          break
        }
        await save({ ...record, status: 'uploading', attempts: record.attempts + 1 })
        try {
          await uploadOne(record, ownerId)
          if (currentOwnerId() !== ownerId) {
            throw new Error('offline_queue_owner_changed')
          }
          await captureStore().remove(record.id, ownerId)
          items.value = items.value.filter((i) => i.id !== record.id || i.ownerId !== ownerId)
          result.uploaded++
        } catch (error) {
          if (error instanceof Error && error.message === 'offline_queue_owner_changed') {
            await save({ ...record, status: 'pending', attempts: record.attempts + 1, lastError: null })
            break
          }
          const code = isApiError(error) ? error.code : 'unknown'
          const requestId = isApiError(error) ? error.requestId : null
          // Network loss, 429 and 5xx: keep the capture queued and stop; the next flush retries it.
          if (isApiError(error) && error.isTransient) {
            await save({ ...record, status: 'pending', attempts: record.attempts + 1, lastError: { code, requestId } })
            break
          }
          result.failed++
          await save({ ...record, status: 'failed', attempts: record.attempts + 1, lastError: { code, requestId } })
          if (isApiError(error) && error.isPaymentRequired) {
            break
          }
        }
      }
    } finally {
      syncing.value = false
      lastFlush.value = result
    }
    return result
  }

  async function retry(id: string): Promise<FlushResult> {
    const ownerId = requireOwnerId()
    const record = items.value.find((i) => i.id === id && i.ownerId === ownerId)
    if (record) {
      await save({ ...record, status: 'pending', lastError: null })
    }
    return flush()
  }

  async function remove(id: string): Promise<void> {
    const ownerId = requireOwnerId()
    await captureStore().remove(id, ownerId)
    items.value = items.value.filter((i) => i.id !== id || i.ownerId !== ownerId)
  }

  return { items, syncing, lastFlush, pendingCount, failedCount, load, enqueue, flush, retry, remove }
})
