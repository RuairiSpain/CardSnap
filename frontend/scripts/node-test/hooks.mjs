// Node module-resolution hooks so the pure src/lib tests can run with `node --experimental-strip-types`
// and no node_modules: "vitest" → local shim, extensionless relative/"@/" imports → .ts files.
import { existsSync } from 'node:fs'
import { fileURLToPath, pathToFileURL } from 'node:url'

const shim = new URL('./vitest-shim.mjs', import.meta.url).href
const srcDir = fileURLToPath(new URL('../../src/', import.meta.url))

function withTs(path) {
  if (/\.(ts|mjs|js|json)$/.test(path) && existsSync(path)) {
    return path
  }
  for (const candidate of [`${path}.ts`, `${path}/index.ts`]) {
    if (existsSync(candidate)) {
      return candidate
    }
  }
  return null
}

export async function resolve(specifier, context, nextResolve) {
  if (specifier === 'vitest') {
    return { url: shim, shortCircuit: true }
  }
  if (specifier.startsWith('@/')) {
    const found = withTs(srcDir + specifier.slice(2))
    if (found) return { url: pathToFileURL(found).href, shortCircuit: true }
  }
  if ((specifier.startsWith('./') || specifier.startsWith('../')) && context.parentURL?.startsWith('file:')) {
    const base = fileURLToPath(new URL(specifier, context.parentURL))
    const found = withTs(base)
    if (found) return { url: pathToFileURL(found).href, shortCircuit: true }
  }
  return nextResolve(specifier, context)
}
