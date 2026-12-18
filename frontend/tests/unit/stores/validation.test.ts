import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { golfersApi } from '@/api/endpoints/golfers'
import { scansApi } from '@/api/endpoints/scans'
import { EDIT_DEBOUNCE_MS, useValidationStore } from '@/stores/validation'
import { makeCell, makeGolfer, makePlayer, makeScan, makeSummary } from '../../fixtures'

beforeEach(() => setActivePinia(createPinia()))

function scanWithCells() {
  return makeScan({
    cells: [
      makeCell({ id: 'green', band: 'green', value: '5' }),
      makeCell({ id: 'amber', band: 'amber', value: '4', hole_number: 2 }),
      makeCell({ id: 'red', band: 'red', value: '9', hole_number: 3 }),
      makeCell({ id: 'name', kind: 'name', value: 'J Smith', hole_number: null })
    ]
  })
}

async function loaded() {
  vi.spyOn(scansApi, 'get').mockResolvedValue(scanWithCells())
  const v = useValidationStore()
  await v.load('scan-1')
  return v
}

describe('validation store: loading', () => {
  it('loads the scan and focuses the first red cell', async () => {
    const v = await loaded()
    expect(v.focusedCellId).toBe('red')
    expect(v.focusedCell?.id).toBe('red')
    expect(v.counts).toEqual({ green: 2, amber: 1, red: 1 })
    expect(v.flagged.map((c) => c.id)).toEqual(['red', 'amber'])
    expect(v.editable).toBe(true)
    expect(v.isProcessing).toBe(false)
    expect(v.overrides).toEqual({ 1: '' })
  })

  it('focuses nothing when no cell is flagged and records load errors', async () => {
    vi.spyOn(scansApi, 'get').mockResolvedValueOnce(makeScan()).mockRejectedValueOnce(new Error('scan_not_found'))
    const v = useValidationStore()
    await v.load('scan-1')
    expect(v.focusedCellId).toBeNull()
    expect(v.focusedCell).toBeNull()
    await expect(v.load('x')).rejects.toThrow('scan_not_found')
    expect(v.lastError).toBeInstanceOf(Error)
    expect(v.loading).toBe(false)
  })

  it('exposes empty derived state before loading', () => {
    const v = useValidationStore()
    expect(v.flagged).toEqual([])
    expect(v.counts).toEqual({ green: 0, amber: 0, red: 0 })
    expect(v.blockers).toEqual([])
    expect(v.canApprove).toBe(false)
  })

  it('refreshes while keeping local overrides', async () => {
    const v = await loaded()
    v.setOverride(1, 'Kept')
    const get = vi.spyOn(scansApi, 'get').mockResolvedValue(makeScan({ status: 'processing' }))
    await v.refresh()
    expect(v.overrides[1]).toBe('Kept')
    expect(v.isProcessing).toBe(true)
    v.reset()
    await v.refresh()
    expect(get).toHaveBeenCalledTimes(1)
  })

  it('uses the saved override reason when there is no local one', async () => {
    vi.spyOn(scansApi, 'get').mockResolvedValue(makeScan({ players: [makePlayer({ override_reason: 'Saved' })] }))
    const v = useValidationStore()
    await v.load('scan-1')
    expect(v.overrides[1]).toBe('Saved')
  })
})

describe('validation store: editing', () => {
  it('tracks pending edits, normalising and validating input', async () => {
    const v = await loaded()
    v.setCellValue('missing', '3')
    expect(v.pendingCount).toBe(0)
    v.setCellValue('red', ' 4 ')
    expect(v.pending).toEqual({ red: '4' })
    expect(v.cellValue(v.cellsById.get('red')!)).toBe('4')
    expect(v.canApprove).toBe(false)
    v.setCellValue('red', '25')
    expect(v.invalid).toEqual({ red: 'range' })
    expect(v.pending).toEqual({})
    v.setCellValue('red', '9')
    expect(v.invalid).toEqual({})
    expect(v.pending).toEqual({})
    v.setCellValue('amber', 'nr')
    v.restoreCell('amber')
    expect(v.pending).toEqual({})
  })

  it('debounces commits on blur and sends a batch', async () => {
    vi.useFakeTimers()
    const v = await loaded()
    const edit = vi.spyOn(scansApi, 'editCells').mockResolvedValue(makeScan({ cells: [makeCell({ id: 'red', value: '4', corrected: true })] }))
    v.commitCell()
    v.setCellValue('red', '4')
    v.commitCell()
    v.setCellValue('amber', '5')
    v.commitCell()
    vi.advanceTimersByTime(EDIT_DEBOUNCE_MS)
    await vi.runAllTimersAsync()
    expect(edit).toHaveBeenCalledTimes(1)
    expect(edit).toHaveBeenCalledWith('scan-1', [
      { cell_id: 'red', value: '4' },
      { cell_id: 'amber', value: '5' }
    ])
    expect(v.pending).toEqual({})
    vi.useRealTimers()
  })

  it('keeps edits typed while a batch was in flight', async () => {
    const v = await loaded()
    let resolve: (value: ReturnType<typeof makeScan>) => void = () => undefined
    vi.spyOn(scansApi, 'editCells').mockReturnValue(new Promise((r) => (resolve = r)))
    v.setCellValue('red', '4')
    const flushing = v.flushEdits()
    v.setCellValue('red', '6')
    resolve(scanWithCells())
    await flushing
    expect(v.pending).toEqual({ red: '6' })
  })

  it('records failed batches and swallows them in the debounced path', async () => {
    vi.useFakeTimers()
    const v = await loaded()
    vi.spyOn(scansApi, 'editCells').mockRejectedValue(new Error('cell_value_invalid'))
    v.setCellValue('red', '4')
    v.commitCell()
    await vi.runAllTimersAsync()
    expect(v.lastError).toBeInstanceOf(Error)
    expect(v.saving).toBe(false)
    vi.useRealTimers()
  })

  it('does nothing when flushing without a scan or edits', async () => {
    const edit = vi.spyOn(scansApi, 'editCells')
    const v = useValidationStore()
    await v.flushEdits()
    const ready = await loaded()
    await ready.flushEdits()
    expect(edit).not.toHaveBeenCalled()
    expect(v).toBe(ready)
  })
})

describe('validation store: players and actions', () => {
  it('links, creates and updates players', async () => {
    const v = await loaded()
    const update = vi.spyOn(scansApi, 'updatePlayer').mockResolvedValue(makeScan())
    vi.spyOn(golfersApi, 'create').mockResolvedValue(makeGolfer({ id: 'new-golfer' }))
    await v.linkGolfer(1, 'golfer-2')
    expect(update).toHaveBeenLastCalledWith('scan-1', 1, { golfer_id: 'golfer-2' })
    await v.createAndLinkGolfer(1, ' New Person ')
    expect(update).toHaveBeenLastCalledWith('scan-1', 1, { golfer_id: 'new-golfer' })
    v.setOverride(1, '  Marker error ')
    await v.saveOverride(1)
    expect(update).toHaveBeenLastCalledWith('scan-1', 1, { override_reason: 'Marker error' })
    v.setOverride(1, '  ')
    await v.saveOverride(1)
    expect(update).toHaveBeenLastCalledWith('scan-1', 1, { override_reason: null })
    await v.saveOverride(4)
    expect(update).toHaveBeenLastCalledWith('scan-1', 4, { override_reason: null })
  })

  it('resets saving when a player update fails', async () => {
    const v = await loaded()
    vi.spyOn(scansApi, 'updatePlayer').mockRejectedValue(new Error('x'))
    await expect(v.updatePlayer(1, { status: 'no_return' })).rejects.toThrow('x')
    expect(v.saving).toBe(false)
  })

  it('updates metadata synchronously or switches to processing on 202', async () => {
    const v = await loaded()
    const update = vi.spyOn(scansApi, 'update').mockResolvedValueOnce(makeScan({ played_on: '2026-05-02' }))
    await v.updateMeta({ played_on: '2026-05-02' })
    expect(v.scan?.played_on).toBe('2026-05-02')
    update.mockResolvedValueOnce(makeSummary({ status: 'processing' }))
    await v.updateMeta({ course_id: 'course-2' })
    expect(v.scan?.status).toBe('processing')
    expect(v.scan?.course_id).toBe('course-2')
    update.mockRejectedValueOnce(new Error('x'))
    await expect(v.updateMeta({ tee_id: null })).rejects.toThrow('x')
    expect(v.saving).toBe(false)
  })

  it('approves after flushing pending edits, sending overrides', async () => {
    const v = await loaded()
    vi.spyOn(scansApi, 'editCells').mockResolvedValue(scanWithCells())
    const approve = vi.spyOn(scansApi, 'approve').mockResolvedValue({ scan: makeScan({ status: 'approved' }), rounds: [] })
    v.setCellValue('red', '4')
    await v.approve()
    expect(approve).toHaveBeenCalledWith('scan-1', [])
    expect(v.scan?.status).toBe('approved')
    expect(v.editable).toBe(false)
  })

  it('rejects, reprocesses, reopens and deletes', async () => {
    const v = await loaded()
    vi.spyOn(scansApi, 'reject').mockResolvedValue(makeSummary({ status: 'rejected' }))
    await v.reject('illegible', null)
    expect(v.scan?.status).toBe('rejected')
    expect(v.scan?.rejected_reason).toBe('illegible')
    vi.spyOn(scansApi, 'reprocess').mockResolvedValue(makeSummary({ status: 'processing' }))
    v.setCellValue('amber', '5')
    await v.reprocess()
    expect(v.scan?.status).toBe('processing')
    expect(v.pending).toEqual({})
    vi.spyOn(scansApi, 'reopen').mockResolvedValue(makeScan({ status: 'needs_review' }))
    await v.reopen()
    expect(v.scan?.status).toBe('needs_review')
    vi.spyOn(scansApi, 'remove').mockResolvedValue(undefined)
    await v.remove()
    expect(v.scan).toBeNull()
  })

  it('moves focus between flagged cells', async () => {
    const v = await loaded()
    v.focus('amber')
    v.focusNextFlagged()
    expect(v.focusedCellId).toBe('red')
    v.focus(null)
    v.focusNextFlagged()
    expect(v.focusedCellId).toBe('red')
    v.reset()
    v.focusNextFlagged()
    expect(v.focusedCellId).toBeNull()
  })
})
