/** Competition list filters (API §9.1): phase, season year and name search. */
import type { CompetitionPhase } from '../api/types'

export const PHASES: CompetitionPhase[] = ['current', 'upcoming', 'past']
export const SEARCH_MAX = 120

/** The current season first, then `count - 1` earlier ones. */
export function seasonYears(currentYear: number, count = 6): number[] {
  return Array.from({ length: Math.max(0, count) }, (_, i) => currentYear - i)
}

export function normalizeSearch(value: string): string | undefined {
  const trimmed = value.trim().replace(/\s+/g, ' ').slice(0, SEARCH_MAX)
  return trimmed || undefined
}

export function isPhase(value: unknown): value is CompetitionPhase {
  return typeof value === 'string' && (PHASES as string[]).includes(value)
}
