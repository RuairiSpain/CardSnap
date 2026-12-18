import { api } from '../client'
import type {
  ApproveOverride,
  ApproveResult,
  CellEdit,
  ManualRejectReason,
  Page,
  PlayerUpdate,
  ScanCounts,
  ScanCreate,
  ScanDetail,
  ScanFilters,
  ScanSummary,
  ScanUpdate
} from '../types'

export const scansApi = {
  create: (body: ScanCreate, clubId?: string) =>
    api.post<ScanSummary>('/scans', body, {
      clubId,
      headers: body.client_capture_id ? { 'Idempotency-Key': body.client_capture_id } : undefined
    }),
  list: (filters: ScanFilters = {}) =>
    api.get<Page<ScanSummary>>('/scans', {
      query: {
        status: filters.status,
        competition_id: filters.competition_id,
        course_id: filters.course_id,
        from: filters.from,
        to: filters.to,
        q: filters.q,
        limit: filters.limit,
        cursor: filters.cursor
      }
    }),
  counts: () => api.get<ScanCounts>('/scans/counts'),
  get: (scanId: string) => api.get<ScanDetail>(`/scans/${scanId}`),
  /** 200 ScanDetail, or 202 ScanSummary when the course change re-enqueues processing. */
  update: (scanId: string, body: ScanUpdate) => api.patch<ScanDetail | ScanSummary>(`/scans/${scanId}`, body),
  remove: (scanId: string) => api.del(`/scans/${scanId}`),
  editCells: (scanId: string, edits: CellEdit[]) => api.patch<ScanDetail>(`/scans/${scanId}/cells`, { edits }),
  updatePlayer: (scanId: string, position: number, body: PlayerUpdate) =>
    api.patch<ScanDetail>(`/scans/${scanId}/players/${position}`, body),
  approve: (scanId: string, overrides: ApproveOverride[]) =>
    api.post<ApproveResult>(`/scans/${scanId}/approve`, { overrides }),
  reject: (scanId: string, reason: ManualRejectReason, note: string | null) =>
    api.post<ScanSummary>(`/scans/${scanId}/reject`, { reason, note }),
  reprocess: (scanId: string) => api.post<ScanSummary>(`/scans/${scanId}/reprocess`),
  reopen: (scanId: string) => api.post<ScanDetail>(`/scans/${scanId}/reopen`)
}

export function isScanDetail(value: ScanDetail | ScanSummary): value is ScanDetail {
  return 'cells' in value
}
