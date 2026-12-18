import { describe, expect, it } from 'vitest'
import {
  PROMPT_INTERVAL_DAYS,
  PROMPT_MIN_APPROVED_SCANS,
  promptKey,
  readLastPrompted,
  rememberPrompted,
  shouldPrompt,
  type KeyValueStore
} from '@/lib/feedbackPrompt'

const NOW = new Date('2026-06-01T10:00:00Z')
const daysAgo = (n: number): string => new Date(NOW.getTime() - n * 86_400_000).toISOString()

function memory(): KeyValueStore & { data: Record<string, string> } {
  const data: Record<string, string> = {}
  return { data, getItem: (k) => data[k] ?? null, setItem: (k, v) => void (data[k] = v) }
}

describe('feedback prompt rule', () => {
  it('waits for the 20th approved scan', () => {
    expect(PROMPT_MIN_APPROVED_SCANS).toBe(20)
    const base = { lastSubmittedAt: null, lastPromptedAt: null, now: NOW }
    expect(shouldPrompt({ ...base, approvedScans: 19 })).toBe(false)
    expect(shouldPrompt({ ...base, approvedScans: 20 })).toBe(true)
  })

  it('stays quiet for 60 days after a submission or a prompt', () => {
    expect(PROMPT_INTERVAL_DAYS).toBe(60)
    const base = { approvedScans: 50, now: NOW }
    expect(shouldPrompt({ ...base, lastSubmittedAt: daysAgo(59), lastPromptedAt: null })).toBe(false)
    expect(shouldPrompt({ ...base, lastSubmittedAt: daysAgo(60), lastPromptedAt: null })).toBe(true)
    expect(shouldPrompt({ ...base, lastSubmittedAt: null, lastPromptedAt: daysAgo(10) })).toBe(false)
    expect(shouldPrompt({ ...base, lastSubmittedAt: 'garbage', lastPromptedAt: daysAgo(61) })).toBe(true)
  })

  it('stores the last prompt per user and survives broken storage', () => {
    const store = memory()
    expect(promptKey('u1')).toBe('cardsnap.feedbackPrompt.u1')
    expect(readLastPrompted(store, 'u1')).toBeNull()
    rememberPrompted(store, 'u1', NOW)
    expect(readLastPrompted(store, 'u1')).toBe(NOW.toISOString())
    expect(readLastPrompted(null, 'u1')).toBeNull()
    rememberPrompted(null, 'u1', NOW)
    const broken: KeyValueStore = {
      getItem: () => {
        throw new Error('denied')
      },
      setItem: () => {
        throw new Error('quota')
      }
    }
    expect(readLastPrompted(broken, 'u1')).toBeNull()
    expect(() => rememberPrompted(broken, 'u1', NOW)).not.toThrow()
  })
})
