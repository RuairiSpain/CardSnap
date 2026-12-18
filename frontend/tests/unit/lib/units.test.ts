import { describe, expect, it } from 'vitest'
import { METRES_PER_YARD, convertLength, metresToYards, yardsToMetres } from '@/lib/units'

describe('units', () => {
  it('uses 1 yd = 0.9144 m', () => {
    expect(METRES_PER_YARD).toBe(0.9144)
  })

  it('converts and rounds to integers', () => {
    expect(yardsToMetres(100)).toBe(91)
    expect(metresToYards(91)).toBe(100)
    expect(convertLength(402, 'yards', 'metres')).toBe(368)
    expect(convertLength(368, 'metres', 'yards')).toBe(402)
  })

  it('only rounds when the units match', () => {
    expect(convertLength(100, 'yards', 'yards')).toBe(100)
    expect(convertLength(100.4, 'metres', 'metres')).toBe(100)
  })
})
