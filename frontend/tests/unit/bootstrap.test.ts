import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { registerSW } from 'virtual:pwa-register'
import { ApiError, configureClient } from '@/api/client'
import * as client from '@/api/client'
import * as auth from '@/auth'
import { bootstrap } from '@/bootstrap'
import type { RuntimeConfig } from '@/config'
import * as routerModule from '@/router'
import { fakeAuth, makeRouter } from '../helpers'

vi.mock('@/App.vue', () => ({ default: { name: 'AppStub', render: () => null } }))
vi.mock('vue-konva', () => ({ default: { install: vi.fn() } }))

const CONFIG = {
  apiBaseUrl: 'https://api.test',
  authMode: 'dev',
  entra: { clientId: '', authority: '', knownAuthorities: [], apiScope: '' },
  appInsightsConnectionString: '',
  environment: 'test'
} as unknown as RuntimeConfig

type ClientOptions = Parameters<typeof configureClient>[0]

describe('bootstrap', () => {
  beforeEach(() => {
    document.body.innerHTML = '<div id="app"></div>'
  })
  afterEach(() => {
    document.body.innerHTML = ''
  })

  it('renders a fatal message when the runtime config cannot be loaded', async () => {
    const app = await bootstrap({ load: () => Promise.reject(new Error('404')) })
    expect(app).toBeNull()
    expect(document.querySelector('#app .fatal')?.getAttribute('role')).toBe('alert')
    expect(await bootstrap({ mount: '#missing', load: () => Promise.reject(new Error('404')) })).toBeNull()
    const fetchMock = vi.fn(async () => ({ ok: false }))
    vi.stubGlobal('fetch', fetchMock)
    expect(await bootstrap()).toBeNull()
    expect(fetchMock).toHaveBeenCalledWith('/config.json', { cache: 'no-store' })
    vi.unstubAllGlobals()
  })

  it('wires auth, the API client and the router, then mounts', async () => {
    const provider = fakeAuth({ isAuthenticated: vi.fn(() => false), consumeRedirectPath: vi.fn(() => '/sign-in') })
    const create = vi.spyOn(auth, 'createAuthProvider').mockReturnValue(provider)
    const configure = vi.spyOn(client, 'configureClient')
    const router = makeRouter()
    const app = await bootstrap({ load: async () => CONFIG, router: () => router })
    expect(app).not.toBeNull()
    expect(create).toHaveBeenCalledWith(CONFIG)
    expect(router.currentRoute.value.name).toBe('sign-in')
    expect(registerSW).toHaveBeenCalledWith({ immediate: true })
    expect(document.documentElement.lang).toBe('en')

    const options = configure.mock.calls.at(-1)?.[0] as ClientOptions
    expect(options.baseUrl).toBe('https://api.test')
    await expect(options.getAuthHeaders()).resolves.toEqual({ 'X-Dev-User': 'ana' })
    expect(options.getClubId()).toBeNull()

    const pinia = app!.config.globalProperties.$pinia
    options.onError?.(new ApiError({ code: 'trial_limit_reached', status: 402, details: { plan_code: 'trial' }, requestId: 'r' }))
    expect((pinia.state.value.ui as { upgrade: unknown }).upgrade).not.toBeNull()

    options.onError?.(new ApiError({ code: 'unauthenticated', status: 401, details: {}, requestId: null }))
    await vi.waitFor(() => expect(router.currentRoute.value.name).toBe('sign-in'))
    expect(router.currentRoute.value.query.redirect).toBeUndefined()

    await router.push('/c/club-1/dashboard')
    options.onError?.(new ApiError({ code: 'unauthenticated', status: 401, details: {}, requestId: null }))
    await vi.waitFor(() => expect(router.currentRoute.value.name).toBe('sign-in'))
    expect(router.currentRoute.value.query.redirect).toBe('/c/club-1/dashboard')
    expect((pinia.state.value.auth as { authenticated: boolean }).authenticated).toBe(false)

    options.onError?.(new ApiError({ code: 'validation_error', status: 422, details: {}, requestId: null }))
    app!.unmount()
  })

  it('ignores external redirect paths and uses the default router factory', async () => {
    vi.spyOn(auth, 'createAuthProvider').mockReturnValue(fakeAuth({ isAuthenticated: vi.fn(() => false), consumeRedirectPath: vi.fn(() => 'https://evil.test') }))
    const router = makeRouter()
    const factory = vi.spyOn(routerModule, 'createAppRouter').mockReturnValue(router)
    const replace = vi.spyOn(router, 'replace')
    const app = await bootstrap({ load: async () => CONFIG })
    expect(factory).toHaveBeenCalled()
    expect(replace).not.toHaveBeenCalled()
    app!.unmount()

    vi.spyOn(auth, 'createAuthProvider').mockReturnValue(fakeAuth({ isAuthenticated: vi.fn(() => false) }))
    factory.mockReturnValue(makeRouter())
    const app2 = await bootstrap({ load: async () => CONFIG })
    expect(app2).not.toBeNull()
    app2!.unmount()
  })
})
