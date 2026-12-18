import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { meApi } from '../api/endpoints/me'
import type { Me, MeUpdate, Role } from '../api/types'
import { getAuthProvider, type LoginOptions } from '../auth'
import { hasStoredLocale, setLocale } from '../i18n'

export const useAuthStore = defineStore('auth', () => {
  const me = ref<Me | null>(null)
  const authenticated = ref(false)
  const ready = ref(false)
  const loadError = ref<unknown>(null)

  const isPlatformAdmin = computed(() => me.value?.is_platform_admin === true)
  /** Stable, server-provided identity used to partition device-local private data. */
  const ownerId = computed(() => (authenticated.value ? me.value?.id ?? null : null))
  /** Admins and read-only support staff may open the platform dashboard and feedback inbox (server-enforced). */
  const platformRole = computed(() => me.value?.platform_role ?? (isPlatformAdmin.value ? 'admin' : null))
  const isPlatformStaff = computed(() => platformRole.value === 'admin' || platformRole.value === 'support')
  const mode = computed(() => getAuthProvider().mode)

  async function loadMe(): Promise<Me> {
    const result = await meApi.get()
    me.value = result
    if (result.locale && !hasStoredLocale()) {
      setLocale(result.locale)
    }
    return result
  }

  async function init(): Promise<void> {
    const provider = getAuthProvider()
    await provider.init()
    authenticated.value = provider.isAuthenticated()
    if (authenticated.value) {
      try {
        await loadMe()
      } catch (error) {
        loadError.value = error
      }
    }
    ready.value = true
  }

  async function login(options: LoginOptions = {}): Promise<void> {
    const provider = getAuthProvider()
    await provider.login(options)
    authenticated.value = provider.isAuthenticated()
    if (authenticated.value) {
      await loadMe()
    }
  }

  async function logout(): Promise<void> {
    await getAuthProvider().logout()
    authenticated.value = false
    me.value = null
  }

  function handleUnauthenticated(): void {
    authenticated.value = false
    me.value = null
  }

  async function updateProfile(body: MeUpdate): Promise<void> {
    me.value = await meApi.update(body)
  }

  function roleIn(clubId: string): Role | null {
    const membership = me.value?.memberships.find((m) => m.club_id === clubId)
    if (membership) {
      return membership.role
    }
    return isPlatformAdmin.value ? 'owner' : null
  }

  function consumeRedirectPath(): string | null {
    return getAuthProvider().consumeRedirectPath()
  }

  return {
    me,
    authenticated,
    ownerId,
    ready,
    loadError,
    isPlatformAdmin,
    platformRole,
    isPlatformStaff,
    mode,
    init,
    loadMe,
    login,
    logout,
    handleUnauthenticated,
    updateProfile,
    roleIn,
    consumeRedirectPath
  }
})
