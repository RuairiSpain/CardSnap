// Validates the locale files without dependencies:
//  1. every locale parses as JSON,
//  2. every locale has exactly the key set of en.json,
//  3. plural messages ("a | b") have the same number of forms as en,
//  4. every static i18n key referenced in src/ exists in en.json,
//  5. no message contains "@" (vue-i18n linked-message syntax) by accident.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { flatten, usedKeys } from './i18n-keys.mjs'

const LOCALES = ['en', 'es', 'fr', 'de', 'it', 'pt', 'nl', 'sv']
const root = fileURLToPath(new URL('..', import.meta.url))
const problems = []

const flat = {}
for (const locale of LOCALES) {
  try {
    flat[locale] = flatten(JSON.parse(readFileSync(`${root}/src/i18n/locales/${locale}.json`, 'utf8')))
  } catch (error) {
    problems.push(`${locale}.json does not parse: ${error.message}`)
  }
}

const en = flat.en ?? {}
const enKeys = Object.keys(en).sort()
for (const locale of LOCALES.slice(1)) {
  const messages = flat[locale]
  if (!messages) {
    continue
  }
  const keys = new Set(Object.keys(messages))
  const missing = enKeys.filter((k) => !keys.has(k))
  const extra = [...keys].filter((k) => !(k in en))
  if (missing.length) problems.push(`${locale}: missing ${missing.length} keys: ${missing.join(', ')}`)
  if (extra.length) problems.push(`${locale}: extra ${extra.length} keys: ${extra.join(', ')}`)
  for (const key of enKeys) {
    const a = String(en[key]).split('|').length
    const b = String(messages[key] ?? '').split('|').length
    if (key in messages && a !== b) problems.push(`${locale}: ${key} has ${b} plural forms, en has ${a}`)
  }
}

for (const locale of LOCALES) {
  for (const [key, value] of Object.entries(flat[locale] ?? {})) {
    if (typeof value !== 'string' || value.trim() === '') problems.push(`${locale}: ${key} is empty or not a string`)
    if (String(value).includes('@')) problems.push(`${locale}: ${key} contains "@"`)
  }
}

const { statics } = usedKeys(`${root}/src`)
const unknown = statics.filter((k) => !(k in en))
if (unknown.length) problems.push(`keys used in src/ but missing from en.json: ${unknown.join(', ')}`)

if (problems.length) {
  console.error(problems.join('\n'))
  process.exit(1)
}
console.log(`OK: ${LOCALES.length} locales, ${enKeys.length} keys each, ${statics.length} static keys referenced in src/`)
