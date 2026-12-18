import { createI18n } from 'vue-i18n'
import type { Locale } from '../api/types'
import de from './locales/de.json'
import en from './locales/en.json'
import es from './locales/es.json'
import fr from './locales/fr.json'
import it from './locales/it.json'
import nl from './locales/nl.json'
import pt from './locales/pt.json'
import sv from './locales/sv.json'
import { pluralIndex } from './plural'

export const SUPPORTED_LOCALES: Locale[] = ['en', 'es', 'fr', 'de', 'it', 'pt', 'nl', 'sv']
export const LOCALE_STORAGE_KEY = 'cardsnap.locale'

export type MessageSchema = typeof en

export const messages: Record<Locale, MessageSchema> = { en, es, fr, de, it, pt, nl, sv }

export function isSupportedLocale(value: unknown): value is Locale {
  return typeof value === 'string' && (SUPPORTED_LOCALES as string[]).includes(value)
}

/** Stored choice first, then the browser languages (by primary subtag), then English. */
export function detectLocale(stored: string | null, languages: readonly string[]): Locale {
  if (isSupportedLocale(stored)) {
    return stored
  }
  for (const language of languages) {
    const primary = language.toLowerCase().split('-')[0]
    if (isSupportedLocale(primary)) {
      return primary
    }
  }
  return 'en'
}

function storedLocale(): string | null {
  try {
    return localStorage.getItem(LOCALE_STORAGE_KEY)
  } catch {
    return null
  }
}

const pluralRules = Object.fromEntries(
  SUPPORTED_LOCALES.map((locale) => [
    locale,
    (choice: number, choicesLength: number) => pluralIndex(locale, choice, choicesLength)
  ])
)

export const i18n = createI18n({
  legacy: false,
  locale: detectLocale(storedLocale(), navigator.languages),
  fallbackLocale: 'en',
  messages,
  pluralRules,
  missingWarn: false,
  fallbackWarn: false
})

export function currentLocale(): Locale {
  return i18n.global.locale.value as Locale
}

/** Switch the UI language and persist the choice (it overrides the club default). */
export function setLocale(locale: Locale): void {
  i18n.global.locale.value = locale
  try {
    localStorage.setItem(LOCALE_STORAGE_KEY, locale)
  } catch {
    // storage may be unavailable (private mode); the in-memory choice still applies
  }
  document.documentElement.lang = locale
}

export function hasStoredLocale(): boolean {
  return isSupportedLocale(storedLocale())
}
