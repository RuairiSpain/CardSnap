import { describe, expect, it, vi } from 'vitest'
import { debounce } from '@/lib/debounce'

describe('debounce', () => {
  it('runs once with the last arguments after the delay', () => {
    vi.useFakeTimers()
    const fn = vi.fn()
    const d = debounce(fn, 400)
    d.call(1)
    d.call(2)
    expect(d.pending).toBe(true)
    vi.advanceTimersByTime(399)
    expect(fn).not.toHaveBeenCalled()
    vi.advanceTimersByTime(1)
    expect(fn).toHaveBeenCalledTimes(1)
    expect(fn).toHaveBeenCalledWith(2)
    expect(d.pending).toBe(false)
    vi.useRealTimers()
  })

  it('flushes immediately and ignores flush when idle', () => {
    vi.useFakeTimers()
    const fn = vi.fn()
    const d = debounce(fn, 1000)
    d.flush()
    expect(fn).not.toHaveBeenCalled()
    d.call('a')
    d.flush()
    expect(fn).toHaveBeenCalledWith('a')
    vi.advanceTimersByTime(2000)
    expect(fn).toHaveBeenCalledTimes(1)
    vi.useRealTimers()
  })

  it('cancels a pending call', () => {
    vi.useFakeTimers()
    const fn = vi.fn()
    const d = debounce(fn, 100)
    d.cancel()
    d.call()
    d.cancel()
    vi.advanceTimersByTime(200)
    expect(fn).not.toHaveBeenCalled()
    expect(d.pending).toBe(false)
    vi.useRealTimers()
  })
})
