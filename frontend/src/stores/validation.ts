import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { golfersApi } from '../api/endpoints/golfers'
import { isScanDetail, scansApi } from '../api/endpoints/scans'
import type { ManualRejectReason, PlayerUpdate, ScanCell, ScanDetail, ScanUpdate } from '../api/types'
import { debounce } from '../lib/debounce'
import {
  approvalBlockers,
  approveOverrides,
  bandCounts,
  flaggedCells,
  normalizeCellInput,
  validateCellInput,
  type CellInputError
} from '../lib/reconciliation'

export const EDIT_DEBOUNCE_MS = 400

export const useValidationStore = defineStore('validation', () => {
  const scan = ref<ScanDetail | null>(null)
  const loading = ref(false)
  const saving = ref(false)
  const focusedCellId = ref<string | null>(null)
  const pending = ref<Record<string, string>>({})
  const invalid = ref<Record<string, CellInputError>>({})
  const overrides = ref<Record<number, string>>({})
  const lastError = ref<unknown>(null)

  const cellsById = computed(() => {
    const map = new Map<string, ScanCell>()
    for (const cell of scan.value?.cells ?? []) {
      map.set(cell.id, cell)
    }
    return map
  })
  const focusedCell = computed(() => (focusedCellId.value ? cellsById.value.get(focusedCellId.value) ?? null : null))
  const flagged = computed(() => flaggedCells(scan.value?.cells ?? []))
  const counts = computed(() => bandCounts(scan.value?.cells ?? []))
  const pendingCount = computed(() => Object.keys(pending.value).length)
  const blockers = computed(() => (scan.value ? approvalBlockers(scan.value, overrides.value) : []))
  const canApprove = computed(
    () => scan.value !== null && blockers.value.length === 0 && pendingCount.value === 0 && !saving.value
  )
  const isProcessing = computed(() => scan.value?.status === 'uploaded' || scan.value?.status === 'processing')
  const editable = computed(() => scan.value?.status === 'needs_review')

  function adoptScan(next: ScanDetail): void {
    scan.value = next
    const nextOverrides: Record<number, string> = {}
    for (const player of next.players) {
      const local = overrides.value[player.position]
      nextOverrides[player.position] = local ?? player.override_reason ?? ''
    }
    overrides.value = nextOverrides
  }

  async function load(scanId: string): Promise<void> {
    loading.value = true
    lastError.value = null
    try {
      overrides.value = {}
      pending.value = {}
      invalid.value = {}
      adoptScan(await scansApi.get(scanId))
      const first = flagged.value[0]
      focusedCellId.value = first ? first.id : null
    } catch (error) {
      lastError.value = error
      throw error
    } finally {
      loading.value = false
    }
  }

  /** Re-fetch without resetting local state (used by polling). */
  async function refresh(): Promise<void> {
    if (scan.value) {
      adoptScan(await scansApi.get(scan.value.id))
    }
  }

  function cellValue(cell: ScanCell): string {
    return pending.value[cell.id] ?? cell.value
  }

  function setCellValue(cellId: string, raw: string): void {
    const cell = cellsById.value.get(cellId)
    if (!cell) {
      return
    }
    const value = normalizeCellInput(cell.kind, raw)
    const error = validateCellInput(cell.kind, value)
    const nextInvalid = { ...invalid.value }
    if (error) {
      nextInvalid[cellId] = error
    } else {
      delete nextInvalid[cellId]
    }
    invalid.value = nextInvalid
    const nextPending = { ...pending.value }
    if (value === cell.value || error) {
      delete nextPending[cellId]
    } else {
      nextPending[cellId] = value
    }
    pending.value = nextPending
  }

  /** Esc: drop the local edit and show the server value again. */
  function restoreCell(cellId: string): void {
    const nextPending = { ...pending.value }
    delete nextPending[cellId]
    pending.value = nextPending
    const nextInvalid = { ...invalid.value }
    delete nextInvalid[cellId]
    invalid.value = nextInvalid
  }

  async function flushEdits(): Promise<void> {
    if (!scan.value) {
      return
    }
    const snapshot = { ...pending.value }
    const edits = Object.entries(snapshot).map(([cell_id, value]) => ({ cell_id, value }))
    if (edits.length === 0) {
      return
    }
    saving.value = true
    try {
      const updated = await scansApi.editCells(scan.value.id, edits)
      const nextPending = { ...pending.value }
      for (const edit of edits) {
        if (nextPending[edit.cell_id] === edit.value) {
          delete nextPending[edit.cell_id]
        }
      }
      pending.value = nextPending
      adoptScan(updated)
    } catch (error) {
      lastError.value = error
      throw error
    } finally {
      saving.value = false
    }
  }

  const debouncedFlush = debounce(() => {
    flushEdits().catch(() => undefined)
  }, EDIT_DEBOUNCE_MS)

  /** Called when a cell loses focus (FR-5.3): batch edits, debounced 400 ms. */
  function commitCell(): void {
    if (pendingCount.value > 0) {
      debouncedFlush.call()
    }
  }

  async function updatePlayer(position: number, body: PlayerUpdate): Promise<void> {
    const current = scan.value as ScanDetail
    saving.value = true
    try {
      adoptScan(await scansApi.updatePlayer(current.id, position, body))
    } finally {
      saving.value = false
    }
  }

  function linkGolfer(position: number, golferId: string | null): Promise<void> {
    return updatePlayer(position, { golfer_id: golferId })
  }

  async function createAndLinkGolfer(position: number, displayName: string): Promise<void> {
    const golfer = await golfersApi.create({ display_name: displayName.trim() })
    await linkGolfer(position, golfer.id)
  }

  function setOverride(position: number, reason: string): void {
    overrides.value = { ...overrides.value, [position]: reason }
  }

  async function saveOverride(position: number): Promise<void> {
    const reason = (overrides.value[position] ?? '').trim()
    await updatePlayer(position, { override_reason: reason || null })
  }

  /** PATCH metadata. A course change may re-enqueue processing (202 ScanSummary). */
  async function updateMeta(body: ScanUpdate): Promise<void> {
    const current = scan.value as ScanDetail
    saving.value = true
    try {
      const result = await scansApi.update(current.id, body)
      if (isScanDetail(result)) {
        adoptScan(result)
      } else {
        scan.value = { ...current, ...body, status: result.status } as ScanDetail
      }
    } finally {
      saving.value = false
    }
  }

  async function approve(): Promise<void> {
    debouncedFlush.cancel()
    await flushEdits()
    const current = scan.value as ScanDetail
    const result = await scansApi.approve(current.id, approveOverrides(current, overrides.value))
    adoptScan(result.scan)
  }

  async function reject(reason: ManualRejectReason, note: string | null): Promise<void> {
    const current = scan.value as ScanDetail
    const summary = await scansApi.reject(current.id, reason, note)
    scan.value = { ...current, status: summary.status, rejected_reason: reason }
  }

  async function reprocess(): Promise<void> {
    const current = scan.value as ScanDetail
    const summary = await scansApi.reprocess(current.id)
    pending.value = {}
    scan.value = { ...current, status: summary.status }
  }

  async function reopen(): Promise<void> {
    const current = scan.value as ScanDetail
    adoptScan(await scansApi.reopen(current.id))
  }

  async function remove(): Promise<void> {
    const current = scan.value as ScanDetail
    await scansApi.remove(current.id)
    scan.value = null
  }

  function focus(cellId: string | null): void {
    focusedCellId.value = cellId
  }

  function focusNextFlagged(): void {
    const list = flagged.value
    if (list.length === 0) {
      return
    }
    const index = list.findIndex((c) => c.id === focusedCellId.value)
    const next = list[(index + 1) % list.length] as ScanCell
    focusedCellId.value = next.id
  }

  function reset(): void {
    debouncedFlush.cancel()
    scan.value = null
    pending.value = {}
    invalid.value = {}
    overrides.value = {}
    focusedCellId.value = null
    lastError.value = null
  }

  return {
    scan,
    loading,
    saving,
    focusedCellId,
    focusedCell,
    pending,
    invalid,
    overrides,
    lastError,
    cellsById,
    flagged,
    counts,
    pendingCount,
    blockers,
    canApprove,
    isProcessing,
    editable,
    load,
    refresh,
    cellValue,
    setCellValue,
    restoreCell,
    flushEdits,
    commitCell,
    updatePlayer,
    linkGolfer,
    createAndLinkGolfer,
    setOverride,
    saveOverride,
    updateMeta,
    approve,
    reject,
    reprocess,
    reopen,
    remove,
    focus,
    focusNextFlagged,
    reset
  }
})
