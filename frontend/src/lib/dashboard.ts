/** Pure helpers for the platform owner dashboard: date ranges, breadcrumbs, tones, sorting and CSV export. */
import { isRegion, normalizeCountry, type Region } from './regions'

export type RangePreset = '7d' | '30d' | '90d' | '12m' | 'ytd'
export const RANGE_PRESETS: RangePreset[] = ['7d', '30d', '90d', '12m', 'ytd']
export type Granularity = 'day' | 'week' | 'month'

export interface DateRange {
  from: string
  to: string
}

export function isoDate(date: Date): string {
  return date.toISOString().slice(0, 10)
}

function addDays(date: Date, days: number): Date {
  return new Date(date.getTime() + days * 86_400_000)
}

/** Inclusive UTC ranges ending today; the API caps ranges at 731 days. */
export function presetRange(preset: RangePreset, today: Date): DateRange {
  const to = isoDate(today)
  switch (preset) {
    case '7d':
      return { from: isoDate(addDays(today, -6)), to }
    case '90d':
      return { from: isoDate(addDays(today, -89)), to }
    case '12m':
      return { from: isoDate(addDays(today, -364)), to }
    case 'ytd':
      return { from: `${to.slice(0, 4)}-01-01`, to }
    default:
      return { from: isoDate(addDays(today, -29)), to }
  }
}

/** Day buckets for short ranges, weeks up to ~6 months, months beyond. */
export function granularityFor(range: DateRange): Granularity {
  const days = (Date.parse(range.to) - Date.parse(range.from)) / 86_400_000 + 1
  if (days <= 45) {
    return 'day'
  }
  return days <= 190 ? 'week' : 'month'
}

/** Same limit as the API (platform_metrics.MAX_RANGE_DAYS), so an over-long custom range is refused locally. */
export const MAX_RANGE_DAYS = 731

export function validRange(range: Partial<DateRange>): range is DateRange {
  const re = /^\d{4}-\d{2}-\d{2}$/
  if (!range.from || !range.to || !re.test(range.from) || !re.test(range.to) || range.from > range.to) {
    return false
  }
  const days = (Date.parse(range.to) - Date.parse(range.from)) / 86_400_000 + 1
  return Number.isFinite(days) && days <= MAX_RANGE_DAYS
}

export type CrumbLevel = 'global' | 'region' | 'country' | 'club'

export interface Crumb {
  level: CrumbLevel
  /** i18n key for fixed levels; a literal label for countries and clubs. */
  labelKey?: string
  label?: string
  to: { name: string; params: Record<string, string> } | null
}

export interface DrillPosition {
  region?: string | null
  country?: string | null
  clubId?: string | null
  clubName?: string | null
}

/** Global → Region → Country → Club; the last crumb is the current page (no link). */
export function breadcrumbs(pos: DrillPosition, countryLabel: (code: string) => string = (c) => c): Crumb[] {
  const crumbs: Crumb[] = [{ level: 'global', labelKey: 'platform.global', to: { name: 'platform-dashboard', params: {} } }]
  const region: Region | null = isRegion(pos.region) ? pos.region : null
  const country = normalizeCountry(pos.country)
  if (region) {
    crumbs.push({ level: 'region', labelKey: `regions.${region}`, to: { name: 'platform-region', params: { region } } })
  }
  if (country) {
    crumbs.push({ level: 'country', label: countryLabel(country), to: { name: 'platform-country', params: { country } } })
  }
  if (pos.clubId) {
    crumbs.push({ level: 'club', label: pos.clubName ?? pos.clubId, to: { name: 'platform-club', params: { clubId: pos.clubId } } })
  }
  const last = crumbs[crumbs.length - 1] as Crumb
  last.to = null
  return crumbs
}

export type Tone = 'good' | 'warn' | 'bad' | 'none'

export function npsTone(nps: number | null | undefined): Tone {
  if (nps === null || nps === undefined) {
    return 'none'
  }
  return nps >= 30 ? 'good' : nps >= 0 ? 'warn' : 'bad'
}

export function csatTone(avg: number | null | undefined): Tone {
  if (avg === null || avg === undefined) {
    return 'none'
  }
  return avg >= 4 ? 'good' : avg >= 3 ? 'warn' : 'bad'
}

/** Percentage change between two values; null when there is no baseline. */
export function delta(current: number, previous: number | null | undefined): number | null {
  if (previous === null || previous === undefined || previous === 0) {
    return null
  }
  return (current - previous) / previous
}

export type SortDir = 'asc' | 'desc'

/** Stable sort by one column; nulls always last; strings compared locale-aware. */
export function sortRows<T extends object>(rows: T[], key: keyof T, dir: SortDir): T[] {
  const sign = dir === 'asc' ? 1 : -1
  return rows
    .map((row, index) => ({ row, index }))
    .sort((a, b) => {
      const x: unknown = a.row[key]
      const y: unknown = b.row[key]
      if (x === y) {
        return a.index - b.index
      }
      if (x === null || x === undefined) {
        return 1
      }
      if (y === null || y === undefined) {
        return -1
      }
      const cmp = typeof x === 'number' && typeof y === 'number' ? x - y : String(x).localeCompare(String(y))
      return cmp === 0 ? a.index - b.index : cmp * sign
    })
    .map((entry) => entry.row)
}

export type CsvValue = string | number | boolean | null | undefined

/** RFC 4180 field; cells that a spreadsheet would run as a formula are prefixed with an apostrophe. */
export function csvField(value: CsvValue): string {
  if (value === null || value === undefined) {
    return ''
  }
  let text = String(value)
  if (typeof value === 'string' && /^[=+\-@\t\r]/.test(text)) {
    text = `'${text}`
  }
  return /[",\r\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text
}

/** CSV with a UTF-8 BOM (Excel) and CRLF line endings, like the API's own exports. */
export function toCsv(header: string[], rows: CsvValue[][]): string {
  const lines = [header, ...rows].map((r) => r.map(csvField).join(','))
  return `\ufeff${lines.join('\r\n')}\r\n`
}

export function csvFilename(parts: (string | null | undefined)[]): string {
  const slug = parts
    .filter((p): p is string => !!p)
    .join('-')
    .toLowerCase()
    .normalize('NFKD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/[^a-z0-9-]+/g, '-')
    .replace(/-+/g, '-')
    .replace(/^-|-$/g, '')
  return `${slug || 'export'}.csv`
}
