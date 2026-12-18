// Minimal Vitest-compatible API (describe/it/expect/vi) for running pure lib tests under plain Node.
import { isDeepStrictEqual, inspect } from 'node:util'

const suites = []
let prefix = []
const beforeEachHooks = []

export function describe(name, fn) {
  prefix.push(name)
  beforeEachHooks.push([])
  fn()
  beforeEachHooks.pop()
  prefix.pop()
}

export function it(name, fn) {
  const hooks = beforeEachHooks.flat()
  suites.push({ name: [...prefix, name].join(' › '), fn, hooks })
}
export const test = it

export function beforeEach(fn) {
  beforeEachHooks[beforeEachHooks.length - 1]?.push(fn)
}
export function afterEach() {}

export async function runAll() {
  let passed = 0
  const failures = []
  for (const t of suites) {
    try {
      for (const h of t.hooks) await h()
      await t.fn()
      passed++
    } catch (error) {
      failures.push({ name: t.name, error })
    } finally {
      vi.useRealTimers()
    }
  }
  return { passed, failures, total: suites.length }
}

function fail(message) {
  throw new Error(message)
}

function fmt(v) {
  return inspect(v, { depth: 6, breakLength: 120 })
}

function matchesSubset(actual, expected) {
  if (expected === null || typeof expected !== 'object') return isDeepStrictEqual(actual, expected)
  if (actual === null || typeof actual !== 'object') return false
  return Object.keys(expected).every((k) => matchesSubset(actual[k], expected[k]))
}

function makeMatchers(actual, negate) {
  const check = (pass, message) => {
    if (pass === negate) fail(negate ? `Expected NOT: ${message}` : message)
  }
  return {
    toBe: (e) => check(Object.is(actual, e), `expected ${fmt(actual)} to be ${fmt(e)}`),
    toEqual: (e) => check(isDeepStrictEqual(normalize(actual), normalize(e)), `expected ${fmt(actual)} to equal ${fmt(e)}`),
    toStrictEqual: (e) => check(isDeepStrictEqual(actual, e), `expected ${fmt(actual)} to strictly equal ${fmt(e)}`),
    toMatchObject: (e) => check(matchesSubset(actual, e), `expected ${fmt(actual)} to match ${fmt(e)}`),
    toBeCloseTo: (e, digits = 2) =>
      check(Math.abs(actual - e) < 10 ** -digits / 2, `expected ${actual} to be close to ${e}`),
    toBeNull: () => check(actual === null, `expected ${fmt(actual)} to be null`),
    toBeUndefined: () => check(actual === undefined, `expected ${fmt(actual)} to be undefined`),
    toBeDefined: () => check(actual !== undefined, `expected value to be defined`),
    toBeTruthy: () => check(Boolean(actual), `expected ${fmt(actual)} to be truthy`),
    toBeFalsy: () => check(!actual, `expected ${fmt(actual)} to be falsy`),
    toContain: (e) => check(actual.includes(e), `expected ${fmt(actual)} to contain ${fmt(e)}`),
    toHaveLength: (n) => check(actual.length === n, `expected length ${actual.length} to be ${n}`),
    toBeGreaterThan: (n) => check(actual > n, `expected ${actual} > ${n}`),
    toBeGreaterThanOrEqual: (n) => check(actual >= n, `expected ${actual} >= ${n}`),
    toBeLessThan: (n) => check(actual < n, `expected ${actual} < ${n}`),
    toBeLessThanOrEqual: (n) => check(actual <= n, `expected ${actual} <= ${n}`),
    toMatch: (re) => check(typeof re === 'string' ? actual.includes(re) : re.test(actual), `expected ${fmt(actual)} to match ${re}`),
    toBeInstanceOf: (C) => check(actual instanceof C, `expected instance of ${C.name}`),
    toThrow: (expected) => {
      let threw = false
      let error
      try {
        actual()
      } catch (e) {
        threw = true
        error = e
      }
      const ok =
        threw &&
        (expected === undefined ||
          (typeof expected === 'string' && String(error?.message).includes(expected)) ||
          (expected instanceof RegExp && expected.test(String(error?.message))) ||
          (typeof expected === 'function' && error instanceof expected))
      check(ok, `expected function to throw ${expected ?? ''} (got ${threw ? error : 'no throw'})`)
    },
    toHaveBeenCalled: () => check(actual.mock.calls.length > 0, 'expected mock to have been called'),
    toHaveBeenCalledTimes: (n) => check(actual.mock.calls.length === n, `expected ${actual.mock.calls.length} calls to be ${n}`),
    toHaveBeenCalledWith: (...args) =>
      check(actual.mock.calls.some((c) => isDeepStrictEqual(c, args)), `expected call with ${fmt(args)}; got ${fmt(actual.mock.calls)}`)
  }
}

function normalize(v) {
  if (ArrayBuffer.isView(v) && !(v instanceof DataView)) return Array.from(v)
  return v
}

export function expect(actual) {
  const matchers = makeMatchers(actual, false)
  matchers.not = makeMatchers(actual, true)
  matchers.rejects = {
    toThrow: async (expected) => {
      try {
        await actual
      } catch (e) {
        if (expected === undefined || String(e?.message).includes(expected) || (typeof expected === 'function' && e instanceof expected)) return
        fail(`rejected with unexpected error ${e}`)
      }
      fail('expected promise to reject')
    }
  }
  matchers.resolves = {
    toEqual: async (e) => makeMatchers(await actual, false).toEqual(e),
    toBe: async (e) => makeMatchers(await actual, false).toBe(e)
  }
  return matchers
}

const realSetTimeout = globalThis.setTimeout
const realClearTimeout = globalThis.clearTimeout
let fake = null

export const vi = {
  fn(impl) {
    let implementation = impl
    const mock = { calls: [], results: [] }
    const f = (...args) => {
      mock.calls.push(args)
      const r = implementation ? implementation(...args) : undefined
      mock.results.push(r)
      return r
    }
    f.mock = mock
    f.mockImplementation = (i) => ((implementation = i), f)
    f.mockReturnValue = (v) => ((implementation = () => v), f)
    f.mockResolvedValue = (v) => ((implementation = () => Promise.resolve(v)), f)
    f.mockRejectedValue = (v) => ((implementation = () => Promise.reject(v)), f)
    return f
  },
  useFakeTimers() {
    fake = { now: 0, nextId: 1, timers: new Map() }
    globalThis.setTimeout = (fn, ms = 0) => {
      const id = fake.nextId++
      fake.timers.set(id, { fn, at: fake.now + ms })
      return id
    }
    globalThis.clearTimeout = (id) => fake?.timers.delete(id)
    return vi
  },
  advanceTimersByTime(ms) {
    const end = fake.now + ms
    for (;;) {
      const due = [...fake.timers.entries()].filter(([, t]) => t.at <= end).sort((a, b) => a[1].at - b[1].at)[0]
      if (!due) break
      fake.timers.delete(due[0])
      fake.now = due[1].at
      due[1].fn()
    }
    fake.now = end
  },
  useRealTimers() {
    globalThis.setTimeout = realSetTimeout
    globalThis.clearTimeout = realClearTimeout
    fake = null
    return vi
  }
}
