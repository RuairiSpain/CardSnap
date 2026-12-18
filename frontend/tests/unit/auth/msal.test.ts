import { InteractionRequiredAuthError, type AccountInfo } from '@azure/msal-browser'
import { describe, expect, it, vi } from 'vitest'
import { createMsalAuth, defaultMsalFactory, msalConfiguration } from '@/auth/msal'
import type { RuntimeConfig } from '@/config'

const CONFIG: RuntimeConfig = {
  apiBaseUrl: 'https://api.test',
  authMode: 'entra',
  entraClientId: 'client-id',
  entraAuthority: 'https://tenant.ciamlogin.com/tenant',
  entraKnownAuthority: 'tenant.ciamlogin.com',
  entraApiScope: 'api://api/access_as_user',
  appInsightsConnectionString: '',
  environment: 'test'
}

function account(overrides: Partial<AccountInfo> = {}): AccountInfo {
  return {
    homeAccountId: 'h',
    environment: 'e',
    tenantId: 't',
    username: 'user.name',
    localAccountId: 'l',
    name: 'Ana',
    idTokenClaims: {},
    ...overrides
  } as AccountInfo
}

function fakePca(options: { redirect?: unknown; active?: AccountInfo | null; all?: AccountInfo[] } = {}) {
  let active = options.active ?? null
  return {
    initialize: vi.fn(async () => undefined),
    handleRedirectPromise: vi.fn(async () => options.redirect ?? null),
    getActiveAccount: vi.fn(() => active),
    getAllAccounts: vi.fn(() => options.all ?? []),
    setActiveAccount: vi.fn((a: AccountInfo) => {
      active = a
    }),
    loginRedirect: vi.fn(async () => undefined),
    logoutRedirect: vi.fn(async () => undefined),
    acquireTokenSilent: vi.fn(async () => ({ accessToken: 'token-1' })),
    acquireTokenRedirect: vi.fn(async () => undefined)
  }
}

describe('msalConfiguration', () => {
  it('maps the runtime config', () => {
    const cfg = msalConfiguration(CONFIG, 'https://app.test')
    expect(cfg.auth.clientId).toBe('client-id')
    expect(cfg.auth.knownAuthorities).toEqual(['tenant.ciamlogin.com'])
    expect(cfg.auth.redirectUri).toBe('https://app.test')
    expect(cfg.auth.postLogoutRedirectUri).toBe('https://app.test/sign-in')
    expect(msalConfiguration({ ...CONFIG, entraKnownAuthority: '' }, 'x').auth.knownAuthorities).toEqual([])
  })

  it('keeps tokens out of localStorage (ADR-0025)', () => {
    const cfg = msalConfiguration(CONFIG, 'https://app.test')
    expect(cfg.cache).toEqual({ cacheLocation: 'sessionStorage' })
    expect(cfg.system?.allowRedirectInIframe).toBe(false)
  })

  it('builds a real PublicClientApplication by default', () => {
    expect(defaultMsalFactory(msalConfiguration(CONFIG, 'https://app.test'))).toBeTruthy()
  })
})

describe('createMsalAuth', () => {
  it('completes a redirect, restoring the requested path', async () => {
    const pca = fakePca({ redirect: { account: account(), state: '/c/club-1/scans' } })
    const auth = createMsalAuth(CONFIG, () => pca as never, 'https://app.test')
    await auth.init()
    expect(pca.setActiveAccount).toHaveBeenCalled()
    expect(auth.isAuthenticated()).toBe(true)
    expect(auth.consumeRedirectPath()).toBe('/c/club-1/scans')
    expect(auth.consumeRedirectPath()).toBeNull()
  })

  it('drops a tampered redirect state (open redirect)', async () => {
    for (const state of ['https://evil.example/', '//evil.example', '/\\evil.example']) {
      const auth = createMsalAuth(CONFIG, () => fakePca({ redirect: { account: account(), state } }) as never)
      await auth.init()
      expect(auth.consumeRedirectPath()).toBeNull()
    }
  })

  it('handles a redirect without state', async () => {
    const auth = createMsalAuth(CONFIG, () => fakePca({ redirect: { account: account(), state: '' } }) as never)
    await auth.init()
    expect(auth.consumeRedirectPath()).toBeNull()
  })

  it('restores a cached account, or stays signed out', async () => {
    const cached = fakePca({ all: [account()] })
    const auth = createMsalAuth(CONFIG, () => cached as never)
    await auth.init()
    expect(cached.setActiveAccount).toHaveBeenCalled()
    const none = createMsalAuth(CONFIG, () => fakePca() as never)
    await none.init()
    expect(none.isAuthenticated()).toBe(false)
    expect(none.account()).toBeNull()
    expect(await none.getAuthHeaders()).toEqual({})
  })

  it('reads the email from claims in order', () => {
    const withEmail = createMsalAuth(CONFIG, () => fakePca({ active: account({ idTokenClaims: { email: 'a.claim' } }) }) as never)
    expect(withEmail.account()).toEqual({ email: 'a.claim', name: 'Ana' })
    const withEmails = createMsalAuth(CONFIG, () => fakePca({ active: account({ idTokenClaims: { emails: ['b.claim'] } }) }) as never)
    expect(withEmails.account()?.email).toBe('b.claim')
    const fallback = createMsalAuth(CONFIG, () => fakePca({ active: account({ idTokenClaims: undefined, name: undefined }) }) as never)
    expect(fallback.account()).toEqual({ email: 'user.name', name: null })
  })

  it('logs in and out with redirects', async () => {
    const pca = fakePca({ active: account() })
    const auth = createMsalAuth(CONFIG, () => pca as never)
    await auth.login({ redirectPath: '/clubs' })
    expect(pca.loginRedirect).toHaveBeenCalledWith({ scopes: ['api://api/access_as_user'], state: '/clubs' })
    await auth.login()
    expect(pca.loginRedirect).toHaveBeenLastCalledWith({ scopes: ['api://api/access_as_user'], state: '' })
    await auth.login({ redirectPath: '//evil.example/x' })
    expect(pca.loginRedirect).toHaveBeenLastCalledWith({ scopes: ['api://api/access_as_user'], state: '' })
    await auth.logout()
    expect(pca.logoutRedirect).toHaveBeenCalled()
  })

  it('gets a bearer token silently', async () => {
    const auth = createMsalAuth(CONFIG, () => fakePca({ active: account() }) as never)
    expect(await auth.getAuthHeaders()).toEqual({ Authorization: 'Bearer token-1' })
  })

  it('falls back to an interactive redirect when required', async () => {
    const pca = fakePca({ active: account() })
    pca.acquireTokenSilent.mockRejectedValueOnce(new InteractionRequiredAuthError('interaction_required'))
    const auth = createMsalAuth(CONFIG, () => pca as never)
    await expect(auth.getAuthHeaders()).rejects.toMatchObject({ code: 'token_expired', status: 401 })
    expect(pca.acquireTokenRedirect).toHaveBeenCalled()
  })

  it('rethrows other token errors', async () => {
    const pca = fakePca({ active: account() })
    pca.acquireTokenSilent.mockRejectedValueOnce(new Error('boom'))
    await expect(createMsalAuth(CONFIG, () => pca as never).getAuthHeaders()).rejects.toThrow('boom')
  })

  it('uses window.location.origin by default', () => {
    const factory = vi.fn(() => fakePca() as never)
    createMsalAuth(CONFIG, factory)
    expect((factory.mock.calls[0] as unknown as [{ auth: { redirectUri: string } }])[0].auth.redirectUri).toBe(window.location.origin)
  })
})
