/** Leaderboard display helpers (FR-7.2, API §9). */
import type { CompetitionFormat, Countback, LeaderboardRow, LeaderboardType, ScoringBasis } from '../api/types'

export const COUNTBACK_KEYS = ['last9', 'last6', 'last3', 'last1'] as const
export type CountbackKey = (typeof COUNTBACK_KEYS)[number]

export function countbackEntries(countback: Countback | null): { key: CountbackKey; value: string }[] {
  if (!countback) {
    return []
  }
  return COUNTBACK_KEYS.filter((k) => countback[k] !== null && countback[k] !== undefined).map((key) => ({
    key,
    value: String(countback[key])
  }))
}

export type ScoreColumn = 'net' | 'gross' | 'points' | 'par_bogey'

export function primaryColumn(format: CompetitionFormat, basis: ScoringBasis): ScoreColumn {
  if (format === 'stableford') {
    return 'points'
  }
  if (format === 'par_bogey') {
    return 'par_bogey'
  }
  return basis === 'net' ? 'net' : 'gross'
}

export function primaryScore(row: LeaderboardRow, column: ScoreColumn): number | null {
  return row[column]
}

/** Par/bogey totals are shown signed ("+2", "0", "−1"); others as plain integers. */
export function formatScore(value: number | null, column: ScoreColumn): string {
  if (value === null) {
    return '–'
  }
  if (column === 'par_bogey') {
    return value > 0 ? `+${value}` : value < 0 ? `−${Math.abs(value)}` : '0'
  }
  return String(value)
}

export function isRanked(row: LeaderboardRow): boolean {
  return row.position !== null
}

export const LEADERBOARD_TYPES: LeaderboardType[] = ['scratch', 'handicap']

/** Scratch boards rank on gross results, handicap boards on net (SPEC §3.14). */
export function basisFor(type: LeaderboardType): ScoringBasis {
  return type === 'scratch' ? 'gross' : 'net'
}

export function defaultType(basis: ScoringBasis): LeaderboardType {
  return basis === 'gross' ? 'scratch' : 'handicap'
}

export function boardColumn(format: CompetitionFormat, type: LeaderboardType): ScoreColumn {
  return primaryColumn(format, basisFor(type))
}
