import { describe, expect, it, vi } from 'vitest'
import { downloadBlob } from '@/lib/download'
import { redirectTo } from '@/lib/navigation'

describe('downloadBlob', () => {
  it('clicks a temporary link and revokes the URL later', () => {
    vi.useFakeTimers()
    vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:file')
    const revoke = vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => undefined)
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => undefined)
    downloadBlob(new Blob(['a']), 'results.csv')
    expect(click).toHaveBeenCalled()
    expect(document.querySelector('a[download]')).toBeNull()
    vi.advanceTimersByTime(1000)
    expect(revoke).toHaveBeenCalledWith('blob:file')
    vi.useRealTimers()
  })
})

describe('redirectTo', () => {
  it('assigns the window location', () => {
    const assign = vi.fn()
    const original = window.location
    Object.defineProperty(window, 'location', { value: { assign }, configurable: true })
    redirectTo('https://checkout.stripe.com/x')
    expect(assign).toHaveBeenCalledWith('https://checkout.stripe.com/x')
    Object.defineProperty(window, 'location', { value: original, configurable: true })
  })

  it('refuses non-allow-listed destinations (open redirect)', () => {
    const assign = vi.fn()
    const original = window.location
    Object.defineProperty(window, 'location', { value: { assign, origin: 'https://app.test' }, configurable: true })
    expect(() => redirectTo('https://evil.example/phish')).toThrow('unsafe_redirect')
    redirectTo('https://app.test/c/1/billing')
    expect(assign).toHaveBeenCalledTimes(1)
    Object.defineProperty(window, 'location', { value: original, configurable: true })
  })
})
