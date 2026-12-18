import { describe, expect, it } from 'vitest'
import {
  EXTERNAL_REDIRECT_HOSTS,
  MAX_REDIRECT_LENGTH,
  isAllowedExternalUrl,
  sanitizeRedirectPath
} from '@/lib/safeRedirect'

describe('sanitizeRedirectPath', () => {
  it('keeps same-origin paths with query and hash', () => {
    expect(sanitizeRedirectPath('/c/club-1/scans?status=review#top')).toBe('/c/club-1/scans?status=review#top')
    expect(sanitizeRedirectPath('/')).toBe('/')
    expect(sanitizeRedirectPath('/a/../b')).toBe('/b')
  })

  it('refuses open-redirect tricks', () => {
    const attacks = [
      'https://evil.example/',
      'http://evil.example',
      '//evil.example/x',
      '/\\evil.example',
      '\\\\evil.example',
      '/%2F/evil.example',
      '/%5Cevil.example',
      'javascript:alert(1)',
      ' /c/x',
      '/c/\nx',
      '/c/%0Ax',
      'c/relative',
      '%E0%A4%A',
      '',
      'x'.repeat(MAX_REDIRECT_LENGTH + 1)
    ]
    for (const attack of attacks) {
      expect(sanitizeRedirectPath(attack)).toBe('/')
    }
    expect(sanitizeRedirectPath(null, '/clubs')).toBe('/clubs')
    expect(sanitizeRedirectPath(42)).toBe('/')
  })
})

describe('isAllowedExternalUrl', () => {
  it('allows Stripe over https and the own origin', () => {
    expect(EXTERNAL_REDIRECT_HOSTS).toContain('checkout.stripe.com')
    expect(isAllowedExternalUrl('https://checkout.stripe.com/c/pay/cs_1', null)).toBe(true)
    expect(isAllowedExternalUrl('https://billing.stripe.com/p/session/x', 'https://app.test')).toBe(true)
    expect(isAllowedExternalUrl('https://app.test/c/1/billing?ok=1', 'https://app.test')).toBe(true)
    expect(isAllowedExternalUrl('http://localhost:5173/x', 'http://localhost:5173')).toBe(true)
  })

  it('refuses everything else', () => {
    expect(isAllowedExternalUrl('http://checkout.stripe.com/x', null)).toBe(false)
    expect(isAllowedExternalUrl('https://checkout.stripe.com.evil.example/x', null)).toBe(false)
    expect(isAllowedExternalUrl('https://user:pw@checkout.stripe.com/x', null)).toBe(false)
    expect(isAllowedExternalUrl('https://evil.example/', 'https://app.test')).toBe(false)
    expect(isAllowedExternalUrl('javascript:alert(1)', 'https://app.test')).toBe(false)
    expect(isAllowedExternalUrl('not a url', 'https://app.test')).toBe(false)
    expect(isAllowedExternalUrl('https://other.test/', 'https://app.test', ['other.test'])).toBe(true)
  })
})
