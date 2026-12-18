// Runs the dependency-free unit tests (pure src/lib modules + i18n plural rules) under plain Node.
// Usage: npm run test:lib-node
import { readdirSync } from 'node:fs'
import { fileURLToPath, pathToFileURL } from 'node:url'
import { runAll } from './vitest-shim.mjs'

const root = fileURLToPath(new URL('../../tests/unit/', import.meta.url))
// DOM-dependent lib modules (image, idb, download, navigation) are covered by Vitest + happy-dom only.
const DOM_ONLY = new Set(['image.test.ts', 'idb.test.ts', 'download.test.ts', 'navigation.test.ts'])
const files = [
  ...readdirSync(`${root}lib`)
    .filter((f) => f.endsWith('.test.ts') && !DOM_ONLY.has(f))
    .map((f) => `${root}lib/${f}`),
  `${root}i18n/plural.test.ts`,
  `${root}i18n/locales.test.ts`
]

for (const file of files) {
  await import(pathToFileURL(file).href)
}
const { passed, failures, total } = await runAll()
for (const f of failures) {
  console.error(`✗ ${f.name}\n  ${f.error?.stack ?? f.error}`)
}
console.log(`${files.length} files, ${total} tests: ${passed} passed, ${failures.length} failed`)
process.exit(failures.length ? 1 : 0)
