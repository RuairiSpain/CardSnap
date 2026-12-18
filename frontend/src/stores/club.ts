import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { clubsApi } from '../api/endpoints/me'
import type { Club, ClubCreate, ClubSummary, ClubUpdate, Dashboard, Role } from '../api/types'
import { roleAtLeast } from '../lib/roles'
import { useAuthStore } from './auth'

export const CLUB_STORAGE_KEY = 'cardsnap.club'

function readStoredClub(): string | null {
  try {
    return localStorage.getItem(CLUB_STORAGE_KEY)
  } catch {
    return null
  }
}

export const useClubStore = defineStore('club', () => {
  const clubs = ref<ClubSummary[]>([])
  const club = ref<Club | null>(null)
  const currentClubId = ref<string | null>(null)
  const lastClubId = ref<string | null>(readStoredClub())
  const dashboard = ref<Dashboard | null>(null)

  const role = computed<Role | null>(() =>
    currentClubId.value ? useAuthStore().roleIn(currentClubId.value) : null
  )
  const units = computed(() => club.value?.settings.units ?? 'yards')
  const timezone = computed(() => club.value?.timezone)

  function hasRole(min: Role): boolean {
    return roleAtLeast(role.value, min)
  }

  async function loadClubs(): Promise<ClubSummary[]> {
    clubs.value = await clubsApi.list()
    return clubs.value
  }

  async function selectClub(clubId: string): Promise<Club> {
    if (club.value?.id === clubId && currentClubId.value === clubId) {
      return club.value
    }
    const loaded = await clubsApi.current(clubId)
    currentClubId.value = clubId
    club.value = loaded
    dashboard.value = null
    lastClubId.value = clubId
    try {
      localStorage.setItem(CLUB_STORAGE_KEY, clubId)
    } catch {
      // ignore storage failures
    }
    return loaded
  }

  async function createClub(body: ClubCreate): Promise<Club> {
    const created = await clubsApi.create(body)
    await useAuthStore().loadMe()
    return created
  }

  async function updateClub(body: ClubUpdate): Promise<Club> {
    club.value = await clubsApi.update(body)
    return club.value
  }

  async function loadDashboard(): Promise<Dashboard> {
    dashboard.value = await clubsApi.dashboard()
    return dashboard.value
  }

  function reset(): void {
    club.value = null
    currentClubId.value = null
    dashboard.value = null
    clubs.value = []
  }

  return {
    clubs,
    club,
    currentClubId,
    lastClubId,
    dashboard,
    role,
    units,
    timezone,
    hasRole,
    loadClubs,
    selectClub,
    createClub,
    updateClub,
    loadDashboard,
    reset
  }
})
