import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { dashboardApi, type DashboardQuery } from '../api/endpoints/platform'
import type { DashboardClub, DashboardCountry, DashboardRegion, DashboardRegions, DashboardSummary, DashboardTimeseries } from '../api/types'
import { granularityFor, presetRange, validRange, type DateRange, type RangePreset } from '../lib/dashboard'

/** Shared date range and data of the platform dashboard drill-down (Global → Region → Country → Club). */
export const usePlatformDashboardStore = defineStore('platformDashboard', () => {
  const preset = ref<RangePreset | 'custom'>('30d')
  const range = ref<DateRange>(presetRange('30d', new Date()))
  const summary = ref<DashboardSummary | null>(null)
  const series = ref<DashboardTimeseries | null>(null)
  const regions = ref<DashboardRegions | null>(null)
  const region = ref<DashboardRegion | null>(null)
  const country = ref<DashboardCountry | null>(null)
  const club = ref<DashboardClub | null>(null)
  const granularity = computed(() => granularityFor(range.value))

  function query(extra: DashboardQuery = {}): DashboardQuery {
    return { from: range.value.from, to: range.value.to, ...extra }
  }

  function setPreset(next: RangePreset, today: Date = new Date()): void {
    preset.value = next
    range.value = presetRange(next, today)
  }

  /** Returns false (and keeps the old range) when the custom range is incomplete or reversed. */
  function setCustomRange(next: Partial<DateRange>): boolean {
    if (!validRange(next)) {
      return false
    }
    preset.value = 'custom'
    range.value = { from: next.from, to: next.to }
    return true
  }

  async function loadGlobal(): Promise<void> {
    const [s, t, r] = await Promise.all([
      dashboardApi.summary(query()),
      dashboardApi.timeseries(query({ granularity: granularity.value })),
      dashboardApi.regions(query())
    ])
    summary.value = s
    series.value = t
    regions.value = r
  }

  async function loadRegion(code: string): Promise<void> {
    const [r, t] = await Promise.all([
      dashboardApi.region(code, query()),
      dashboardApi.timeseries(query({ region: code, granularity: granularity.value }))
    ])
    region.value = r
    summary.value = r
    series.value = t
  }

  async function loadCountry(code: string): Promise<void> {
    const [c, t] = await Promise.all([
      dashboardApi.country(code, query()),
      dashboardApi.timeseries(query({ country: code, granularity: granularity.value }))
    ])
    country.value = c
    summary.value = c
    series.value = t
  }

  async function loadClub(clubId: string): Promise<void> {
    if (club.value?.club.id !== clubId) {
      club.value = null // never show the previous club's figures under another club's breadcrumb
    }
    club.value = await dashboardApi.club(clubId, query({ granularity: granularity.value }))
  }

  return {
    preset,
    range,
    granularity,
    summary,
    series,
    regions,
    region,
    country,
    club,
    query,
    setPreset,
    setCustomRange,
    loadGlobal,
    loadRegion,
    loadCountry,
    loadClub
  }
})
