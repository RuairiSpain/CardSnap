/** Scorecard display helpers (SPEC §3.14): strokes received as dots, score-to-par classes, thru labels. */
import type { LeaderboardRow } from '../api/types'

export function strokeDots(strokes: number): string {
  if (strokes <= 0) {
    return strokes < 0 ? `+${-strokes}` : ''
  }
  return strokes <= 3 ? '•'.repeat(strokes) : `${strokes}•`
}

export type ScoreClass = 'eagle' | 'birdie' | 'par' | 'bogey' | 'double' | 'none'

export function scoreClass(gross: number | null, par: number): ScoreClass {
  if (gross === null) {
    return 'none'
  }
  const diff = gross - par
  if (diff <= -2) {
    return 'eagle'
  }
  if (diff === -1) {
    return 'birdie'
  }
  if (diff === 0) {
    return 'par'
  }
  return diff === 1 ? 'bogey' : 'double'
}

/** 0 → "E", +3 → "+3", −2 → "−2" (typographic minus), null → "–". */
export function formatToPar(value: number | null | undefined): string {
  if (value === null || value === undefined) {
    return '–'
  }
  if (value === 0) {
    return 'E'
  }
  return value > 0 ? `+${value}` : `−${Math.abs(value)}`
}

/** "F" for a finished, ranked card; the hole count for cards in progress; empty otherwise (NR/DQ). */
export function thruLabel(row: Pick<LeaderboardRow, 'in_progress' | 'thru' | 'status' | 'position'>): string {
  if (row.in_progress) {
    return String(row.thru ?? 0)
  }
  return row.status === 'ok' && row.position !== null ? 'F' : ''
}

export function splitNines<T extends { hole: number }>(holes: T[]): { out: T[]; in: T[] } {
  return { out: holes.filter((h) => h.hole <= 9), in: holes.filter((h) => h.hole >= 10) }
}
