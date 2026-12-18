<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import type { Competition, ScanStatus } from '../api/types'
import BandIcon from '../components/BandIcon.vue'
import ErrorBanner from '../components/ErrorBanner.vue'
import StatusChip from '../components/StatusChip.vue'
import { useAsync } from '../composables/useAsync'
import { useLocaleFormat } from '../composables/useLocaleFormat'
import { useClubStore } from '../stores/club'
import { useCompetitionsStore } from '../stores/competitions'
import { useCoursesStore } from '../stores/courses'
import { useOfflineQueueStore } from '../stores/offlineQueue'
import { useScansStore } from '../stores/scans'

const { t } = useI18n()
const club = useClubStore()
const scans = useScansStore()
const courses = useCoursesStore()
const competitionsStore = useCompetitionsStore()
const queue = useOfflineQueueStore()
const fmt = useLocaleFormat()
const { loading, error, run } = useAsync()
const queueAction = useAsync()

const STATUSES: ScanStatus[] = ['uploaded', 'processing', 'needs_review', 'auto_approved', 'approved', 'rejected', 'failed']
const competitions = ref<Competition[]>([])
const clubId = computed(() => club.currentClubId as string)
const clubQueue = computed(() => queue.items.filter((i) => i.clubId === clubId.value))

function search(): Promise<void | undefined> {
  return run(() => scans.load())
}

function toggle(status: ScanStatus): void {
  scans.toggleStatus(status)
  void search()
}

function reset(): void {
  scans.resetFilters()
  void search()
}

onMounted(async () => {
  await run(async () => {
    await scans.load()
    await Promise.all([courses.ensureLoaded(), scans.loadCounts()])
    competitions.value = await competitionsStore.openCompetitions()
  })
})
</script>

<template>
  <section class="page">
    <header class="page__header">
      <h1>{{ t('nav.scans') }}</h1>
      <RouterLink class="btn btn--primary" :to="{ name: 'capture', params: { clubId } }">{{ t('dashboard.capture') }}</RouterLink>
    </header>

    <section v-if="clubQueue.length" class="panel" data-test="offline-list">
      <h2>{{ t('scans.offlineTitle') }}</h2>
      <p class="muted">{{ t('scans.offlineHint') }}</p>
      <ErrorBanner :error="queueAction.error.value" />
      <ul class="list-plain">
        <li v-for="item in clubQueue" :key="item.id" class="queue-item" data-test="offline-item">
          <span class="badge" :class="item.status === 'failed' ? 'badge--error' : 'badge--info'">
            {{ t(`scans.offlineStatus.${item.status}`) }}
          </span>
          <span>{{ fmt.dateTime(new Date(item.createdAt).toISOString()) }}</span>
          <span class="muted">{{ t('scans.attempts', item.attempts) }}</span>
          <span v-if="item.lastError" class="muted" data-test="offline-error">
            {{ t(`errors.${item.lastError.code}`) }}
            <template v-if="item.lastError.requestId">({{ t('errors.requestId', { id: item.lastError.requestId }) }})</template>
          </span>
          <button
            type="button"
            class="btn btn--small"
            :disabled="queue.syncing"
            data-test="offline-retry"
            @click="queueAction.run(() => queue.retry(item.id))"
          >
            {{ t('common.retry') }}
          </button>
          <button type="button" class="btn btn--small btn--danger" data-test="offline-delete" @click="queueAction.run(() => queue.remove(item.id))">
            {{ t('common.delete') }}
          </button>
        </li>
      </ul>
    </section>

    <form class="panel filters" role="search" @submit.prevent="search">
      <fieldset class="chips">
        <legend>{{ t('common.status') }}</legend>
        <button
          v-for="status in STATUSES"
          :key="status"
          type="button"
          class="chip chip--toggle"
          :class="[`chip--${status}`, { 'is-active': scans.filters.status.includes(status) }]"
          :aria-pressed="scans.filters.status.includes(status) ? 'true' : 'false'"
          :data-test="`filter-${status}`"
          @click="toggle(status)"
        >
          {{ t(`scanStatus.${status}`) }}
          <span v-if="scans.counts" class="chip__count">{{ fmt.number(scans.counts[status]) }}</span>
        </button>
      </fieldset>
      <div class="form-grid">
        <label class="field">
          <span>{{ t('capture.competition') }}</span>
          <select v-model="scans.filters.competition_id">
            <option value="">{{ t('common.all') }}</option>
            <option v-for="c in competitions" :key="c.id" :value="c.id">{{ c.name }}</option>
          </select>
        </label>
        <label class="field">
          <span>{{ t('capture.course') }}</span>
          <select v-model="scans.filters.course_id">
            <option value="">{{ t('common.all') }}</option>
            <option v-for="c in courses.courses" :key="c.id" :value="c.id">{{ c.name }}</option>
          </select>
        </label>
        <label class="field">
          <span>{{ t('common.from') }}</span>
          <input v-model="scans.filters.from" type="date" />
        </label>
        <label class="field">
          <span>{{ t('common.to') }}</span>
          <input v-model="scans.filters.to" type="date" />
        </label>
        <label class="field">
          <span>{{ t('scans.playerSearch') }}</span>
          <input v-model="scans.filters.q" type="search" data-test="scan-q" />
        </label>
      </div>
      <div class="form-actions">
        <button type="submit" class="btn btn--primary" data-test="scan-search">{{ t('common.search') }}</button>
        <button type="button" class="btn" @click="reset">{{ t('common.reset') }}</button>
      </div>
    </form>

    <ErrorBanner :error="error" />
    <p v-if="loading" class="muted" role="status">{{ t('common.loading') }}</p>
    <p v-if="!loading && scans.items.length === 0" class="empty-state" data-test="no-scans">{{ t('scans.empty') }}</p>
    <div v-if="scans.items.length" class="table-wrap">
      <table class="table" data-test="scan-table">
        <thead>
          <tr>
            <th scope="col"><span class="visually-hidden">{{ t('scans.thumbnail') }}</span></th>
            <th scope="col">{{ t('common.status') }}</th>
            <th scope="col">{{ t('scans.players') }}</th>
            <th scope="col">{{ t('capture.playedOn') }}</th>
            <th scope="col">{{ t('capture.course') }}</th>
            <th scope="col">{{ t('capture.competition') }}</th>
            <th scope="col">{{ t('scans.confidence') }}</th>
            <th scope="col">{{ t('scans.warnings') }}</th>
            <th scope="col">{{ t('scans.uploaded') }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="scan in scans.items" :key="scan.id">
            <td>
              <img v-if="scan.thumbnail_url" class="thumb" :src="scan.thumbnail_url" :alt="t('scans.thumbnailAlt')" loading="lazy" />
            </td>
            <td><StatusChip :status="scan.status" /></td>
            <td>
              <RouterLink :to="{ name: 'validation', params: { clubId, scanId: scan.id } }" data-test="scan-link">
                {{ scan.player_names.join(', ') || t('scans.noPlayers') }}
              </RouterLink>
            </td>
            <td>{{ fmt.date(scan.played_on) }}</td>
            <td>{{ scan.course_name ?? '–' }}</td>
            <td>{{ scan.competition_name ?? '–' }}</td>
            <td><BandIcon v-if="scan.min_band" :band="scan.min_band" /></td>
            <td>
              <span v-if="scan.warning_codes.length" :title="scan.warning_codes.map((c) => t(`warnings.${c}`)).join(', ')">
                {{ t('scans.warningCount', scan.warning_codes.length) }}
              </span>
            </td>
            <td>{{ fmt.dateTime(scan.created_at) }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <button v-if="scans.nextCursor" type="button" class="btn" :disabled="loading" data-test="load-more" @click="run(() => scans.loadMore())">
      {{ t('common.loadMore') }}
    </button>
  </section>
</template>
