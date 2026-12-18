/** Dashboard regions (mirror of backend app/domain/regions.py; the server does the country mapping). */

export const REGIONS = [
  'uk_ireland',
  'europe',
  'north_america',
  'latin_america',
  'asia_pacific',
  'middle_east_africa',
  'other'
] as const
export type Region = (typeof REGIONS)[number]

export function isRegion(value: unknown): value is Region {
  return typeof value === 'string' && (REGIONS as readonly string[]).includes(value)
}

/** ISO 3166-1 alpha-2, upper case; anything else is rejected before a request is made. */
export function normalizeCountry(value: unknown): string | null {
  if (typeof value !== 'string') {
    return null
  }
  const code = value.trim().toUpperCase()
  return /^[A-Z]{2}$/.test(code) ? code : null
}

/** Localised country name via Intl.DisplayNames, falling back to the code. */
export function countryName(code: string, locale: string): string {
  try {
    return new Intl.DisplayNames([locale], { type: 'region', fallback: 'none' }).of(code) ?? code
  } catch {
    return code
  }
}
