import { describe, expect, it } from 'vitest'
import { pluralIndex } from '@/i18n/plural'

describe('pluralIndex', () => {
  it('handles three-form messages (zero | one | other)', () => {
    expect(pluralIndex('en', 0, 3)).toBe(0)
    expect(pluralIndex('en', 1, 3)).toBe(1)
    expect(pluralIndex('en', 5, 3)).toBe(2)
  })

  it('handles two-form messages with CLDR rules', () => {
    expect(pluralIndex('en', 1, 2)).toBe(0)
    expect(pluralIndex('en', 2, 2)).toBe(1)
    expect(pluralIndex('en', 0, 2)).toBe(1)
    expect(pluralIndex('fr', 0, 2)).toBe(0)
    expect(pluralIndex('en', -1, 2)).toBe(0)
  })

  it('returns the only form for single-form messages', () => {
    expect(pluralIndex('en', 7, 1)).toBe(0)
  })
})
