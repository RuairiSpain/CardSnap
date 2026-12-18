<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute } from 'vue-router'
import { adminCompetitionsApi } from '../api/endpoints/platform'
import type { Competition, CompetitionPhase } from '../api/types'
import ErrorBanner from '../components/ErrorBanner.vue'
import { useAsync } from '../composables/useAsync'
import { useLocaleFormat } from '../composables/useLocaleFormat'
import { normalizeSearch, PHASES, seasonYears } from '../lib/competitionFilters'

/** Platform drill-down: Club → Competitions (read-only, audited). */
const { t } = useI18n()
const route = useRoute()
const fmt = useLocaleFormat()
const list = useAsync()
const clubId = String(route.params.clubId)
const YEARS = seasonYears(new Date().getFullYear())
const phase = ref<CompetitionPhase | ''>('')
const year = ref('')
const search = ref('')
const items = ref<Competition[]>([])
const cursor = ref<string | null>(null)

function filters(): { status?: CompetitionPhase; year?: number; q?: string; limit: number } {
  return { status: phase.value || undefined, year: year.value ? Number(year.value) : undefined, q: normalizeSearch(search.value), limit: 50 }
}

async function load(): Promise<void> {
  const page = await list.run(() => adminCompetitionsApi.list(clubId, filters()))
  if (page) {
    items.value = page.items
    cursor.value = page.next_cursor
  }
}

async function more(): Promise<void> {
  const page = await list.run(() => adminCompetitionsApi.list(clubId, { ...filters(), cursor: cursor.value as string }))
  if (page) {
    items.value = [...items.value, ...page.items]
    cursor.value = page.next_cursor
  }
}

onMounted(load)
</script>

<template>
  <section class="page">
    <header class="page__header">
      <RouterLink class="btn btn--ghost" :to="{ name: 'platform-club', params: { clubId } }">← {{ t('platform.club') }}</RouterLink>
      <h1>{{ t('nav.competitions') }}</h1>
    </header>
    <p class="alert alert--info">{{ t('platform.readOnlyAudited') }}</p>
    <form class="toolbar" role="search" @submit.prevent="load">
      <div class="chips" role="group" :aria-label="t('competitionPhase.label')">
        <button type="button" class="chip chip--toggle" :aria-pressed="phase === '' ? 'true' : 'false'" data-test="phase-all" @click="phase = ''; load()">
          {{ t('common.all') }}
        </button>
        <button
          v-for="p in PHASES"
          :key="p"
          type="button"
          class="chip chip--toggle"
          :aria-pressed="phase === p ? 'true' : 'false'"
          :data-test="`phase-${p}`"
          @click="phase = p; load()"
        >
          {{ t(`competitionPhase.${p}`) }}
        </button>
      </div>
      <label class="field field--inline">
        <span>{{ t('competitionPhase.season') }}</span>
        <select v-model="year" data-test="year-filter" @change="load">
          <option value="">{{ t('common.all') }}</option>
          <option v-for="y in YEARS" :key="y" :value="String(y)">{{ y }}</option>
        </select>
      </label>
      <label class="field field--inline">
        <span>{{ t('competitionPhase.search') }}</span>
        <input v-model="search" type="search" maxlength="120" data-test="competition-search" />
      </label>
      <button type="submit" class="btn btn--small">{{ t('platform.apply') }}</button>
    </form>
    <ErrorBanner :error="list.error.value" />
    <p v-if="!list.loading.value && items.length === 0" class="empty-state">{{ t('competitions.empty') }}</p>
    <div v-if="items.length" class="table-wrap">
      <table class="table" data-test="admin-competitions-table">
        <thead>
          <tr>
            <th scope="col">{{ t('common.name') }}</th>
            <th scope="col">{{ t('common.date') }}</th>
            <th scope="col">{{ t('competitions.format') }}</th>
            <th scope="col">{{ t('common.status') }}</th>
            <th scope="col">{{ t('competitions.entriesTitle') }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="c in items" :key="c.id">
            <td>
              <RouterLink :to="{ name: 'admin-competition', params: { clubId, competitionId: c.id } }">{{ c.name }}</RouterLink>
            </td>
            <td>{{ fmt.date(c.played_on) }}</td>
            <td>{{ t(`format.${c.format}`) }}</td>
            <td>
              <span class="badge" :class="`badge--${c.status}`">{{ t(`competitionStatus.${c.status}`) }}</span>
              <span v-if="c.phase" class="badge badge--info">{{ t(`competitionPhase.${c.phase}`) }}</span>
            </td>
            <td>{{ fmt.number(c.entries_count) }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <button v-if="cursor" type="button" class="btn" data-test="load-more" @click="more">{{ t('common.loadMore') }}</button>
  </section>
</template>
