<script setup lang="ts">
import { computed, onMounted } from 'vue'
import { useI18n } from 'vue-i18n'
import type { ScanStatus } from '../api/types'
import BandIcon from '../components/BandIcon.vue'
import ErrorBanner from '../components/ErrorBanner.vue'
import StatusChip from '../components/StatusChip.vue'
import UsageMeter from '../components/UsageMeter.vue'
import { useAsync } from '../composables/useAsync'
import { useLocaleFormat } from '../composables/useLocaleFormat'
import { useClubStore } from '../stores/club'
import { useOfflineQueueStore } from '../stores/offlineQueue'
import { useScansStore } from '../stores/scans'

const { t } = useI18n()
const club = useClubStore()
const queue = useOfflineQueueStore()
const scans = useScansStore()
const fmt = useLocaleFormat()
const { loading, error, run } = useAsync()

const STATUSES: ScanStatus[] = ['uploaded', 'processing', 'needs_review', 'auto_approved', 'approved', 'rejected', 'failed']
const dashboard = computed(() => club.dashboard)
const clubId = computed(() => club.currentClubId as string)

function filterBy(status: ScanStatus): void {
  scans.resetFilters()
  scans.filters.status = [status]
}

onMounted(() => run(() => club.loadDashboard()))
</script>

<template>
  <section class="page">
    <header class="page__header">
      <h1>{{ t('nav.dashboard') }}</h1>
      <RouterLink class="btn btn--primary" :to="{ name: 'capture', params: { clubId } }" data-test="capture-cta">
        {{ t('dashboard.capture') }}
      </RouterLink>
    </header>
    <p v-if="club.club?.subscription_status === 'past_due'" class="alert alert--warn" role="alert" data-test="past-due">
      {{ t('billing.pastDue') }}
    </p>
    <p v-if="club.club?.plan_code === 'trial'" class="alert alert--info" data-test="trial-banner">
      {{ t('dashboard.trialBanner') }}
      <RouterLink :to="{ name: 'billing', params: { clubId } }">{{ t('dashboard.seePlans') }}</RouterLink>
    </p>
    <ErrorBanner :error="error" />
    <p v-if="loading && !dashboard" class="muted" role="status">{{ t('common.loading') }}</p>
    <template v-if="dashboard">
      <div class="grid-2">
        <UsageMeter :usage="dashboard.usage" />
        <section class="panel">
          <h2>{{ t('dashboard.queue') }}</h2>
          <ul class="status-counts list-plain">
            <li v-for="status in STATUSES" :key="status">
              <RouterLink :to="{ name: 'scans', params: { clubId } }" class="status-count" @click="filterBy(status)">
                <StatusChip :status="status" />
                <strong>{{ fmt.number(dashboard.scan_counts[status]) }}</strong>
              </RouterLink>
            </li>
          </ul>
          <p v-if="queue.pendingCount + queue.failedCount > 0" data-test="offline-count">
            {{ t('dashboard.offlinePending', queue.pendingCount + queue.failedCount) }}
          </p>
        </section>
      </div>
      <div class="grid-2">
        <section class="panel">
          <h2>{{ t('dashboard.recentScans') }}</h2>
          <p v-if="dashboard.recent_scans.length === 0" class="muted">{{ t('dashboard.noScans') }}</p>
          <ul class="list-plain recent-list">
            <li v-for="scan in dashboard.recent_scans" :key="scan.id">
              <RouterLink :to="{ name: 'validation', params: { clubId, scanId: scan.id } }" class="recent-item">
                <StatusChip :status="scan.status" />
                <BandIcon v-if="scan.min_band" :band="scan.min_band" />
                <span>{{ scan.player_names.join(', ') || t('scans.noPlayers') }}</span>
                <span class="muted">{{ fmt.dateTime(scan.created_at) }}</span>
              </RouterLink>
            </li>
          </ul>
        </section>
        <section class="panel">
          <h2>{{ t('dashboard.openCompetitions') }}</h2>
          <p v-if="dashboard.open_competitions.length === 0" class="muted">{{ t('dashboard.noCompetitions') }}</p>
          <ul class="list-plain">
            <li v-for="c in dashboard.open_competitions" :key="c.id">
              <RouterLink :to="{ name: 'competition-detail', params: { clubId, competitionId: c.id } }">
                {{ c.name }}
              </RouterLink>
              <span class="muted">
                · {{ fmt.date(c.played_on) }} · {{ t(`format.${c.format}`) }} ·
                {{ t('competitions.entries', c.entries_count) }}
              </span>
            </li>
          </ul>
        </section>
      </div>
    </template>
  </section>
</template>
