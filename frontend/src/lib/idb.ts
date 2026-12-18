/** Tiny IndexedDB wrapper for the offline capture queue (SPEC FR-4.5: DB `cardsnap-offline`, store `captures`). */
import type { IsoDate, ScoreModeRequest, Uuid } from '../api/types'

export const DB_NAME = 'cardsnap-offline'
export const STORE = 'captures'
export const DB_VERSION = 1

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
  get(id: Uuid): Promise<CaptureRecord | undefined>
  list(): Promise<CaptureRecord[]>
  remove(id: Uuid): Promise<void>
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
    request.onupgradeneeded = () => {
      const db = request.result
      if (!db.objectStoreNames.contains(STORE)) {
        db.createObjectStore(STORE, { keyPath: 'id' })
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
      await promisify((await tx('readwrite')).put(record))
    },
    async get(id) {
      return (await promisify((await tx('readonly')).get(id))) as CaptureRecord | undefined
    },
    async list() {
      const all = (await promisify((await tx('readonly')).getAll())) as CaptureRecord[]
      return all.sort((a, b) => a.createdAt - b.createdAt)
    },
    async remove(id) {
      await promisify((await tx('readwrite')).delete(id))
    }
  }
}
