import { isAllowedExternalUrl } from './safeRedirect'

/** Full-page navigation to an external URL (Stripe Checkout / Customer Portal), allow-listed (ADR-0025). */
export function redirectTo(url: string): void {
  const origin = typeof window.location.origin === 'string' ? window.location.origin : null
  if (!isAllowedExternalUrl(url, origin)) {
    throw new Error('unsafe_redirect')
  }
  window.location.assign(url)
}
