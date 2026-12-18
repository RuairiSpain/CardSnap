<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute } from 'vue-router'
import { publicApi } from '../api/endpoints/public'
import type { LeaderboardType, PublicLeaderboard } from '../api/types'
import ErrorBanner from '../components/ErrorBanner.vue'
import LanguageSwitcher from '../components/LanguageSwitcher.vue'
import { useAsync } from '../composables/useAsync'
import { useLocaleFormat } from '../composables/useLocaleFormat'
import { boardColumn, formatScore, LEADERBOARD_TYPES } from '../lib/leaderboard'
import { formatToPar, thruLabel } from '../lib/scorecard'

/** Public, read-only leaderboard behind a revocable share link (no sign-in; names and scores only). */
const { t } = useI18n()
const route = useRoute()
const fmt = useLocaleFormat()
const page = useAsync()
const token = String(route.params.token)
const board = ref<PublicLeaderboard | null>(null)
const type = ref<LeaderboardType | null>(null)
const divisionId = ref<string | null>(null)

const column = computed(() => (board.value ? boardColumn(board.value.competition.format, board.value.type) : 'net'))

async function load(): Promise<void> {
  board.value = (await page.run(() => publicApi.leaderboard(token, { type: type.value, division_id: divisionId.value }))) ?? board.value
}

function pick(next: LeaderboardType): void {
  type.value = next
  void load()
}

function pickDivision(id: string | null): void {
  divisionId.value = id
  void load()
}

onMounted(load)
</script>

<template>
  <main class="page public-board" data-test="public-board">
    <header class="page__header">
      <div>
        <p class="muted">{{ board?.club.name }}</p>
        <h1>{{ board?.competition.name ?? t('publicBoard.title') }}</h1>
      </div>
      <LanguageSwitcher />
    </header>
    <ErrorBanner :error="page.error.value" />
    <p v-if="page.error.value" class="muted" data-test="public-unavailable">{{ t('publicBoard.unavailable') }}</p>
    <template v-if="board">
      <p class="lead">{{ fmt.date(board.competition.played_on) }} · {{ t(`format.${board.competition.format}`) }}</p>
      <div class="tabs" role="tablist" :aria-label="t('leaderboard.boardType')">
        <button
          v-for="kind in LEADERBOARD_TYPES"
          :key="kind"
          type="button"
          role="tab"
          class="tab"
          :aria-selected="board.type === kind"
          :data-test="`public-${kind}`"
          @click="pick(kind)"
        >
          {{ t(`leaderboard.${kind}`) }}
        </button>
      </div>
      <div v-if="board.divisions.length" class="chips">
        <button type="button" class="chip chip--toggle" :aria-pressed="divisionId === null ? 'true' : 'false'" @click="pickDivision(null)">
          {{ t('competitions.overall') }}
        </button>
        <button
          v-for="d in board.divisions"
          :key="d.id"
          type="button"
          class="chip chip--toggle"
          :aria-pressed="divisionId === d.id ? 'true' : 'false'"
          :data-test="`public-division-${d.id}`"
          @click="pickDivision(d.id)"
        >
          {{ d.name }}
        </button>
      </div>
      <div class="table-wrap">
        <table class="table leaderboard">
          <caption class="visually-hidden">{{ t('competitions.leaderboard') }}</caption>
          <thead>
            <tr>
              <th scope="col">{{ t('competitions.position') }}</th>
              <th scope="col">{{ t('common.name') }}</th>
              <th scope="col">{{ t(`publicBoard.column.${column}`) }}</th>
              <th v-if="board.competition.format === 'stroke'" scope="col">{{ t('leaderboard.toPar') }}</th>
              <th scope="col">{{ t('leaderboard.thru') }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-if="board.rows.length === 0">
              <td colspan="5" class="muted">{{ t('competitions.noEntries') }}</td>
            </tr>
            <tr v-for="(row, i) in board.rows" :key="`${row.position_label}-${row.display_name}-${i}`" :class="{ 'is-unranked': row.position === null }">
              <th scope="row">{{ row.position_label }}</th>
              <td>{{ row.display_name }}</td>
              <td class="is-primary">{{ formatScore(row[column], column) }}</td>
              <td v-if="board.competition.format === 'stroke'">{{ formatToPar(row.to_par) }}</td>
              <td>{{ thruLabel({ in_progress: !!row.in_progress, thru: row.thru ?? null, status: row.status, position: row.position }) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p class="muted">{{ t('competitions.generatedAt', { time: fmt.dateTime(board.generated_at) }) }} · {{ t('publicBoard.poweredBy') }}</p>
    </template>
  </main>
</template>
