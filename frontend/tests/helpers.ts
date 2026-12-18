import { mount, flushPromises, type ComponentMountingOptions } from '@vue/test-utils'
import { createPinia, setActivePinia, type Pinia } from 'pinia'
import { vi } from 'vitest'
import { defineComponent, type Component } from 'vue'
import { createMemoryHistory, createRouter, type RouteRecordRaw, type Router } from 'vue-router'
import { setAuthProvider, type AuthProvider } from '@/auth'
import { routes } from '@/router/routes'
import { useAuthStore } from '@/stores/auth'
import { useClubStore } from '@/stores/club'
import { makeClub, makeMe } from './fixtures'

const Empty = defineComponent({ name: 'EmptyRoute', render: () => null })

function stubRoutes(records: RouteRecordRaw[]): RouteRecordRaw[] {
  return records.map((r) => {
    const copy = { ...r } as RouteRecordRaw & { component?: unknown; children?: RouteRecordRaw[] }
    if ('component' in copy && copy.component) {
      copy.component = Empty
    }
    if (copy.children) {
      copy.children = stubRoutes(copy.children)
    }
    return copy as RouteRecordRaw
  })
}

export function makeRouter(): Router {
  return createRouter({ history: createMemoryHistory(), routes: stubRoutes(routes) })
}

export function fakeAuth(overrides: Partial<AuthProvider> = {}): AuthProvider {
  return {
    mode: 'dev',
    init: vi.fn(async () => undefined),
    isAuthenticated: vi.fn(() => true),
    account: vi.fn(() => ({ email: 'ana', name: null })),
    login: vi.fn(async () => undefined),
    logout: vi.fn(async () => undefined),
    getAuthHeaders: vi.fn(async () => ({ 'X-Dev-User': 'ana' })),
    consumeRedirectPath: vi.fn(() => null),
    ...overrides
  }
}

export interface Ctx {
  pinia: Pinia
  router: Router
}

/** Fresh pinia + router, signed-in owner of club-1 with the club selected. */
export async function setupApp(path = '/c/club-1/dashboard', options: { role?: 'owner' | 'admin' | 'staff'; platform?: boolean } = {}): Promise<Ctx> {
  const pinia = createPinia()
  setActivePinia(pinia)
  setAuthProvider(fakeAuth())
  const auth = useAuthStore()
  auth.authenticated = true
  auth.me = makeMe({
    is_platform_admin: options.platform ?? false,
    memberships: [{ club_id: 'club-1', club_name: 'Real Club X', role: options.role ?? 'owner' }]
  })
  const club = useClubStore()
  club.currentClubId = 'club-1'
  club.club = makeClub()
  const router = makeRouter()
  await router.push(path)
  await router.isReady()
  return { pinia, router }
}

export async function mountView(
  component: Component,
  ctx: Ctx,
  options: ComponentMountingOptions<Component> = {}
): Promise<ReturnType<typeof mount>> {
  const wrapper = mount(component as never, {
    ...options,
    global: { ...(options.global ?? {}), plugins: [ctx.pinia, ctx.router, ...((options.global?.plugins as never[]) ?? [])] },
    attachTo: document.body
  } as never)
  await flushPromises()
  return wrapper as ReturnType<typeof mount>
}

export { flushPromises }
