import { describe, expect, it } from 'vitest'
import {
  approvalBlockers,
  approveOverrides,
  bandCounts,
  bandRank,
  flaggedCells,
  isNumericKind,
  isPickupToken,
  isValidOverride,
  normalizeCellInput,
  parseWrittenTotal,
  reconcileLocally,
  reconciliationState,
  reviewOrder,
  sumSegment,
  validateCellInput
} from '@/lib/reconciliation'
import { makeCell, makePlayer, makeScan } from '../../fixtures'

const ALL18 = Array.from({ length: 18 }, (_, i) => i + 1)

function fours(overrides: Record<number, string> = {}): Record<number, string> {
  const holes: Record<number, string> = {}
  for (const h of ALL18) {
    holes[h] = '4'
  }
  return { ...holes, ...overrides }
}

describe('cell input', () => {
  it('classifies kinds and pickup tokens', () => {
    expect(isNumericKind('score')).toBe(true)
    expect(isNumericKind('name')).toBe(false)
    for (const token of ['', ' nr ', '-', 'x', 'X', 'NR']) {
      expect(isPickupToken(token)).toBe(true)
    }
    expect(isPickupToken('5')).toBe(false)
  })

  it('normalizes input', () => {
    expect(normalizeCellInput('name', '  Bob ')).toBe('Bob')
    expect(normalizeCellInput('score', ' nr ')).toBe('NR')
    expect(normalizeCellInput('score', 'x')).toBe('X')
    expect(normalizeCellInput('score', '—')).toBe('-')
    expect(normalizeCellInput('score', ' 5 ')).toBe('5')
  })

  it('validates values per kind', () => {
    expect(validateCellInput('hcp', '+2.3')).toBeNull()
    expect(validateCellInput('hcp', 'abc')).toBe('format')
    expect(validateCellInput('name', 'x'.repeat(81))).toBe('too_long')
    expect(validateCellInput('name', 'Ana')).toBeNull()
    expect(validateCellInput('score', 'abc')).toBe('format')
    expect(validateCellInput('score', '')).toBeNull()
    expect(validateCellInput('score', 'NR')).toBeNull()
    expect(validateCellInput('score', '0')).toBe('range')
    expect(validateCellInput('score', '21')).toBe('range')
    expect(validateCellInput('score', '20')).toBeNull()
    expect(validateCellInput('points', '21')).toBe('range')
    expect(validateCellInput('points', '0')).toBeNull()
    expect(validateCellInput('total', '150')).toBeNull()
  })
})

describe('review ordering', () => {
  const cells = [
    makeCell({ id: 'g', band: 'green' }),
    makeCell({ id: 'a2', band: 'amber', player_position: 2, hole_number: 1 }),
    makeCell({ id: 'a1b', band: 'amber', player_position: 1, hole_number: 5 }),
    makeCell({ id: 'a1a', band: 'amber', player_position: 1, hole_number: 3 }),
    makeCell({ id: 'r', band: 'red', player_position: null, hole_number: null }),
    makeCell({ id: 'fixed', band: 'red', corrected: true })
  ]

  it('ranks bands red → amber → green', () => {
    expect(bandRank('red')).toBe(0)
    expect(bandRank('amber')).toBe(1)
    expect(bandRank('green')).toBe(2)
  })

  it('sorts red first, then amber by player and hole', () => {
    expect(reviewOrder(cells).map((c) => c.id)).toEqual(['r', 'fixed', 'a1a', 'a1b', 'a2', 'g'])
  })

  it('lists flagged cells that are not corrected', () => {
    expect(flaggedCells(cells).map((c) => c.id)).toEqual(['r', 'a1a', 'a1b', 'a2'])
  })

  it('counts bands', () => {
    expect(bandCounts(cells)).toEqual({ green: 1, amber: 3, red: 2 })
  })
})

describe('local reconciliation', () => {
  it('sums segments and treats pickups/garbage as n/a', () => {
    expect(sumSegment(['4', '5'])).toBe(9)
    expect(sumSegment(['4', 'NR'])).toBeNull()
    expect(sumSegment(['4', 'abc'])).toBeNull()
  })

  it('reconciles matching totals', () => {
    const result = reconcileLocally(fours(), { out: '36', in: '36', total: '72' }, ALL18)
    expect(result).toEqual({ out: 36, in: 36, total: 72, issues: [] })
  })

  it('reports out, in and total mismatches', () => {
    expect(reconcileLocally(fours(), { out: '35' }, ALL18).issues).toEqual(['out_mismatch'])
    expect(reconcileLocally(fours(), { in: '30', total: '70' }, ALL18).issues).toEqual(['in_mismatch', 'total_mismatch'])
  })

  it('checks out + in = total even when a segment has a pickup', () => {
    const result = reconcileLocally(fours({ 10: 'NR' }), { out: '36', in: '30', total: '70' }, ALL18)
    expect(result.in).toBeNull()
    expect(result.issues).toEqual(['total_mismatch'])
  })

  it('reads written totals like the backend (pickup tokens and garbage are n/a, never a mismatch)', () => {
    expect(parseWrittenTotal(' 36 ')).toBe(36)
    expect(parseWrittenTotal('NR')).toBeNull()
    expect(parseWrittenTotal('-')).toBeNull()
    expect(parseWrittenTotal('3x')).toBeNull()
    expect(parseWrittenTotal(undefined)).toBeNull()
    expect(reconcileLocally(fours(), { out: 'NR', in: 'X', total: '-' }, ALL18).issues).toEqual([])
    expect(reconcileLocally(fours(), { out: '36', in: '36', total: 'NR' }, ALL18).issues).toEqual([])
    expect(sumSegment(['4', '0'])).toBeNull()
    expect(reconcileLocally({}, {}, []).total).toBeNull()
  })

  it('ignores blank written totals and handles nine-hole rounds', () => {
    expect(reconcileLocally(fours(), { out: ' ', in: null }, ALL18).issues).toEqual([])
    const front = reconcileLocally(fours(), {}, ALL18.slice(0, 9))
    expect(front.in).toBeNull()
    expect(front.out).toBe(36)
    const back = reconcileLocally({}, {}, ALL18.slice(9))
    expect(back.out).toBeNull()
    expect(back.in).toBeNull()
  })
})

describe('approval gating', () => {
  it('validates override reasons', () => {
    expect(isValidOverride(null)).toBe(false)
    expect(isValidOverride('ab')).toBe(false)
    expect(isValidOverride(' abc ')).toBe(true)
    expect(isValidOverride('x'.repeat(201))).toBe(false)
  })

  it('derives the reconciliation state', () => {
    expect(reconciliationState(makePlayer({ status: 'no_return' }))).toBe('not_applicable')
    expect(reconciliationState(makePlayer())).toBe('reconciled')
    const mismatch = makePlayer({ reconciles: false })
    expect(reconciliationState(mismatch)).toBe('mismatch')
    expect(reconciliationState(mismatch, 'Marker added wrong')).toBe('overridden')
    expect(reconciliationState(makePlayer({ reconciles: false, override_reason: 'Saved reason' }))).toBe('overridden')
  })

  it('has no blockers for a clean scan', () => {
    expect(approvalBlockers(makeScan(), {})).toEqual([])
  })

  it('lists every blocker', () => {
    const scan = makeScan({
      status: 'approved',
      course_id: null,
      tee_id: null,
      players: [
        makePlayer({ position: 1, golfer_id: null, reconciles: false, tee_id: null }),
        makePlayer({ position: 2, status: 'disqualified', golfer_id: null })
      ]
    })
    expect(approvalBlockers(scan, {})).toEqual([
      { code: 'scan_invalid_status' },
      { code: 'course_required' },
      { code: 'tee_required' },
      { code: 'golfer_not_linked', position: 1 },
      { code: 'totals_not_reconciled', position: 1 }
    ])
    expect(approvalBlockers(makeScan({ players: [] }), {})).toEqual([{ code: 'no_players' }])
  })

  it('accepts a per-player tee and an override reason', () => {
    const scan = makeScan({ tee_id: null, players: [makePlayer({ reconciles: false })] })
    expect(approvalBlockers(scan, { 1: 'Marker error' })).toEqual([])
  })

  it('builds approve overrides only for non-reconciling ok players', () => {
    const scan = makeScan({
      players: [
        makePlayer({ position: 1, reconciles: false }),
        makePlayer({ position: 2 }),
        makePlayer({ position: 3, reconciles: false }),
        makePlayer({ position: 4, reconciles: false, status: 'no_return' })
      ]
    })
    expect(approveOverrides(scan, { 1: ' Marker error ', 2: 'unused', 3: 'no', 4: 'ignored' })).toEqual([
      { position: 1, reason: 'Marker error' }
    ])
  })
})
