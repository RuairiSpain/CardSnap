import { describe, expect, it } from 'vitest'
import { HI_MAX, HI_MIN, formatHandicap, isValidHandicap, parseHandicap } from '@/lib/handicap'

describe('handicap', () => {
  it('uses the spec range', () => {
    expect(HI_MIN).toBe(-10)
    expect(HI_MAX).toBe(54)
  })

  it('shows plus handicaps as +x.x', () => {
    expect(formatHandicap(12.4)).toBe('12.4')
    expect(formatHandicap(-2.3)).toBe('+2.3')
    expect(formatHandicap(12, 'de')).toBe('12,0')
    expect(formatHandicap(0)).toBe('0.0')
  })

  it('shows a dash when unknown', () => {
    expect(formatHandicap(null)).toBe('–')
    expect(formatHandicap(undefined)).toBe('–')
    expect(formatHandicap(Number.NaN)).toBe('–')
  })

  it('parses user input', () => {
    expect(parseHandicap('12.4')).toBe(12.4)
    expect(parseHandicap(' 12,4 ')).toBe(12.4)
    expect(parseHandicap('+2.3')).toBe(-2.3)
    expect(parseHandicap('54')).toBe(54)
  })

  it('rejects blank, malformed and out-of-range input', () => {
    expect(parseHandicap('')).toBeNull()
    expect(parseHandicap('abc')).toBeNull()
    expect(parseHandicap('-2')).toBeNull()
    expect(parseHandicap('12.45')).toBeNull()
    expect(parseHandicap('60')).toBeNull()
    expect(parseHandicap('+11')).toBeNull()
  })

  it('validates the range', () => {
    expect(isValidHandicap(-10)).toBe(true)
    expect(isValidHandicap(54.1)).toBe(false)
    expect(isValidHandicap(Number.NaN)).toBe(false)
  })
})
