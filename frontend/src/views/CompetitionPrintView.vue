<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute } from 'vue-router'
import { competitionsApi } from '../api/endpoints/competitions'
import type { Competition, Leaderboard } from '../api/types'
import ErrorBanner from '../components/ErrorBanner.vue'
import LeaderboardTable from '../components/LeaderboardTable.vue'
import { useAsync } from '../composables/useAsync'
import { useLocaleFormat } from '../composables/useLocaleFormat'
import { useClubStore } from '../stores/club'

const { t } = useI18n()
const route = useRoute()
const club = useClubStore()
const fmt = useLocaleFormat()
const { loading, error, run } = useAsync()

const competitionId = String(route.params.competitionId)
const clubId = computed(() => club.currentClubId as string)
const competition = ref<Competition | null>(null)
const boards = ref<{ title: string; board: Leaderboard }[]>([])

function print(): void {
  window.print()
}

onMounted(() =>
  run(async () => {
    const comp = await competitionsApi.get(competitionId)
    competition.value = comp
    const overall = await competitionsApi.leaderboard(competitionId, null)
    const divisions = await Promise.all(
      comp.divisions
        .filter((d) => d.id)
        .map(async (d) => ({ title: d.name, board: await competitionsApi.leaderboard(competitionId, d.id as string) }))
    )
    boards.value = [{ title: t('competitions.overall'), board: overall }, ...divisions]
  })
)
</script>

<template>
  <main id="main" class="print-page">
    <div class="no-print form-actions">
      <RouterLink class="btn" :to="{ name: 'competition-detail', params: { clubId, competitionId } }">← {{ t('common.back') }}</RouterLink>
      <button type="button" class="btn btn--primary" data-test="print-now" @click="print">{{ t('competitions.printNow') }}</button>
    </div>
    <ErrorBanner :error="error" />
    <p v-if="loading" class="muted no-print" role="status">{{ t('common.loading') }}</p>
    <template v-if="competition">
      <header class="print-page__header">
        <p class="print-page__club">{{ club.club?.name }}</p>
        <h1>{{ competition.name }}</h1>
        <p>
          {{ fmt.date(competition.played_on) }} · {{ t(`format.${competition.format}`) }} · {{ t(`basis.${competition.scoring_basis}`) }} ·
          {{ t('competitions.allowanceValue', { pct: competition.allowance_pct }) }}
        </p>
        <p v-if="competition.status !== 'published'" class="print-page__provisional">{{ t('competitions.provisional') }}</p>
      </header>
      <section v-for="b in boards" :key="b.title" class="print-page__section">
        <h2>{{ b.title }}</h2>
        <LeaderboardTable :leaderboard="b.board" />
      </section>
      <footer class="print-page__footer">{{ t('competitions.countbackNote') }}</footer>
    </template>
  </main>
</template>
