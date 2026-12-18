/** Validation-screen rules: cell input checks, review ordering, reconciliation and approval gating (FR-5.x). */
import type { CellKind, ConfidenceBand, ScanCell, ScanDetail, ScanPlayer } from '../api/types'

export const PICKUP_TOKENS = ['', 'NR', '-', 'X']
export const MIN_OVERRIDE_LENGTH = 3
export const MAX_OVERRIDE_LENGTH = 200

const NUMERIC_KINDS: CellKind[] = [
  'score',
  'points',
  'out',
  'in',
  'total',
  'net',
  'points_out',
  'points_in',
  'points_total'
]
const NUMERIC_RE = /^(|\d{1,3}|NR|nr|-|X|x)$/
const HCP_RE = /^(\+?\d{1,2}(\.\d)?)?$/

export function isNumericKind(kind: CellKind): boolean {
  return NUMERIC_KINDS.includes(kind)
}

export function isPickupToken(value: string): boolean {
  return PICKUP_TOKENS.includes(value.trim().toUpperCase())
}

/** Trim and canonicalise pickup tokens; long dashes map to "-" (SPEC §4.6). */
export function normalizeCellInput(kind: CellKind, raw: string): string {
  const trimmed = raw.trim()
  if (!isNumericKind(kind)) {
    return trimmed
  }
  const dashed = trimmed.replace(/[—–_]/g, '-')
  const upper = dashed.toUpperCase()
  return upper === 'NR' || upper === 'X' ? upper : dashed
}

export type CellInputError = 'format' | 'range' | 'too_long'

/** Returns null when valid. Hole scores accept 1–20 or a pickup token (FR-5.2). */
export function validateCellInput(kind: CellKind, value: string): CellInputError | null {
  if (kind === 'hcp') {
    return HCP_RE.test(value) ? null : 'format'
  }
  if (!isNumericKind(kind)) {
    return value.length <= 80 ? null : 'too_long'
  }
  if (!NUMERIC_RE.test(value)) {
    return 'format'
  }
  if (isPickupToken(value)) {
    return null
  }
  const n = Number(value)
  if (kind === 'score' && (n < 1 || n > 20)) {
    return 'range'
  }
  if (kind === 'points' && n > 20) {
    return 'range'
  }
  return null
}

const BAND_RANK: Record<ConfidenceBand, number> = { red: 0, amber: 1, green: 2 }

export function bandRank(band: ConfidenceBand): number {
  return BAND_RANK[band]
}

/** Red first, then amber, then green; within a band by player then hole. */
export function reviewOrder(cells: ScanCell[]): ScanCell[] {
  return cells.slice().sort((a, b) => {
    const byBand = bandRank(a.band) - bandRank(b.band)
    if (byBand !== 0) {
      return byBand
    }
    const byPlayer = (a.player_position ?? 0) - (b.player_position ?? 0)
    if (byPlayer !== 0) {
      return byPlayer
    }
    return (a.hole_number ?? 0) - (b.hole_number ?? 0)
  })
}

export function flaggedCells(cells: ScanCell[]): ScanCell[] {
  return reviewOrder(cells.filter((c) => c.band !== 'green' && !c.corrected))
}

export function bandCounts(cells: ScanCell[]): Record<ConfidenceBand, number> {
  const counts: Record<ConfidenceBand, number> = { green: 0, amber: 0, red: 0 }
  for (const cell of cells) {
    counts[cell.band]++
  }
  return counts
}

/**
 * Sum of hole values; null when any hole in the segment is a pickup, empty or unreadable (segment n/a). Mirrors the
 * backend, where such a hole has gross `null` (`card._hole_result`: a non-digit or 0 is a pickup).
 */
export function sumSegment(values: string[]): number | null {
  let total = 0
  for (const value of values) {
    if (isPickupToken(value)) {
      return null
    }
    const trimmed = value.trim()
    if (!/^\d+$/.test(trimmed) || Number(trimmed) === 0) {
      return null
    }
    total += Number(trimmed)
  }
  return total
}

/**
 * A written total as the server reads it (backend `scoring.written_total`): digits only; blank, a pickup token or
 * anything else unreadable means "not written" (n/a), never a mismatch.
 */
export function parseWrittenTotal(value: string | null | undefined): number | null {
  if (value === null || value === undefined) {
    return null
  }
  const trimmed = value.trim()
  return /^\d+$/.test(trimmed) ? Number(trimmed) : null
}

export interface LocalReconciliation {
  out: number | null
  in: number | null
  total: number | null
  issues: ('out_mismatch' | 'in_mismatch' | 'total_mismatch')[]
}

/**
 * Live preview of FR §4.3 while edits are pending: holes keyed by hole number, written totals as strings.
 * Mirrors backend `scoring.check_totals` exactly; the server result is authoritative once it returns.
 */
export function reconcileLocally(
  holes: Record<number, string>,
  written: { out?: string | null; in?: string | null; total?: string | null },
  holesPlayed: number[]
): LocalReconciliation {
  const front = holesPlayed.filter((h) => h >= 1 && h <= 9).map((h) => holes[h] ?? '')
  const back = holesPlayed.filter((h) => h >= 10 && h <= 18).map((h) => holes[h] ?? '')
  const out = front.length ? sumSegment(front) : null
  const inn = back.length ? sumSegment(back) : null
  const total = holesPlayed.length ? sumSegment(holesPlayed.map((h) => holes[h] ?? '')) : null
  const writtenOut = parseWrittenTotal(written.out)
  const writtenIn = parseWrittenTotal(written.in)
  const writtenTotal = parseWrittenTotal(written.total)
  const issues: LocalReconciliation['issues'] = []
  const mismatch = (w: number | null, computed: number | null): boolean =>
    w !== null && computed !== null && w !== computed
  if (mismatch(writtenOut, out)) {
    issues.push('out_mismatch')
  }
  if (mismatch(writtenIn, inn)) {
    issues.push('in_mismatch')
  }
  const sumBroken =
    writtenOut !== null &&
    writtenIn !== null &&
    writtenTotal !== null &&
    writtenOut + writtenIn !== writtenTotal
  if (mismatch(writtenTotal, total) || sumBroken) {
    issues.push('total_mismatch')
  }
  return { out, in: inn, total, issues }
}

export type ReconciliationState = 'reconciled' | 'overridden' | 'mismatch' | 'not_applicable'

export function isValidOverride(reason: string | null | undefined): boolean {
  if (!reason) {
    return false
  }
  const length = reason.trim().length
  return length >= MIN_OVERRIDE_LENGTH && length <= MAX_OVERRIDE_LENGTH
}

export function reconciliationState(player: ScanPlayer, overrideReason?: string | null): ReconciliationState {
  if (player.status !== 'ok') {
    return 'not_applicable'
  }
  if (player.reconciles) {
    return 'reconciled'
  }
  return isValidOverride(overrideReason ?? player.override_reason) ? 'overridden' : 'mismatch'
}

export type ApprovalBlocker =
  | { code: 'scan_invalid_status' }
  | { code: 'course_required' }
  | { code: 'tee_required' }
  | { code: 'no_players' }
  | { code: 'golfer_not_linked'; position: number }
  | { code: 'totals_not_reconciled'; position: number }

/** FR-5.5: every ok player linked; reconciles or override ≥ 3 chars; course and tee known. */
export function approvalBlockers(scan: ScanDetail, overrides: Record<number, string>): ApprovalBlocker[] {
  const blockers: ApprovalBlocker[] = []
  if (scan.status !== 'needs_review') {
    blockers.push({ code: 'scan_invalid_status' })
  }
  if (!scan.course_id) {
    blockers.push({ code: 'course_required' })
  }
  if (!scan.tee_id && scan.players.some((p) => !p.tee_id)) {
    blockers.push({ code: 'tee_required' })
  }
  if (scan.players.length === 0) {
    blockers.push({ code: 'no_players' })
  }
  for (const player of scan.players) {
    if (player.status !== 'ok') {
      continue
    }
    if (!player.golfer_id) {
      blockers.push({ code: 'golfer_not_linked', position: player.position })
    }
    if (reconciliationState(player, overrides[player.position]) === 'mismatch') {
      blockers.push({ code: 'totals_not_reconciled', position: player.position })
    }
  }
  return blockers
}

export function approveOverrides(
  scan: ScanDetail,
  overrides: Record<number, string>
): { position: number; reason: string }[] {
  return scan.players
    .filter((p) => p.status === 'ok' && !p.reconciles && isValidOverride(overrides[p.position]))
    .map((p) => ({ position: p.position, reason: (overrides[p.position] as string).trim() }))
}
