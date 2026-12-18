<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter } from 'vue-router'
import type { CompetitionWrite, LeaderboardRow, LeaderboardType } from '../api/types'
import CompetitionForm from '../components/CompetitionForm.vue'
import ConfirmDialog from '../components/ConfirmDialog.vue'
import ErrorBanner from '../components/ErrorBanner.vue'
import LeaderboardPanel from '../components/LeaderboardPanel.vue'
import SharePanel from '../components/SharePanel.vue'
import { useAsync } from '../composables/useAsync'
import { useLocaleFormat } from '../composables/useLocaleFormat'
import { useClubStore } from '../stores/club'
import { useCompetitionsStore } from '../stores/competitions'
import { useCoursesStore } from '../stores/courses'
import { useScansStore } from '../stores/scans'

const { t } = useI18n()
const route = useRoute()
const router = useRouter()
const club = useClubStore()
const competitions = useCompetitionsStore()
const courses = useCoursesStore()
const scans = useScansStore()
const fmt = useLocaleFormat()
const page = useAsync()
const action = useAsync()

const competitionId = String(route.params.competitionId)
const clubId = computed(() => club.currentClubId as string)
const isAdmin = computed(() => club.hasRole('admin'))
const competition = computed(() => competitions.current)
const editing = ref(false)
const publishOpen = ref(false)
const deleteOpen = ref(false)

function changeBoard(change: { type: LeaderboardType; divisionId: string | null }): void {
  void action.run(() => competitions.loadLeaderboard(change.divisionId, change.type))
}

function openScorecard(row: LeaderboardRow): void {
  void router.push({
    name: 'competition-scorecard',
    params: { clubId: clubId.value, competitionId, roundId: row.round_id },
    query: { type: competitions.leaderboardType ?? undefined }
  })
}

function showPendingScans(): void {
  scans.resetFilters()
  scans.filters.competition_id = competitionId
}

async function save(body: CompetitionWrite): Promise<void> {
  const ok = await action.run(async () => {
    await competitions.update(body)
    return true
  }, { toast: true, success: 'common.saved' })
  if (ok) {
    editing.value = false
  }
}

async function publish(): Promise<void> {
  publishOpen.value = false
  await action.run(() => competitions.transition('publish'), { toast: true, success: 'competitions.published' })
}

async function remove(): Promise<void> {
  deleteOpen.value = false
  const ok = await action.run(async () => {
    await competitions.remove()
    return true
  }, { toast: true })
  if (ok) {
    await router.push({ name: 'competitions', params: { clubId: clubId.value } })
  }
}

onMounted(() =>
  page.run(async () => {
    const type = route.query.type === 'scratch' || route.query.type === 'handicap' ? route.query.type : null
    await competitions.open(competitionId, type)
    await courses.ensureLoaded()
  })
)
</script>

<template>
  <section class="page">
    <header class="page__header">
      <RouterLink :to="{ name: 'competitions', params: { clubId } }" class="btn btn--ghost">← {{ t('nav.competitions') }}</RouterLink>
      <h1>{{ competition?.name ?? t('competitions.detailTitle') }}</h1>
    </header>
    <ErrorBanner :error="page.error.value" />
    <template v-if="competition">
      <p class="lead">
        {{ fmt.date(competition.played_on) }} · {{ t(`format.${competition.format}`) }} · {{ t(`basis.${competition.scoring_basis}`) }} ·
        {{ t('competitions.allowanceValue', { pct: competition.allowance_pct }) }} ·
        <span class="badge" :class="`badge--${competition.status}`">{{ t(`competitionStatus.${competition.status}`) }}</span>
      </p>
      <p v-if="competition.pending_scans_count > 0" class="alert alert--warn" data-test="pending-scans">
        {{ t('competitions.pendingScans', competition.pending_scans_count) }}
        <RouterLink :to="{ name: 'scans', params: { clubId } }" @click="showPendingScans">{{ t('competitions.reviewNow') }}</RouterLink>
      </p>

      <div class="form-actions" role="toolbar" :aria-label="t('common.actions')">
        <button type="button" class="btn" data-test="csv" @click="action.run(() => competitions.downloadCsv(), { toast: true })">
          {{ t('competitions.exportCsv') }}
        </button>
        <RouterLink class="btn" :to="{ name: 'competition-print', params: { clubId, competitionId } }" data-test="print">
          {{ t('competitions.printable') }}
        </RouterLink>
        <template v-if="isAdmin">
          <button v-if="competition.status === 'open'" type="button" class="btn" data-test="close" @click="action.run(() => competitions.transition('close'), { toast: true })">
            {{ t('competitions.close') }}
          </button>
          <button v-if="competition.status === 'closed'" type="button" class="btn" data-test="reopen" @click="action.run(() => competitions.transition('reopen'), { toast: true })">
            {{ t('competitions.reopen') }}
          </button>
          <button v-if="competition.status !== 'published'" type="button" class="btn btn--primary" data-test="publish" @click="publishOpen = true">
            {{ t('competitions.publish') }}
          </button>
          <button v-if="competition.status !== 'published'" type="button" class="btn" data-test="edit" @click="editing = !editing">
            {{ t('competitions.settings') }}
          </button>
          <button v-if="competition.entries_count === 0" type="button" class="btn btn--danger" data-test="delete" @click="deleteOpen = true">
            {{ t('common.delete') }}
          </button>
        </template>
      </div>
      <ErrorBanner :error="action.error.value" />

      <CompetitionForm
        v-if="editing"
        :initial="competition"
        :courses="courses.courses"
        :default-allowance="competition.allowance_pct"
        :busy="action.loading.value"
        @submit="save"
        @cancel="editing = false"
      />

      <LeaderboardPanel
        :leaderboard="competitions.leaderboard"
        :divisions="competition.divisions"
        :type="competitions.leaderboardType"
        :division-id="competitions.divisionId"
        @change="changeBoard"
        @select="openScorecard"
      />
      <SharePanel v-if="isAdmin && competition.status === 'published'" />

      <ConfirmDialog
        :open="publishOpen"
        :title="t('competitions.publishTitle')"
        :message="t('competitions.publishBody')"
        :confirm-label="t('competitions.publish')"
        @confirm="publish"
        @cancel="publishOpen = false"
      />
      <ConfirmDialog
        :open="deleteOpen"
        :title="t('competitions.deleteTitle')"
        :message="t('competitions.deleteBody')"
        danger
        @confirm="remove"
        @cancel="deleteOpen = false"
      />
    </template>
  </section>
</template>
