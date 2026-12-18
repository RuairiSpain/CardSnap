import { describe, expect, it } from 'vitest'
import { DEV_USER_KEY, createDevAuth } from '@/auth/devAuth'

describe('dev auth', () => {
  it('starts signed out and sends no headers', async () => {
    const auth = createDevAuth()
    await auth.init()
    expect(auth.mode).toBe('dev')
    expect(auth.isAuthenticated()).toBe(false)
    expect(auth.account()).toBeNull()
    expect(await auth.getAuthHeaders()).toEqual({})
  })

  it('signs in with an email and persists the session', async () => {
    const auth = createDevAuth()
    await auth.login({ email: ' owner.demo ', redirectPath: '/clubs' })
    expect(auth.isAuthenticated()).toBe(true)
    expect(auth.account()).toEqual({ email: 'owner.demo', name: null })
    expect(await auth.getAuthHeaders()).toEqual({ 'X-Dev-User': 'owner.demo' })
    expect(auth.consumeRedirectPath()).toBe('/clubs')
    expect(auth.consumeRedirectPath()).toBeNull()
    const restored = createDevAuth()
    await restored.init()
    expect(restored.isAuthenticated()).toBe(true)
  })

  it('never keeps an external redirect path', async () => {
    const auth = createDevAuth()
    await auth.login({ email: 'a@b.c', redirectPath: 'https://evil.example/' })
    expect(auth.consumeRedirectPath()).toBeNull()
  })

  it('adds the platform-admin header', async () => {
    const auth = createDevAuth()
    await auth.login({ email: 'ops', platformAdmin: true })
    expect(await auth.getAuthHeaders()).toEqual({ 'X-Dev-User': 'ops', 'X-Dev-Platform-Admin': 'true' })
    expect(auth.consumeRedirectPath()).toBeNull()
  })

  it('requires an email', async () => {
    await expect(createDevAuth().login()).rejects.toThrow('email_required')
  })

  it('signs out and clears storage', async () => {
    const auth = createDevAuth()
    await auth.login({ email: 'a' })
    await auth.logout()
    expect(auth.isAuthenticated()).toBe(false)
    expect(localStorage.getItem(DEV_USER_KEY)).toBeNull()
  })

  it('ignores corrupt or incomplete stored sessions', async () => {
    localStorage.setItem(DEV_USER_KEY, '{oops')
    const corrupt = createDevAuth()
    await corrupt.init()
    expect(corrupt.isAuthenticated()).toBe(false)
    localStorage.setItem(DEV_USER_KEY, JSON.stringify({ email: '' }))
    const empty = createDevAuth()
    await empty.init()
    expect(empty.isAuthenticated()).toBe(false)
  })
})
