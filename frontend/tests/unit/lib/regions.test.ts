import { describe, expect, it } from 'vitest'
import { countryName, isRegion, normalizeCountry, REGIONS } from '@/lib/regions'

describe('regions', () => {
  it('lists the dashboard regions with "other" last', () => {
    expect(REGIONS).toHaveLength(7)
    expect(REGIONS[REGIONS.length - 1]).toBe('other')
    expect(isRegion('europe')).toBe(true)
    expect(isRegion('mars')).toBe(false)
    expect(isRegion(3)).toBe(false)
  })

  it('normalizes ISO country codes', () => {
    expect(normalizeCountry(' gb ')).toBe('GB')
    expect(normalizeCountry('GBR')).toBeNull()
    expect(normalizeCountry('1x')).toBeNull()
    expect(normalizeCountry(null)).toBeNull()
  })

  it('names countries in the UI locale, falling back to the code', () => {
    expect(countryName('ES', 'en')).toBe('Spain')
    expect(countryName('ES', 'de')).toBe('Spanien')
    expect(countryName('ES', '!!invalid!!')).toBe('ES')
    expect(countryName('AA', 'en')).toBe('AA')
  })
})
