import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { RouteLocationNormalized } from 'vue-router'
import { clubsApi } from '@/api/endpoints/me'
import { setAuthProvider } from '@/auth'
import { homeRoute, navigationGuard } from '@/router/guards'
import { createAppRouter } from '@/router'
import { useAuthStore } from '@/stores/auth'
import { useClubStore } from '@/stores/club'
import { useUiStore } from '@/stores/ui'
import { makeClub, makeMe } from '../../fixtures'
import { fakeAuth } from '../../helpers'

function route(partial: Partial<RouteLocationNormalized>): RouteLocationNormalized {
  return { fullPath: '/x', params: {}, meta: {}, name: undefined, ...partial } as RouteLocationNormalized
}

beforeEach(() => {
  setActivePinia(createPinia())
  setAuthProvider(fakeAuth())
})

function signIn(role: 'owner' | 'admin' | 'staff' = 'staff', platform = false) {
  const auth = useAuthStore()
  auth.authenticated = true
  auth.me = makeMe({ is_platform_admin: platform, memberships: [{ club_id: 'club-1', club_name: 'X', role }] })
}

describe('navigationGuard', () => {
  it('lets public routes through', async () => {
    expect(await navigationGuard(route({ meta: { public: true } }))).toBe(true)
  })

  it('sends signed-out users to sign-in with a redirect', async () => {
    expect(await navigationGuard(route({ fullPath: '/c/club-1/scans' }))).toEqual({
      name: 'sign-in',
      query: { redirect: '/c/club-1/scans' }
    })
    expect(await navigationGuard(route({ fullPath: '/' }))).toEqual({ name: 'sign-in', query: {} })
  })

  it('resolves the home route', async () => {
    signIn()
    expect(await navigationGuard(route({ name: 'home' }))).toEqual({ name: 'dashboard', params: { clubId: 'club-1' } })
  })

  it('protects the platform admin page', async () => {
    signIn()
    expect(await navigationGuard(route({ meta: { platform: true } }))).toEqual({ name: 'clubs' })
    expect(useUiStore().toasts[0]?.key).toBe('errors.platform_admin_required')
    signIn('staff', true)
    expect(await navigationGuard(route({ meta: { platform: true } }))).toBe(true)
  })

  it('allows global auth routes without a club', async () => {
    signIn()
    expect(await navigationGuard(route({ name: 'clubs' }))).toBe(true)
  })

  it('requires club membership', async () => {
    signIn()
    expect(await navigationGuard(route({ params: { clubId: 'other' } }))).toEqual({ name: 'clubs' })
    expect(useUiStore().toasts[0]?.key).toBe('errors.club_access_denied')
  })

  it('handles clubs that cannot be loaded', async () => {
    signIn()
    vi.spyOn(clubsApi, 'current').mockRejectedValue(new Error('club_not_found'))
    expect(await navigationGuard(route({ params: { clubId: 'club-1' } }))).toEqual({ name: 'clubs' })
  })

  it('enforces the minimum role, defaulting to staff', async () => {
    signIn('staff')
    vi.spyOn(clubsApi, 'current').mockResolvedValue(makeClub())
    expect(await navigationGuard(route({ params: { clubId: 'club-1' } }))).toBe(true)
    expect(useClubStore().currentClubId).toBe('club-1')
    expect(await navigationGuard(route({ params: { clubId: 'club-1' }, meta: { role: 'admin' } }))).toEqual({
      name: 'dashboard',
      params: { clubId: 'club-1' }
    })
    expect(useUiStore().toasts.at(-1)?.key).toBe('errors.forbidden_role')
  })
})

describe('homeRoute', () => {
  it('prefers the last club, then the only club, else the picker', () => {
    const auth = useAuthStore()
    const club = useClubStore()
    expect(homeRoute()).toEqual({ name: 'clubs' })
    auth.me = makeMe({
      memberships: [
        { club_id: 'a', club_name: 'A', role: 'owner' },
        { club_id: 'b', club_name: 'B', role: 'staff' }
      ]
    })
    expect(homeRoute()).toEqual({ name: 'clubs' })
    club.lastClubId = 'b'
    expect(homeRoute()).toEqual({ name: 'dashboard', params: { clubId: 'b' } })
    auth.me = makeMe()
    club.lastClubId = null
    expect(homeRoute()).toEqual({ name: 'dashboard', params: { clubId: 'club-1' } })
  })
})

describe('createAppRouter', () => {
  it('installs the guard and sets localized titles', async () => {
    const router = createAppRouter()
    expect(router.getRoutes().some((r) => r.name === 'validation')).toBe(true)
    await router.push('/sign-in')
    expect(document.title).toBe('Sign in · CardSnap Golf')
    await router.push('/does-not-exist')
    expect(document.title).toBe('Page not found · CardSnap Golf')
    router.afterEach(() => undefined)
    await router.push({ path: '/invite/tok' })
    expect(document.title).toBe('Club invitation · CardSnap Golf')
  })

  it('uses the app name alone for routes without a title and restores scroll', async () => {
    const router = createAppRouter()
    router.addRoute({ path: '/bare', name: 'bare', component: { render: () => null }, meta: { public: true } })
    await router.push('/bare')
    expect(document.title).toBe('CardSnap Golf')
    const scroll = router.options.scrollBehavior!
    expect(scroll(router.currentRoute.value, router.currentRoute.value, { left: 0, top: 50 })).toEqual({ left: 0, top: 50 })
    expect(scroll(router.currentRoute.value, router.currentRoute.value, null)).toEqual({ top: 0 })
  })
})

describe('platform staff routes', () => {
  it('admit platform admins and support staff without a club context, and refuse others', async () => {
    signIn('staff')
    const target = route({ name: 'platform-club', params: { clubId: 'other-club' }, meta: { platformStaff: true } })
    expect(await navigationGuard(target)).toEqual({ name: 'clubs' })
    expect(useUiStore().toasts.at(-1)?.key).toBe('errors.platform_admin_required')
    const auth = useAuthStore()
    auth.me = { ...auth.me!, platform_role: 'support' }
    expect(auth.isPlatformStaff).toBe(true)
    expect(auth.isPlatformAdmin).toBe(false)
    expect(await navigationGuard(target)).toBe(true)
    signIn('staff', true)
    expect(useAuthStore().platformRole).toBe('admin')
    expect(await navigationGuard(target)).toBe(true)
  })

  it('registers the dashboard, inbox, drill-down, scorecard and public routes', () => {
    const router = createAppRouter()
    for (const name of [
      'platform-dashboard',
      'platform-region',
      'platform-country',
      'platform-club',
      'platform-feedback',
      'admin-club-competitions',
      'admin-competition',
      'admin-competition-scorecard',
      'competition-scorecard',
      'public-leaderboard'
    ]) {
      expect(router.hasRoute(name)).toBe(true)
    }
    expect(router.resolve('/p/leaderboards/abc').meta.public).toBe(true)
    expect(router.resolve('/admin/dashboard/countries/ES').meta.platformStaff).toBe(true)
  })
})
