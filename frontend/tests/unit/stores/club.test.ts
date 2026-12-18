import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { clubsApi, meApi } from '@/api/endpoints/me'
import { setAuthProvider } from '@/auth'
import { useAuthStore } from '@/stores/auth'
import { CLUB_STORAGE_KEY, useClubStore } from '@/stores/club'
import { makeClub, makeMe, makeUsage } from '../../fixtures'
import { fakeAuth } from '../../helpers'

beforeEach(() => {
  setActivePinia(createPinia())
  setAuthProvider(fakeAuth())
})

describe('club store', () => {
  it('reads the last club from storage', () => {
    localStorage.setItem(CLUB_STORAGE_KEY, 'club-9')
    expect(useClubStore().lastClubId).toBe('club-9')
  })

  it('survives storage failures', () => {
    const get = vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
      throw new Error('denied')
    })
    expect(useClubStore().lastClubId).toBeNull()
    get.mockRestore()
  })

  it('loads clubs and selects one, persisting the choice', async () => {
    vi.spyOn(clubsApi, 'list').mockResolvedValue([{ id: 'club-1', name: 'X', role: 'owner', plan_code: 'pro', subscription_status: 'active' }])
    const current = vi.spyOn(clubsApi, 'current').mockResolvedValue(makeClub())
    const club = useClubStore()
    await club.loadClubs()
    expect(club.clubs).toHaveLength(1)
    await club.selectClub('club-1')
    expect(current).toHaveBeenCalledWith('club-1')
    expect(club.currentClubId).toBe('club-1')
    expect(club.units).toBe('metres')
    expect(club.timezone).toBe('Europe/Madrid')
    expect(localStorage.getItem(CLUB_STORAGE_KEY)).toBe('club-1')
    await club.selectClub('club-1')
    expect(current).toHaveBeenCalledTimes(1)
  })

  it('ignores storage errors when selecting', async () => {
    vi.spyOn(clubsApi, 'current').mockResolvedValue(makeClub())
    const set = vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw new Error('denied')
    })
    await useClubStore().selectClub('club-1')
    set.mockRestore()
    expect(useClubStore().currentClubId).toBe('club-1')
  })

  it('derives the role and permissions from membership', () => {
    const club = useClubStore()
    expect(club.role).toBeNull()
    expect(club.units).toBe('yards')
    useAuthStore().me = makeMe({ memberships: [{ club_id: 'club-1', club_name: 'X', role: 'admin' }] })
    club.currentClubId = 'club-1'
    expect(club.role).toBe('admin')
    expect(club.hasRole('staff')).toBe(true)
    expect(club.hasRole('owner')).toBe(false)
  })

  it('creates a club and refreshes memberships', async () => {
    vi.spyOn(clubsApi, 'create').mockResolvedValue(makeClub({ id: 'new' }))
    const me = vi.spyOn(meApi, 'get').mockResolvedValue(makeMe())
    const created = await useClubStore().createClub({ name: 'N', country: 'ES', timezone: 'UTC', units: 'metres', default_locale: 'es' })
    expect(created.id).toBe('new')
    expect(me).toHaveBeenCalled()
  })

  it('updates settings, loads the dashboard and resets', async () => {
    vi.spyOn(clubsApi, 'update').mockResolvedValue(makeClub({ name: 'Renamed' }))
    vi.spyOn(clubsApi, 'dashboard').mockResolvedValue({
      usage: makeUsage(),
      scan_counts: { uploaded: 0, processing: 0, needs_review: 1, auto_approved: 0, approved: 0, rejected: 0, failed: 0 },
      recent_scans: [],
      open_competitions: []
    })
    const club = useClubStore()
    await club.updateClub({ name: 'Renamed' })
    expect(club.club?.name).toBe('Renamed')
    await club.loadDashboard()
    expect(club.dashboard?.scan_counts.needs_review).toBe(1)
    club.reset()
    expect(club.club).toBeNull()
    expect(club.dashboard).toBeNull()
  })
})
