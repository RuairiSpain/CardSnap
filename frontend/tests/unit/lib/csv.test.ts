import { describe, expect, it } from 'vitest'
import { GOLFER_IMPORT_HEADER, MAX_IMPORT_BYTES, parseCsv, previewGolferImport } from '@/lib/csv'

const HEADER = GOLFER_IMPORT_HEADER.join(',')

describe('parseCsv', () => {
  it('parses simple rows with LF and CRLF line ends', () => {
    expect(parseCsv('a,b\n1,2')).toEqual([
      ['a', 'b'],
      ['1', '2']
    ])
    expect(parseCsv('a,b\r\n1,2\r\n')).toEqual([
      ['a', 'b'],
      ['1', '2']
    ])
  })

  it('handles quotes, escaped quotes and commas inside quotes', () => {
    expect(parseCsv('"Smith, John","He said ""hi"""')).toEqual([['Smith, John', 'He said "hi"']])
  })

  it('strips a BOM, keeps empty fields and drops blank lines', () => {
    expect(parseCsv('\uFEFFa,,c\n\n')).toEqual([['a', '', 'c']])
    expect(parseCsv('a\r\rb')).toEqual([['a'], ['b']])
    expect(parseCsv('')).toEqual([])
  })

  it('keeps a trailing empty field on the last line', () => {
    expect(parseCsv('a,')).toEqual([['a', '']])
  })
})

describe('previewGolferImport', () => {
  it('uses the API header and 2 MB limit', () => {
    expect(HEADER).toBe('display_name,first_name,last_name,membership_number,gender,handicap_index,email,aliases')
    expect(MAX_IMPORT_BYTES).toBe(2097152)
  })

  it('accepts the documented header and samples rows', () => {
    const text = `${HEADER}\nJohn Smith,John,Smith,1043,male,12.4,,J Smith|Johnny\nAna,,,,female,+1.2,,`
    const preview = previewGolferImport(text, 1)
    expect(preview.headerOk).toBe(true)
    expect(preview.rowCount).toBe(2)
    expect(preview.sample).toHaveLength(1)
    expect(preview.sample[0]?.aliases).toBe('J Smith|Johnny')
  })

  it('reports missing and unknown columns', () => {
    const preview = previewGolferImport('display_name,nickname\nJohn,J')
    expect(preview.headerOk).toBe(false)
    expect(preview.missing).toContain('email')
    expect(preview.unknown).toEqual(['nickname'])
    expect(preview.sample[0]).toEqual({ display_name: 'John', nickname: 'J' })
  })

  it('fills short rows with empty strings and handles empty files', () => {
    expect(previewGolferImport(`${HEADER}\nJohn`).sample[0]?.email).toBe('')
    const empty = previewGolferImport('')
    expect(empty.rowCount).toBe(0)
    expect(empty.missing).toHaveLength(8)
  })
})
