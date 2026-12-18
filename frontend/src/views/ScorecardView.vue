<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute } from 'vue-router'
import { competitionsApi } from '../api/endpoints/competitions'
import { adminCompetitionsApi } from '../api/endpoints/platform'
import type { Scorecard } from '../api/types'
import ErrorBanner from '../components/ErrorBanner.vue'
import ScorecardPanel from '../components/ScorecardPanel.vue'
import { useAsync } from '../composables/useAsync'

/** Scorecard of one leaderboard entry: club route, or the read-only, audited platform route (/admin/...). */
const { t } = useI18n()
const route = useRoute()
const page = useAsync()
const card = ref<Scorecard | null>(null)

const platform = computed(() => route.name === 'admin-competition-scorecard')
const clubId = computed(() => String(route.params.clubId))
const competitionId = computed(() => String(route.params.competitionId))
const roundId = computed(() => String(route.params.roundId))
const back = computed(() =>
  platform.value
    ? { name: 'admin-competition', params: { clubId: clubId.value, competitionId: competitionId.value }, query: route.query }
    : { name: 'competition-detail', params: { clubId: clubId.value, competitionId: competitionId.value }, query: route.query }
)

onMounted(async () => {
  card.value =
    (await page.run(() =>
      platform.value
        ? adminCompetitionsApi.scorecard(clubId.value, competitionId.value, roundId.value)
        : competitionsApi.scorecard(competitionId.value, roundId.value)
    )) ?? null
})
</script>

<template>
  <section class="page">
    <header class="page__header">
      <RouterLink :to="back" class="btn btn--ghost" data-test="scorecard-back">← {{ t('scorecard.backToLeaderboard') }}</RouterLink>
      <h1>{{ t('scorecard.title') }}</h1>
    </header>
    <p v-if="platform" class="alert alert--info" data-test="platform-readonly">{{ t('platform.readOnlyAudited') }}</p>
    <ErrorBanner :error="page.error.value" />
    <p v-if="page.loading.value" class="muted" role="status">{{ t('common.loading') }}</p>
    <ScorecardPanel v-if="card" :card="card" :club-id="clubId" :read-only="platform" />
  </section>
</template>
