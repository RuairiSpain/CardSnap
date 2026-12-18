// NFR-9: every locale must have exactly the keys of en.json (and matching plural forms).
import { describe, expect, it } from 'vitest'

const LOCALES = ['en', 'es', 'fr', 'de', 'it', 'pt', 'nl', 'sv']
const catalogues = import.meta.glob<Record<string, unknown>>('../../../src/i18n/locales/*.json', {
  eager: true,
  import: 'default'
})

function flatten(obj: Record<string, unknown>, prefix = '', out: Record<string, string> = {}): Record<string, string> {
  for (const [key, value] of Object.entries(obj)) {
    const path = prefix ? `${prefix}.${key}` : key
    if (value !== null && typeof value === 'object') {
      flatten(value as Record<string, unknown>, path, out)
    } else {
      out[path] = String(value)
    }
  }
  return out
}

function load(locale: string): Record<string, string> {
  const catalogue = catalogues[`../../../src/i18n/locales/${locale}.json`]
  if (!catalogue) {
    throw new Error(`Missing locale: ${locale}`)
  }
  return flatten(catalogue)
}

describe('locale files', () => {
  const en = load('en')
  const enKeys = Object.keys(en).sort()

  it('has a substantial English catalogue', () => {
    expect(enKeys.length).toBeGreaterThan(500)
  })

  for (const locale of LOCALES.slice(1)) {
    it(`${locale} has identical keys to en`, () => {
      expect(Object.keys(load(locale)).sort()).toEqual(enKeys)
    })

    it(`${locale} keeps the plural forms and has no empty or linked (@) messages`, () => {
      const messages = load(locale)
      for (const key of enKeys) {
        expect(`${key}:${(messages[key] ?? '').split('|').length}`).toBe(`${key}:${(en[key] as string).split('|').length}`)
        expect((messages[key] ?? '').trim().length > 0).toBe(true)
        expect((messages[key] ?? '').includes('@')).toBe(false)
      }
    })
  }

  it('keeps the product-owner trial wording free of hard-coded numbers', () => {
    for (const locale of LOCALES) {
      const messages = load(locale)
      expect(messages['signIn.trialOffer']).toContain('{cards}')
      expect(messages['signIn.trialOffer']).toContain('{duration}')
      expect(messages['billing.trialSummary']).toContain('{cards}')
    }
  })
})
