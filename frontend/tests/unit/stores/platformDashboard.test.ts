import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { dashboardApi } from '@/api/endpoints/platform'
import { usePlatformDashboardStore } from '@/stores/platformDashboard'

beforeEach(() => setActivePinia(createPinia()))

describe('platform dashboard store', () => {
  it('manages presets and custom ranges', () => {
    const store = usePlatformDashboardStore()
    expect(store.preset).toBe('30d')
    store.setPreset('7d', new Date('2026-05-15T00:00:00Z'))
    expect(store.range).toEqual({ from: '2026-05-09', to: '2026-05-15' })
    expect(store.granularity).toBe('day')
    expect(store.setCustomRange({ from: '2026-05-10', to: '2026-05-01' })).toBe(false)
    expect(store.setCustomRange({ from: '2025-01-01', to: '2026-05-01' })).toBe(true)
    expect(store.preset).toBe('custom')
    expect(store.granularity).toBe('month')
    expect(store.query({ region: 'europe' })).toEqual({ from: '2025-01-01', to: '2026-05-01', region: 'europe' })
  })

  it('loads each drill level', async () => {
    const summary = vi.spyOn(dashboardApi, 'summary').mockResolvedValue({ clubs: { total: 1 } } as never)
    const series = vi.spyOn(dashboardApi, 'timeseries').mockResolvedValue({ points: [] } as never)
    vi.spyOn(dashboardApi, 'regions').mockResolvedValue({ rows: [] } as never)
    vi.spyOn(dashboardApi, 'region').mockResolvedValue({ countries: [], clubs: { total: 2 } } as never)
    vi.spyOn(dashboardApi, 'country').mockResolvedValue({ club_rows: [], clubs: { total: 3 } } as never)
    const club = vi.spyOn(dashboardApi, 'club').mockResolvedValue({ club: { id: 'c1' } } as never)
    const store = usePlatformDashboardStore()
    await store.loadGlobal()
    expect(summary).toHaveBeenCalled()
    expect(store.regions?.rows).toEqual([])
    await store.loadRegion('europe')
    expect(series.mock.calls.at(-1)?.[0]).toMatchObject({ region: 'europe' })
    expect(store.summary?.clubs.total).toBe(2)
    await store.loadCountry('ES')
    expect(series.mock.calls.at(-1)?.[0]).toMatchObject({ country: 'ES' })
    expect(store.country?.club_rows).toEqual([])
    await store.loadClub('c1')
    expect(club).toHaveBeenCalledWith('c1', expect.objectContaining({ granularity: 'day' }))
    expect(store.club?.club.id).toBe('c1')
  })

  it('clears the previous club while another club loads and refuses over-long ranges', async () => {
    const store = usePlatformDashboardStore()
    let resolve: (value: never) => void = () => undefined
    vi.spyOn(dashboardApi, 'club').mockResolvedValueOnce({ club: { id: 'c1' } } as never)
    await store.loadClub('c1')
    vi.spyOn(dashboardApi, 'club').mockReturnValueOnce(new Promise((r) => (resolve = r)) as never)
    const pending = store.loadClub('c2')
    expect(store.club).toBeNull()
    resolve({ club: { id: 'c2' } } as never)
    await pending
    expect(store.club?.club.id).toBe('c2')
    expect(store.setCustomRange({ from: '2020-01-01', to: '2026-05-01' })).toBe(false)
  })
})
