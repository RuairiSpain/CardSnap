import { describe, expect, it } from 'vitest'
import { uuid } from '@/lib/uuid'

describe('uuid', () => {
  it('uses crypto.randomUUID when available', () => {
    expect(uuid({ randomUUID: () => 'fixed', getRandomValues: (a) => a })).toBe('fixed')
    expect(uuid()).toMatch(/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/)
  })

  it('falls back to getRandomValues with version and variant bits', () => {
    const zeros = uuid({ getRandomValues: <T extends ArrayBufferView | null>(a: T) => a })
    expect(zeros).toBe('00000000-0000-4000-8000-000000000000')
  })
})
