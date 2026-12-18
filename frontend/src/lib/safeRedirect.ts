/**
 * Open-redirect protection (docs/SECURITY.md, ADR-0025). Pure functions, no DOM.
 *
 * - In-app redirects (`?redirect=`, MSAL `state`) must be same-origin *paths*: a single leading "/", no scheme, no
 *   protocol-relative "//host" or "/\host", no control characters or backslashes, bounded length.
 * - Full-page navigations to other origins are limited to an explicit allow-list (Stripe Checkout / Customer Portal).
 */

export const MAX_REDIRECT_LENGTH = 2048
export const EXTERNAL_REDIRECT_HOSTS: readonly string[] = ['checkout.stripe.com', 'billing.stripe.com']

// eslint-disable-next-line no-control-regex
const CONTROL = /[\u0000-\u001f\u007f\\]/

function decodeSafely(value: string): string | null {
  try {
    return decodeURIComponent(value)
  } catch {
    return null
  }
}

/** Returns `value` when it is a safe in-app path, otherwise `fallback`. */
export function sanitizeRedirectPath(value: unknown, fallback = '/'): string {
  if (typeof value !== 'string' || value.length === 0 || value.length > MAX_REDIRECT_LENGTH) {
    return fallback
  }
  const decoded = decodeSafely(value)
  if (decoded === null) {
    return fallback
  }
  for (const candidate of [value, decoded]) {
    if (!candidate.startsWith('/') || candidate.startsWith('//') || CONTROL.test(candidate)) {
      return fallback
    }
  }
  // Resolve against a dummy origin: anything that escapes it (e.g. "/\t/evil.com" variants) is refused.
  const base = 'https://app.invalid'
  let resolved: URL
  try {
    resolved = new URL(value, base)
  } catch {
    return fallback
  }
  if (resolved.origin !== base) {
    return fallback
  }
  return `${resolved.pathname}${resolved.search}${resolved.hash}`
}

/** True for https URLs on an allow-listed host, or for URLs on the app's own origin. */
export function isAllowedExternalUrl(
  value: string,
  ownOrigin: string | null,
  allowedHosts: readonly string[] = EXTERNAL_REDIRECT_HOSTS
): boolean {
  let url: URL
  try {
    url = new URL(value)
  } catch {
    return false
  }
  if (url.username || url.password) {
    return false
  }
  if (ownOrigin && url.origin === ownOrigin) {
    return true
  }
  return url.protocol === 'https:' && allowedHosts.includes(url.hostname)
}
