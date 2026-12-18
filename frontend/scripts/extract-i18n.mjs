// Prints the i18n keys referenced in src/ (developer helper).
import { usedKeys } from './i18n-keys.mjs'

const { statics, dynamics } = usedKeys(new URL('../src', import.meta.url).pathname)
console.log(`STATIC (${statics.length})`)
console.log(statics.join('\n'))
console.log(`\nDYNAMIC PREFIXES (${dynamics.length})`)
console.log(dynamics.join('\n'))
