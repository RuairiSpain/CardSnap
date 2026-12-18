import type { RuntimeConfig } from '../config'
import { createDevAuth } from './devAuth'
import { createMsalAuth } from './msal'
import type { AuthProvider } from './types'

export type { AuthAccount, AuthProvider, LoginOptions } from './types'

let provider: AuthProvider | null = null

export function createAuthProvider(config: RuntimeConfig): AuthProvider {
  return config.authMode === 'entra' ? createMsalAuth(config) : createDevAuth()
}

export function setAuthProvider(next: AuthProvider | null): void {
  provider = next
}

export function getAuthProvider(): AuthProvider {
  if (!provider) {
    throw new Error('auth_not_initialised')
  }
  return provider
}
