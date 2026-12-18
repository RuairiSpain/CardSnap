/** Dev auth (ADR-0006): sends X-Dev-User / X-Dev-Platform-Admin. Only works against APP_ENV local/ci. */
import { sanitizeRedirectPath } from '../lib/safeRedirect'
import type { AuthAccount, AuthProvider, LoginOptions } from './types'

export const DEV_USER_KEY = 'cardsnap.devUser'
export const REDIRECT_KEY = 'cardsnap.redirect'

interface DevUser {
  email: string
  platformAdmin: boolean
}

function readUser(storage: Storage): DevUser | null {
  const raw = storage.getItem(DEV_USER_KEY)
  if (!raw) {
    return null
  }
  try {
    const parsed = JSON.parse(raw) as Partial<DevUser>
    return typeof parsed.email === 'string' && parsed.email
      ? { email: parsed.email, platformAdmin: parsed.platformAdmin === true }
      : null
  } catch {
    return null
  }
}

export function createDevAuth(storage: Storage = localStorage): AuthProvider {
  let user: DevUser | null = null
  let redirectPath: string | null = null
  return {
    mode: 'dev',
    async init() {
      user = readUser(storage)
    },
    isAuthenticated() {
      return user !== null
    },
    account(): AuthAccount | null {
      return user ? { email: user.email, name: null } : null
    },
    async login(options: LoginOptions = {}) {
      const email = (options.email ?? '').trim()
      if (!email) {
        throw new Error('email_required')
      }
      user = { email, platformAdmin: options.platformAdmin === true }
      storage.setItem(DEV_USER_KEY, JSON.stringify(user))
      redirectPath = sanitizeRedirectPath(options.redirectPath, '') || null
    },
    async logout() {
      user = null
      storage.removeItem(DEV_USER_KEY)
    },
    async getAuthHeaders() {
      if (!user) {
        return {}
      }
      const headers: Record<string, string> = { 'X-Dev-User': user.email }
      if (user.platformAdmin) {
        headers['X-Dev-Platform-Admin'] = 'true'
      }
      return headers
    },
    consumeRedirectPath() {
      const path = redirectPath
      redirectPath = null
      return path
    }
  }
}
