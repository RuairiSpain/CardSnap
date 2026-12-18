import type { RouteLocationNormalized, RouteLocationRaw } from 'vue-router'
import { roleAtLeast } from '../lib/roles'
import { useAuthStore } from '../stores/auth'
import { useClubStore } from '../stores/club'
import { useUiStore } from '../stores/ui'

/** Where "/" goes: the last used club, the only club, or the club picker. */
export function homeRoute(): RouteLocationRaw {
  const auth = useAuthStore()
  const club = useClubStore()
  const memberships = auth.me?.memberships ?? []
  const last = memberships.find((m) => m.club_id === club.lastClubId)
  const target = last ?? (memberships.length === 1 ? memberships[0] : undefined)
  return target ? { name: 'dashboard', params: { clubId: target.club_id } } : { name: 'clubs' }
}

/** Guards: auth → platform admin / platform staff → club membership (X-Club-Id) → minimum role (SPEC §6, FR-1.4). */
export async function navigationGuard(to: RouteLocationNormalized): Promise<true | RouteLocationRaw> {
  const auth = useAuthStore()
  const ui = useUiStore()
  if (to.meta.public) {
    return true
  }
  if (!auth.authenticated) {
    return { name: 'sign-in', query: to.fullPath === '/' ? {} : { redirect: to.fullPath } }
  }
  if (to.name === 'home') {
    return homeRoute()
  }
  if (to.meta.platform && !auth.isPlatformAdmin) {
    ui.notify('errors.platform_admin_required', 'error')
    return { name: 'clubs' }
  }
  if (to.meta.platformStaff) {
    // Platform routes address clubs in the path, never via the club store / X-Club-Id (the server re-checks the role).
    if (auth.isPlatformStaff) {
      return true
    }
    ui.notify('errors.platform_admin_required', 'error')
    return { name: 'clubs' }
  }
  const clubId = to.params.clubId
  if (typeof clubId !== 'string') {
    return true
  }
  const role = auth.roleIn(clubId)
  if (!role) {
    ui.notify('errors.club_access_denied', 'error')
    return { name: 'clubs' }
  }
  try {
    await useClubStore().selectClub(clubId)
  } catch {
    ui.notify('errors.club_not_found', 'error')
    return { name: 'clubs' }
  }
  if (!roleAtLeast(role, to.meta.role ?? 'staff')) {
    ui.notify('errors.forbidden_role', 'error')
    return { name: 'dashboard', params: { clubId } }
  }
  return true
}
