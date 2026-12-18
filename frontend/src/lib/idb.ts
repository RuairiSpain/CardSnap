/** Tiny IndexedDB wrapper for the offline capture queue (SPEC FR-4.5: DB `cardsnap-offline`, store `captures`). */
import type { IsoDate, ScoreModeRequest, Uuid } from '../api/types'

export const DB_NAME = 'cardsnap-offline'
export const STORE = 'captures'
export const DB_VERSION = 2
const OWNER_INDEX = 'ownerId'

export type CaptureStatus = 'pending' | 'uploading' | 'failed'

export interface CaptureMeta {
  course_id: Uuid | null
  tee_id: Uuid | null
  competition_id: Uuid | null
  played_on: IsoDate | null
  score_mode: ScoreModeRequest
}

export interface CaptureRecord {
  id: Uuid
  /** Stable backend user id. `null` is reserved for quarantined, pre-v2 records. */
  ownerId: Uuid | null
  clubId: Uuid
  createdAt: number
  blob: Blob
  width: number
  height: number
  meta: CaptureMeta
  status: CaptureStatus
  attempts: number
  lastError: { code: string; requestId: string | null } | null
}

export interface CaptureStore {
  put(record: CaptureRecord): Promise<void>
  get(id: Uuid, ownerId: Uuid): Promise<CaptureRecord | undefined>
  list(ownerId: Uuid): Promise<CaptureRecord[]>
  remove(id: Uuid, ownerId: Uuid): Promise<void>
}

function promisify<T>(request: IDBRequest<T>): Promise<T> {
  return new Promise((resolve, reject) => {
    request.onsuccess = () => resolve(request.result)
    request.onerror = () => reject(request.error)
  })
}

export function openDatabase(factory: IDBFactory = indexedDB): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const request = factory.open(DB_NAME, DB_VERSION)
    request.onupgradeneeded = (event) => {
      const db = request.result
      const store = db.objectStoreNames.contains(STORE)
        ? request.transaction!.objectStore(STORE)
        : db.createObjectStore(STORE, { keyPath: 'id' })
      if (!store.indexNames.contains(OWNER_INDEX)) {
        store.createIndex(OWNER_INDEX, 'ownerId', { unique: false })
      }
      if (request.transaction && event.oldVersion < 2) {
        const cursor = store.openCursor()
        cursor.onsuccess = () => {
          const current = cursor.result
          if (!current) {
            return
          }
          const record = current.value as Partial<CaptureRecord>
          if (!record.ownerId) {
            // Existing records cannot be safely attributed on a shared browser.
            // Keep them quarantined rather than assigning them to the first account opened.
            current.update({ ...record, ownerId: null })
          }
          current.continue()
        }
      }
    }
    request.onsuccess = () => resolve(request.result)
    request.onerror = () => reject(request.error)
  })
}

export function createCaptureStore(factory?: IDBFactory): CaptureStore {
  let dbPromise: Promise<IDBDatabase> | null = null
  const db = (): Promise<IDBDatabase> => {
    dbPromise ??= openDatabase(factory)
    return dbPromise
  }
  const tx = async (mode: IDBTransactionMode): Promise<IDBObjectStore> =>
    (await db()).transaction(STORE, mode).objectStore(STORE)
  return {
    async put(record) {
      if (!record.ownerId) {
        throw new Error('Cannot store a capture without an authenticated owner')
      }
      await promisify((await tx('readwrite')).put(record))
    },
    async get(id, ownerId) {
      const record = (await promisify((await tx('readonly')).get(id))) as CaptureRecord | undefined
      return record?.ownerId === ownerId ? record : undefined
    },
    async list(ownerId) {
      const all = (await promisify((await tx('readonly')).index(OWNER_INDEX).getAll(ownerId))) as CaptureRecord[]
      return all.sort((a, b) => a.createdAt - b.createdAt)
    },
    async remove(id, ownerId) {
      const store = await tx('readwrite')
      const record = (await promisify(store.get(id))) as CaptureRecord | undefined
      if (record?.ownerId === ownerId) {
        await promisify(store.delete(id))
      }
    }
  }
}
