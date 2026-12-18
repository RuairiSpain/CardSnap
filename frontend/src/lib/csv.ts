/** Minimal RFC 4180 CSV parsing used to preview golfer imports before upload (API §7). */

export const GOLFER_IMPORT_HEADER = [
  'display_name',
  'first_name',
  'last_name',
  'membership_number',
  'gender',
  'handicap_index',
  'email',
  'aliases'
]

export const MAX_IMPORT_BYTES = 2 * 1024 * 1024

export function parseCsv(text: string): string[][] {
  const input = text.charCodeAt(0) === 0xfeff ? text.slice(1) : text
  const rows: string[][] = []
  let row: string[] = []
  let field = ''
  let quoted = false
  let i = 0
  while (i < input.length) {
    const ch = input[i] as string
    if (quoted) {
      if (ch === '"') {
        if (input[i + 1] === '"') {
          field += '"'
          i += 2
          continue
        }
        quoted = false
      } else {
        field += ch
      }
      i++
      continue
    }
    if (ch === '"') {
      quoted = true
    } else if (ch === ',') {
      row.push(field)
      field = ''
    } else if (ch === '\n' || ch === '\r') {
      row.push(field)
      rows.push(row)
      row = []
      field = ''
      if (ch === '\r' && input[i + 1] === '\n') {
        i++
      }
    } else {
      field += ch
    }
    i++
  }
  if (field !== '' || row.length > 0) {
    row.push(field)
    rows.push(row)
  }
  return rows.filter((r) => !(r.length === 1 && r[0] === ''))
}

export interface ImportPreview {
  headerOk: boolean
  missing: string[]
  unknown: string[]
  rowCount: number
  sample: Record<string, string>[]
}

export function previewGolferImport(text: string, sampleSize = 5): ImportPreview {
  const rows = parseCsv(text)
  const header = (rows[0] ?? []).map((h) => h.trim().toLowerCase())
  const missing = GOLFER_IMPORT_HEADER.filter((h) => !header.includes(h))
  const unknown = header.filter((h) => !GOLFER_IMPORT_HEADER.includes(h))
  const body = rows.slice(1)
  const sample = body.slice(0, sampleSize).map((r) => {
    const record: Record<string, string> = {}
    header.forEach((h, i) => {
      record[h] = r[i] ?? ''
    })
    return record
  })
  return {
    headerOk: missing.length === 0 && unknown.length === 0,
    missing,
    unknown,
    rowCount: body.length,
    sample
  }
}
