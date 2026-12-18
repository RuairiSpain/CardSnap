import { defineStore } from 'pinia'
import { ref } from 'vue'
import { competitionsApi } from '../api/endpoints/competitions'
import type {
  Competition,
  CompetitionPhase,
  CompetitionStatus,
  CompetitionWrite,
  Leaderboard,
  LeaderboardShare,
  LeaderboardShareCreated,
  LeaderboardType,
  Scorecard
} from '../api/types'
import { normalizeSearch } from '../lib/competitionFilters'
import { downloadBlob } from '../lib/download'
import { defaultType } from '../lib/leaderboard'
import { withoutSecret } from '../lib/share'

export const useCompetitionsStore = defineStore('competitions', () => {
  const items = ref<Competition[]>([])
  const nextCursor = ref<string | null>(null)
  const statusFilter = ref<CompetitionStatus | CompetitionPhase | ''>('')
  const yearFilter = ref<number | null>(null)
  const search = ref('')
  const leaderboardType = ref<LeaderboardType | null>(null)
  const scorecard = ref<Scorecard | null>(null)
  const shares = ref<LeaderboardShare[]>([])
  const lastShare = ref<LeaderboardShareCreated | null>(null)
  const loading = ref(false)
  const current = ref<Competition | null>(null)
  const leaderboard = ref<Leaderboard | null>(null)
  const divisionId = ref<string | null>(null)

  function filters(): { status?: CompetitionStatus | CompetitionPhase; year?: number; q?: string } {
    return {
      status: statusFilter.value || undefined,
      year: yearFilter.value ?? undefined,
      q: normalizeSearch(search.value)
    }
  }

  async function load(): Promise<void> {
    loading.value = true
    try {
      const page = await competitionsApi.list({ ...filters(), limit: 50 })
      items.value = page.items
      nextCursor.value = page.next_cursor
    } finally {
      loading.value = false
    }
  }

  async function loadMore(): Promise<void> {
    if (!nextCursor.value) {
      return
    }
    const page = await competitionsApi.list({ ...filters(), limit: 50, cursor: nextCursor.value })
    items.value = [...items.value, ...page.items]
    nextCursor.value = page.next_cursor
  }

  async function openCompetitions(): Promise<Competition[]> {
    const page = await competitionsApi.list({ status: 'open', limit: 50 })
    return page.items
  }

  async function open(id: string, type: LeaderboardType | null = null): Promise<void> {
    if (current.value?.id !== id) {
      // Another competition: drop the previous one's data, in particular a new link's token, which is shown once
      // for the competition it belongs to and must never appear on another one.
      current.value = null
      leaderboard.value = null
      lastShare.value = null
      shares.value = []
    }
    current.value = await competitionsApi.get(id)
    divisionId.value = null
    leaderboardType.value = type ?? defaultType(current.value.scoring_basis)
    await loadLeaderboard()
  }

  async function loadLeaderboard(
    division: string | null = divisionId.value,
    type: LeaderboardType | null = leaderboardType.value
  ): Promise<void> {
    const competition = current.value as Competition
    divisionId.value = division
    leaderboardType.value = type
    leaderboard.value = await competitionsApi.leaderboard(competition.id, division, type)
  }

  async function loadScorecard(competitionId: string, roundId: string): Promise<Scorecard> {
    scorecard.value = await competitionsApi.scorecard(competitionId, roundId)
    return scorecard.value
  }

  async function loadShares(): Promise<void> {
    const competition = current.value as Competition
    if (lastShare.value && lastShare.value.competition_id !== competition.id) {
      lastShare.value = null
    }
    shares.value = (await competitionsApi.shares(competition.id)).items
  }

  async function createShare(expiresAt: string | null = null): Promise<LeaderboardShareCreated> {
    const competition = current.value as Competition
    const created = await competitionsApi.createShare(competition.id, expiresAt)
    lastShare.value = created
    shares.value = [withoutSecret(created), ...shares.value]
    return created
  }

  async function revokeShare(shareId: string): Promise<void> {
    const competition = current.value as Competition
    const revoked = await competitionsApi.revokeShare(competition.id, shareId)
    shares.value = shares.value.map((s) => (s.id === shareId ? revoked : s))
    if (lastShare.value?.id === shareId) {
      lastShare.value = null
    }
  }

  async function create(body: CompetitionWrite): Promise<Competition> {
    const created = await competitionsApi.create(body)
    items.value = [created, ...items.value]
    return created
  }

  async function update(body: Partial<CompetitionWrite>): Promise<void> {
    const competition = current.value as Competition
    current.value = await competitionsApi.update(competition.id, body)
    await loadLeaderboard()
  }

  async function transition(action: 'close' | 'reopen' | 'publish'): Promise<void> {
    const competition = current.value as Competition
    current.value = await competitionsApi[action](competition.id)
  }

  async function remove(): Promise<void> {
    const competition = current.value as Competition
    await competitionsApi.remove(competition.id)
    items.value = items.value.filter((c) => c.id !== competition.id)
    current.value = null
  }

  async function downloadCsv(): Promise<void> {
    const competition = current.value as Competition
    const blob = await competitionsApi.resultsCsv(competition.id, divisionId.value, leaderboardType.value)
    downloadBlob(blob, `results-${competition.played_on}-${competition.id.slice(0, 8)}.csv`)
  }

  return {
    items,
    nextCursor,
    statusFilter,
    yearFilter,
    search,
    leaderboardType,
    scorecard,
    shares,
    lastShare,
    loading,
    current,
    leaderboard,
    divisionId,
    load,
    loadMore,
    openCompetitions,
    open,
    loadLeaderboard,
    loadScorecard,
    loadShares,
    createShare,
    revokeShare,
    create,
    update,
    transition,
    remove,
    downloadCsv
  }
})
