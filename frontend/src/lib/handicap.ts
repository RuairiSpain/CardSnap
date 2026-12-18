/** Handicap index display and parsing. A plus handicap is stored negative (API §0.3). */

export const HI_MIN = -10
export const HI_MAX = 54

export function formatHandicap(hi: number | null | undefined, locale = 'en'): string {
  if (hi === null || hi === undefined || Number.isNaN(hi)) {
    return '–'
  }
  const fmt = new Intl.NumberFormat(locale, { minimumFractionDigits: 1, maximumFractionDigits: 1 })
  if (hi < 0) {
    return `+${fmt.format(-hi)}`
  }
  return fmt.format(hi)
}

/** Parse user input such as "12.4", "12,4", "+2.3" (→ −2.3). Returns null for blank or invalid input. */
export function parseHandicap(input: string): number | null {
  const trimmed = input.trim().replace(',', '.')
  if (trimmed === '') {
    return null
  }
  const match = /^(\+?)(\d{1,2})(\.\d)?$/.exec(trimmed)
  if (!match) {
    return null
  }
  const magnitude = Number(`${match[2]}${match[3] ?? ''}`)
  const value = match[1] === '+' ? -magnitude : magnitude
  return isValidHandicap(value) ? Math.round(value * 10) / 10 : null
}

export function isValidHandicap(value: number): boolean {
  return Number.isFinite(value) && value >= HI_MIN && value <= HI_MAX
}
