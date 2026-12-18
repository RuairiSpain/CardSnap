import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { meApi } from '@/api/endpoints/me'
import { setAuthProvider } from '@/auth'
import { currentLocale, setLocale } from '@/i18n'
import { useAuthStore } from '@/stores/auth'
import { makeMe } from '../../fixtures'
import { fakeAuth } from '../../helpers'

beforeEach(() => setActivePinia(createPinia()))

describe('auth store', () => {
  it('initialises a signed-in session and loads the profile', async () => {
    setAuthProvider(fakeAuth())
    vi.spyOn(meApi, 'get').mockResolvedValue(makeMe())
    const auth = useAuthStore()
    await auth.init()
    expect(auth.ready).toBe(true)
    expect(auth.authenticated).toBe(true)
    expect(auth.me?.display_name).toBe('Ana López')
    expect(auth.mode).toBe('dev')
  })

  it('applies the profile locale unless the user picked one on this device', async () => {
    setAuthProvider(fakeAuth())
    localStorage.clear()
    vi.spyOn(meApi, 'get').mockResolvedValue(makeMe({ locale: 'sv' }))
    const auth = useAuthStore()
    await auth.loadMe()
    expect(currentLocale()).toBe('sv')
    setLocale('en')
    await auth.loadMe()
    expect(currentLocale()).toBe('en')
  })

  it('records profile load errors and stays ready', async () => {
    setAuthProvider(fakeAuth())
    vi.spyOn(meApi, 'get').mockRejectedValue(new Error('network_error'))
    const auth = useAuthStore()
    await auth.init()
    expect(auth.ready).toBe(true)
    expect(auth.loadError).toBeInstanceOf(Error)
  })

  it('stays signed out when the provider has no session', async () => {
    setAuthProvider(fakeAuth({ isAuthenticated: vi.fn(() => false) }))
    const get = vi.spyOn(meApi, 'get')
    const auth = useAuthStore()
    await auth.init()
    expect(auth.authenticated).toBe(false)
    expect(get).not.toHaveBeenCalled()
  })

  it('logs in and loads the profile, or waits for the redirect', async () => {
    const provider = fakeAuth()
    setAuthProvider(provider)
    vi.spyOn(meApi, 'get').mockResolvedValue(makeMe())
    const auth = useAuthStore()
    await auth.login({ email: 'ana' })
    expect(provider.login).toHaveBeenCalledWith({ email: 'ana' })
    expect(auth.me).not.toBeNull()
    setAuthProvider(fakeAuth({ isAuthenticated: vi.fn(() => false) }))
    auth.me = null
    await auth.login()
    expect(auth.me).toBeNull()
  })

  it('logs out and handles 401s', async () => {
    const provider = fakeAuth()
    setAuthProvider(provider)
    const auth = useAuthStore()
    auth.authenticated = true
    auth.me = makeMe()
    await auth.logout()
    expect(provider.logout).toHaveBeenCalled()
    expect(auth.me).toBeNull()
    auth.authenticated = true
    auth.handleUnauthenticated()
    expect(auth.authenticated).toBe(false)
  })

  it('updates the profile', async () => {
    setAuthProvider(fakeAuth())
    vi.spyOn(meApi, 'update').mockResolvedValue(makeMe({ display_name: 'Ana L.' }))
    const auth = useAuthStore()
    await auth.updateProfile({ display_name: 'Ana L.' })
    expect(auth.me?.display_name).toBe('Ana L.')
  })

  it('resolves roles, with platform admins acting as owner', () => {
    setAuthProvider(fakeAuth({ consumeRedirectPath: vi.fn(() => '/x') }))
    const auth = useAuthStore()
    expect(auth.roleIn('club-1')).toBeNull()
    auth.me = makeMe()
    expect(auth.roleIn('club-1')).toBe('owner')
    expect(auth.roleIn('other')).toBeNull()
    auth.me = makeMe({ is_platform_admin: true })
    expect(auth.isPlatformAdmin).toBe(true)
    expect(auth.roleIn('other')).toBe('owner')
    expect(auth.consumeRedirectPath()).toBe('/x')
  })
})
