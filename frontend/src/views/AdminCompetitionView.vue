<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter } from 'vue-router'
import { adminCompetitionsApi } from '../api/endpoints/platform'
import type { Competition, Leaderboard, LeaderboardRow, LeaderboardType } from '../api/types'
import ErrorBanner from '../components/ErrorBanner.vue'
import LeaderboardPanel from '../components/LeaderboardPanel.vue'
import { useAsync } from '../composables/useAsync'
import { useLocaleFormat } from '../composables/useLocaleFormat'
import { defaultType } from '../lib/leaderboard'

/** Platform drill-down: Competition → Leaderboard (Scratch | Handicap) → Scorecard. Read-only and audited. */
const { t } = useI18n()
const route = useRoute()
const router = useRouter()
const fmt = useLocaleFormat()
const page = useAsync()
const clubId = String(route.params.clubId)
const competitionId = String(route.params.competitionId)
const competition = ref<Competition | null>(null)
const leaderboard = ref<Leaderboard | null>(null)
const type = ref<LeaderboardType | null>(route.query.type === 'scratch' || route.query.type === 'handicap' ? route.query.type : null)
const divisionId = ref<string | null>(null)

async function loadBoard(): Promise<void> {
  leaderboard.value = await adminCompetitionsApi.leaderboard(clubId, competitionId, divisionId.value, type.value)
}

function change(next: { type: LeaderboardType; divisionId: string | null }): void {
  type.value = next.type
  divisionId.value = next.divisionId
  void page.run(loadBoard)
}

function open(row: LeaderboardRow): void {
  void router.push({
    name: 'admin-competition-scorecard',
    params: { clubId, competitionId, roundId: row.round_id },
    query: { type: type.value ?? undefined }
  })
}

onMounted(() =>
  page.run(async () => {
    competition.value = await adminCompetitionsApi.get(clubId, competitionId)
    type.value = type.value ?? defaultType(competition.value.scoring_basis)
    await loadBoard()
  })
)
</script>

<template>
  <section class="page">
    <header class="page__header">
      <RouterLink class="btn btn--ghost" :to="{ name: 'admin-club-competitions', params: { clubId } }">← {{ t('nav.competitions') }}</RouterLink>
      <h1>{{ competition?.name ?? t('competitions.detailTitle') }}</h1>
    </header>
    <p class="alert alert--info">{{ t('platform.readOnlyAudited') }}</p>
    <ErrorBanner :error="page.error.value" />
    <template v-if="competition">
      <p class="lead">
        {{ fmt.date(competition.played_on) }} · {{ t(`format.${competition.format}`) }} ·
        <span class="badge" :class="`badge--${competition.status}`">{{ t(`competitionStatus.${competition.status}`) }}</span>
      </p>
      <LeaderboardPanel
        :leaderboard="leaderboard"
        :divisions="competition.divisions"
        :type="type"
        :division-id="divisionId"
        @change="change"
        @select="open"
      />
    </template>
  </section>
</template>
