// Shared helpers: collect i18n keys used in src/ and flatten locale JSON. Plain Node, no dependencies.
import { readdirSync, readFileSync, statSync } from 'node:fs'
import { join } from 'node:path'

export function walk(dir, exts = ['.ts', '.vue']) {
  const out = []
  for (const name of readdirSync(dir)) {
    const path = join(dir, name)
    if (statSync(path).isDirectory()) {
      out.push(...walk(path, exts))
    } else if (exts.some((e) => name.endsWith(e))) {
      out.push(path)
    }
  }
  return out
}

export function flatten(obj, prefix = '', out = {}) {
  for (const [key, value] of Object.entries(obj)) {
    const path = prefix ? `${prefix}.${key}` : key
    if (value !== null && typeof value === 'object' && !Array.isArray(value)) {
      flatten(value, path, out)
    } else {
      out[path] = value
    }
  }
  return out
}

const STATIC_PATTERNS = [
  /\bt\(\s*'([A-Za-z0-9_.]+)'/g,
  /\bte\(\s*'([A-Za-z0-9_.]+)'/g,
  /\bnotify\(\s*'([A-Za-z0-9_.]+)'/g,
  /\bsuccess:\s*'([A-Za-z0-9_.]+)'/g,
  /\bglobal\.t\(\s*'([A-Za-z0-9_.]+)'/g
]
const DYNAMIC_PATTERN = /\bt\(\s*`([A-Za-z0-9_.]+)\.\$\{/g

export function usedKeys(srcDir) {
  const statics = new Set()
  const dynamics = new Set()
  for (const file of walk(srcDir)) {
    const text = readFileSync(file, 'utf8')
    for (const re of STATIC_PATTERNS) {
      for (const m of text.matchAll(re)) {
        statics.add(m[1])
      }
    }
    for (const m of text.matchAll(DYNAMIC_PATTERN)) {
      dynamics.add(m[1])
    }
  }
  return { statics: [...statics].sort(), dynamics: [...dynamics].sort() }
}
