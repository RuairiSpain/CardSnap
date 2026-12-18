/** Locale-aware formatting via Intl. Every function takes the locale explicitly so it stays pure. */
import type { Currency } from '../api/types'

const MINOR_UNIT_DIGITS: Record<Currency, number> = { EUR: 2, GBP: 2, USD: 2 }

export function formatNumber(value: number | null | undefined, locale: string, maximumFractionDigits = 0): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return '–'
  }
  return new Intl.NumberFormat(locale, { maximumFractionDigits }).format(value)
}

export function formatDecimal1(value: number | null | undefined, locale: string): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return '–'
  }
  return new Intl.NumberFormat(locale, { minimumFractionDigits: 1, maximumFractionDigits: 1 }).format(value)
}

export function formatPercent(ratio: number | null | undefined, locale: string, digits = 1): string {
  if (ratio === null || ratio === undefined || Number.isNaN(ratio)) {
    return '–'
  }
  return new Intl.NumberFormat(locale, {
    style: 'percent',
    minimumFractionDigits: digits,
    maximumFractionDigits: digits
  }).format(ratio)
}

/** Money is integer minor units plus currency (API §0.3). */
export function formatMoney(minor: number, currency: Currency, locale: string): string {
  const digits = MINOR_UNIT_DIGITS[currency]
  const value = minor / 10 ** digits
  const whole = Number.isInteger(value)
  return new Intl.NumberFormat(locale, {
    style: 'currency',
    currency,
    minimumFractionDigits: whole ? 0 : digits,
    maximumFractionDigits: digits
  }).format(value)
}

function parseIsoDate(iso: string): Date | null {
  const dateOnly = /^\d{4}-\d{2}-\d{2}$/.test(iso)
  const date = new Date(dateOnly ? `${iso}T00:00:00Z` : iso)
  return Number.isNaN(date.getTime()) ? null : date
}

/** Dates (`YYYY-MM-DD`) are shown in UTC so a calendar date never shifts by time zone. */
export function formatDate(iso: string | null | undefined, locale: string): string {
  if (!iso) {
    return '–'
  }
  const date = parseIsoDate(iso)
  if (!date) {
    return iso
  }
  return new Intl.DateTimeFormat(locale, { dateStyle: 'medium', timeZone: 'UTC' }).format(date)
}

export function formatDateTime(iso: string | null | undefined, locale: string, timeZone?: string): string {
  if (!iso) {
    return '–'
  }
  const date = parseIsoDate(iso)
  if (!date) {
    return iso
  }
  return new Intl.DateTimeFormat(locale, { dateStyle: 'medium', timeStyle: 'short', timeZone }).format(date)
}

/** "2026-05" → "May 2026". Returns null for non-month periods such as "trial". */
export function formatPeriod(period: string, locale: string): string | null {
  const match = /^(\d{4})-(\d{2})$/.exec(period)
  if (!match) {
    return null
  }
  const date = new Date(Date.UTC(Number(match[1]), Number(match[2]) - 1, 1))
  return new Intl.DateTimeFormat(locale, { month: 'long', year: 'numeric', timeZone: 'UTC' }).format(date)
}

/** Today's calendar date in a time zone as `YYYY-MM-DD`. */
export function todayIso(timeZone?: string, now: Date = new Date()): string {
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit'
  }).formatToParts(now)
  const get = (type: string): string => parts.find((p) => p.type === type)?.value ?? ''
  return `${get('year')}-${get('month')}-${get('day')}`
}

export interface DurationParts {
  unit: 'month' | 'day'
  count: number
}
