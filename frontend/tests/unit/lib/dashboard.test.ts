import { describe, expect, it } from 'vitest'
import {
  breadcrumbs,
  csatTone,
  csvField,
  csvFilename,
  delta,
  granularityFor,
  isoDate,
  npsTone,
  presetRange,
  RANGE_PRESETS,
  sortRows,
  toCsv,
  validRange
} from '@/lib/dashboard'

const TODAY = new Date('2026-05-15T09:00:00Z')

describe('dashboard ranges', () => {
  it('computes inclusive preset ranges ending today', () => {
    expect(RANGE_PRESETS).toEqual(['7d', '30d', '90d', '12m', 'ytd'])
    expect(isoDate(TODAY)).toBe('2026-05-15')
    expect(presetRange('7d', TODAY)).toEqual({ from: '2026-05-09', to: '2026-05-15' })
    expect(presetRange('30d', TODAY)).toEqual({ from: '2026-04-16', to: '2026-05-15' })
    expect(presetRange('90d', TODAY)).toEqual({ from: '2026-02-15', to: '2026-05-15' })
    expect(presetRange('12m', TODAY)).toEqual({ from: '2025-05-16', to: '2026-05-15' })
    expect(presetRange('ytd', TODAY)).toEqual({ from: '2026-01-01', to: '2026-05-15' })
  })

  it('picks a bucket size and validates custom ranges', () => {
    expect(granularityFor({ from: '2026-05-01', to: '2026-05-31' })).toBe('day')
    expect(granularityFor({ from: '2026-01-01', to: '2026-05-31' })).toBe('week')
    expect(granularityFor({ from: '2025-01-01', to: '2026-05-31' })).toBe('month')
    expect(validRange({ from: '2026-05-01', to: '2026-05-02' })).toBe(true)
    expect(validRange({ from: '2026-05-03', to: '2026-05-02' })).toBe(false)
    expect(validRange({ from: '2026-5-1', to: '2026-05-02' })).toBe(false)
    expect(validRange({ to: '2026-05-02' })).toBe(false)
    expect(validRange({ from: '2024-05-15', to: '2026-05-15' })).toBe(true) // 731 days
    expect(validRange({ from: '2024-05-14', to: '2026-05-15' })).toBe(false)
    expect(validRange({ from: '2026-02-30', to: '2026-13-01' })).toBe(false)
  })
})

describe('breadcrumbs', () => {
  it('builds Global → Region → Country → Club with the last crumb unlinked', () => {
    expect(breadcrumbs({})).toEqual([{ level: 'global', labelKey: 'platform.global', to: null }])
    const crumbs = breadcrumbs({ region: 'europe', country: 'es', clubId: 'c1', clubName: 'Real Club' }, (c) => `name:${c}`)
    expect(crumbs.map((c) => c.level)).toEqual(['global', 'region', 'country', 'club'])
    expect(crumbs[1]).toEqual({ level: 'region', labelKey: 'regions.europe', to: { name: 'platform-region', params: { region: 'europe' } } })
    expect(crumbs[2]?.label).toBe('name:ES')
    expect(crumbs[2]?.to).toEqual({ name: 'platform-country', params: { country: 'ES' } })
    expect(crumbs[3]).toEqual({ level: 'club', label: 'Real Club', to: null })
    expect(breadcrumbs({ country: 'pt' })[1]?.label).toBe('PT')
    expect(breadcrumbs({ region: 'atlantis', clubId: 'c2' }).map((c) => c.label ?? c.labelKey)).toEqual(['platform.global', 'c2'])
  })
})

describe('tones, deltas and sorting', () => {
  it('colours NPS and CSAT', () => {
    expect([npsTone(null), npsTone(undefined), npsTone(50), npsTone(0), npsTone(-5)]).toEqual(['none', 'none', 'good', 'warn', 'bad'])
    expect([csatTone(null), csatTone(4.2), csatTone(3), csatTone(2.9)]).toEqual(['none', 'good', 'warn', 'bad'])
  })

  it('computes deltas only with a baseline', () => {
    expect(delta(10, null)).toBeNull()
    expect(delta(10, undefined)).toBeNull()
    expect(delta(10, 0)).toBeNull()
    expect(delta(15, 10)).toBe(0.5)
  })

  it('sorts stably with nulls last', () => {
    const rows = [
      { k: 'b', v: 2 as number | null },
      { k: 'a', v: null },
      { k: 'c', v: 2 },
      { k: 'd', v: 1 }
    ]
    expect(sortRows(rows, 'v', 'desc').map((r) => r.k)).toEqual(['b', 'c', 'd', 'a'])
    expect(sortRows(rows, 'v', 'asc').map((r) => r.k)).toEqual(['d', 'b', 'c', 'a'])
    expect(sortRows(rows, 'k', 'asc').map((r) => r.k)).toEqual(['a', 'b', 'c', 'd'])
    const accents = [{ k: 'e\u0301', i: 1 }, { k: '\u00e9', i: 2 }]
    expect(sortRows(accents, 'k', 'desc').map((r) => r.i)).toEqual([1, 2])
    const nullFirst = [{ k: null as string | null }, { k: 'x' }, { k: 'x' }]
    expect(sortRows(nullFirst, 'k', 'asc').map((r) => r.k)).toEqual(['x', 'x', null])
  })
})

describe('CSV export', () => {
  it('quotes fields and defuses spreadsheet formulas', () => {
    expect(csvField(null)).toBe('')
    expect(csvField(undefined)).toBe('')
    expect(csvField(3)).toBe('3')
    expect(csvField(-3)).toBe('-3')
    expect(csvField(true)).toBe('true')
    expect(csvField('a,b')).toBe('"a,b"')
    expect(csvField('say "hi"')).toBe('"say ""hi"""')
    expect(csvField('=HYPERLINK("x")')).toBe(`"'=HYPERLINK(""x"")"`)
    expect(csvField('+1')).toBe("'+1")
    expect(csvField('@cmd')).toBe("'@cmd")
  })

  it('renders a BOM, header and CRLF rows', () => {
    expect(toCsv(['a', 'b'], [[1, 'x'], [null, 'y\nz']])).toBe('\ufeffa,b\r\n1,x\r\n,"y\nz"\r\n')
  })

  it('builds safe file names', () => {
    expect(csvFilename(['CardSnap', 'Real Club Sevilla', null, 'Ñandú'])).toBe('cardsnap-real-club-sevilla-nandu.csv')
    expect(csvFilename([undefined, '!!!'])).toBe('export.csv')
  })
})
