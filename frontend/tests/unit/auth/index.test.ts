import { describe, expect, it, vi } from 'vitest'
import { createAuthProvider, getAuthProvider, setAuthProvider } from '@/auth'
import type { RuntimeConfig } from '@/config'

vi.mock('@/auth/msal', () => ({ createMsalAuth: vi.fn(() => ({ mode: 'entra' })) }))

const BASE: RuntimeConfig = {
  apiBaseUrl: 'x',
  authMode: 'dev',
  entraClientId: '',
  entraAuthority: '',
  entraKnownAuthority: '',
  entraApiScope: '',
  appInsightsConnectionString: '',
  environment: 'local'
}

describe('auth provider selection', () => {
  it('chooses dev or entra by authMode', () => {
    expect(createAuthProvider(BASE).mode).toBe('dev')
    expect(createAuthProvider({ ...BASE, authMode: 'entra' }).mode).toBe('entra')
  })

  it('stores the active provider', () => {
    setAuthProvider(null)
    expect(() => getAuthProvider()).toThrow('auth_not_initialised')
    const provider = createAuthProvider(BASE)
    setAuthProvider(provider)
    expect(getAuthProvider()).toBe(provider)
  })
})
