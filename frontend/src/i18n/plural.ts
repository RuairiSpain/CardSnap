/**
 * Plural choice index for vue-i18n messages written as "zero | one | other" (3 forms) or "one | other" (2 forms),
 * using CLDR rules from Intl.PluralRules (e.g. French treats 0 as singular).
 */
export function pluralIndex(locale: string, choice: number, choicesLength: number): number {
  const category = new Intl.PluralRules(locale).select(Math.abs(choice))
  if (choicesLength >= 3) {
    if (choice === 0) {
      return 0
    }
    return category === 'one' ? 1 : 2
  }
  if (choicesLength === 2) {
    return category === 'one' ? 0 : 1
  }
  return 0
}
