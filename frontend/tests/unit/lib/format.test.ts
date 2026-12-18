import { describe, expect, it } from 'vitest'
import {
  formatDate,
  formatDateTime,
  formatDecimal1,
  formatMoney,
  formatNumber,
  formatPercent,
  formatPeriod,
  todayIso
} from '@/lib/format'

describe('format', () => {
  it('formats numbers per locale', () => {
    expect(formatNumber(1234.5, 'en', 1)).toBe('1,234.5')
    expect(formatNumber(1234.5, 'de', 1)).toBe('1.234,5')
    expect(formatNumber(1234.5, 'en')).toBe('1,235')
    expect(formatNumber(null, 'en')).toBe('–')
    expect(formatNumber(undefined, 'en')).toBe('–')
    expect(formatNumber(Number.NaN, 'en')).toBe('–')
  })

  it('formats one-decimal values', () => {
    expect(formatDecimal1(12, 'en')).toBe('12.0')
    expect(formatDecimal1(6.45, 'es')).toBe('6,5')
    expect(formatDecimal1(null, 'en')).toBe('–')
    expect(formatDecimal1(Number.NaN, 'en')).toBe('–')
  })

  it('formats percentages', () => {
    expect(formatPercent(0.992, 'en')).toBe('99.2%')
    expect(formatPercent(0.5, 'en', 0)).toBe('50%')
    expect(formatPercent(null, 'en')).toBe('–')
    expect(formatPercent(Number.NaN, 'en')).toBe('–')
  })

  it('formats money from minor units', () => {
    expect(formatMoney(6900, 'EUR', 'en')).toBe('€69')
    expect(formatMoney(5, 'EUR', 'en')).toBe('€0.05')
    expect(formatMoney(5900, 'GBP', 'en')).toBe('£59')
    expect(formatMoney(6900, 'EUR', 'de')).toMatch(/^69\s€$/)
  })

  it('formats dates in UTC so calendar dates never shift', () => {
    expect(formatDate('2026-05-01', 'en')).toBe('May 1, 2026')
    expect(formatDate('2026-05-01T23:30:00Z', 'en')).toBe('May 1, 2026')
    expect(formatDate('nope', 'en')).toBe('nope')
    expect(formatDate(null, 'en')).toBe('–')
    expect(formatDate('', 'en')).toBe('–')
  })

  it('formats date-times in a time zone', () => {
    const text = formatDateTime('2026-05-01T09:30:00Z', 'en', 'UTC')
    expect(text).toMatch(/May 1, 2026/)
    expect(text).toMatch(/9:30/)
    expect(formatDateTime('2026-05-01T09:30:00Z', 'en', 'Europe/Madrid')).toMatch(/11:30/)
    expect(formatDateTime('bad', 'en')).toBe('bad')
    expect(formatDateTime(undefined, 'en')).toBe('–')
  })

  it('formats usage periods', () => {
    expect(formatPeriod('2026-05', 'en')).toBe('May 2026')
    expect(formatPeriod('trial', 'en')).toBeNull()
  })

  it('computes today in a time zone', () => {
    const now = new Date('2026-05-01T23:30:00Z')
    expect(todayIso('UTC', now)).toBe('2026-05-01')
    expect(todayIso('Asia/Tokyo', now)).toBe('2026-05-02')
    expect(todayIso(undefined)).toMatch(/^\d{4}-\d{2}-\d{2}$/)
  })
})
