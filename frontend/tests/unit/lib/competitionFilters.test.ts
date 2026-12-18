import { describe, expect, it } from 'vitest'
import { isPhase, normalizeSearch, PHASES, SEARCH_MAX, seasonYears } from '@/lib/competitionFilters'

describe('competition filters', () => {
  it('lists phases and seasons', () => {
    expect(PHASES).toEqual(['current', 'upcoming', 'past'])
    expect(seasonYears(2026, 3)).toEqual([2026, 2025, 2024])
    expect(seasonYears(2026)).toHaveLength(6)
    expect(seasonYears(2026, -1)).toEqual([])
    expect(isPhase('past')).toBe(true)
    expect(isPhase('open')).toBe(false)
    expect(isPhase(1)).toBe(false)
  })

  it('normalizes the search text', () => {
    expect(normalizeSearch('   ')).toBeUndefined()
    expect(normalizeSearch('  Spring   Medal ')).toBe('Spring Medal')
    expect(normalizeSearch('x'.repeat(200))).toHaveLength(SEARCH_MAX)
  })
})
