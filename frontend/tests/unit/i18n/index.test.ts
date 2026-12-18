import { describe, expect, it, vi } from 'vitest'
import {
  LOCALE_STORAGE_KEY,
  SUPPORTED_LOCALES,
  currentLocale,
  detectLocale,
  hasStoredLocale,
  i18n,
  isSupportedLocale,
  messages,
  setLocale
} from '@/i18n'

describe('i18n', () => {
  it('supports the eight spec locales', () => {
    expect(SUPPORTED_LOCALES).toEqual(['en', 'es', 'fr', 'de', 'it', 'pt', 'nl', 'sv'])
    expect(Object.keys(messages).sort()).toEqual([...SUPPORTED_LOCALES].sort())
    expect(isSupportedLocale('sv')).toBe(true)
    expect(isSupportedLocale('xx')).toBe(false)
    expect(isSupportedLocale(3)).toBe(false)
  })

  it('detects the locale from storage, then the browser, then English', () => {
    expect(detectLocale('fr', ['de-DE'])).toBe('fr')
    expect(detectLocale(null, ['ja-JP', 'pt-BR'])).toBe('pt')
    expect(detectLocale('xx', ['ja'])).toBe('en')
  })

  it('switches and persists the language', () => {
    setLocale('de')
    expect(currentLocale()).toBe('de')
    expect(localStorage.getItem(LOCALE_STORAGE_KEY)).toBe('de')
    expect(document.documentElement.lang).toBe('de')
    expect(hasStoredLocale()).toBe(true)
    expect(i18n.global.t('nav.golfers')).toBe('Golfer')
  })

  it('keeps working when storage is unavailable', () => {
    const set = vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw new Error('denied')
    })
    const get = vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
      throw new Error('denied')
    })
    setLocale('es')
    expect(currentLocale()).toBe('es')
    expect(hasStoredLocale()).toBe(false)
    set.mockRestore()
    get.mockRestore()
  })

  it('applies CLDR plural rules', () => {
    setLocale('en')
    expect(i18n.global.t('scans.attempts', 1)).toBe('1 attempt')
    expect(i18n.global.t('scans.attempts', 3)).toBe('3 attempts')
    setLocale('fr')
    expect(i18n.global.t('scans.attempts', 0)).toBe('0 tentative')
  })
})
