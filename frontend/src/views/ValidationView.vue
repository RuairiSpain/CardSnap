<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter } from 'vue-router'
import type { Competition, ManualRejectReason, PlayerStatus, ScanPlayer, ScoreMode } from '../api/types'
import CellZoom from '../components/CellZoom.vue'
import ConfirmDialog from '../components/ConfirmDialog.vue'
import ErrorBanner from '../components/ErrorBanner.vue'
import GolferPicker from '../components/GolferPicker.vue'
import ReconciliationBadge from '../components/ReconciliationBadge.vue'
import ScanImageOverlay from '../components/ScanImageOverlay.vue'
import ScoreGrid from '../components/ScoreGrid.vue'
import StatusChip from '../components/StatusChip.vue'
import { useAsync } from '../composables/useAsync'
import { useLocaleFormat } from '../composables/useLocaleFormat'
import { usePolling } from '../composables/usePolling'
import { parseHandicap } from '../lib/handicap'
import { useClubStore } from '../stores/club'
import { useCompetitionsStore } from '../stores/competitions'
import { useCoursesStore } from '../stores/courses'
import { useUiStore } from '../stores/ui'
import { useValidationStore } from '../stores/validation'

const { t } = useI18n()
const route = useRoute()
const router = useRouter()
const club = useClubStore()
const courses = useCoursesStore()
const competitionsStore = useCompetitionsStore()
const validation = useValidationStore()
const ui = useUiStore()
const fmt = useLocaleFormat()
const page = useAsync()
const action = useAsync()
const polling = usePolling(() => validation.refresh(), 3000)

const REJECT_REASONS: ManualRejectReason[] = ['illegible', 'duplicate', 'not_a_scorecard', 'other']
const PLAYER_STATUSES: PlayerStatus[] = ['ok', 'no_return', 'disqualified']

const pane = ref<'photo' | 'grid'>('grid')
const rejectOpen = ref(false)
const rejectReason = ref<ManualRejectReason>('illegible')
const rejectNote = ref('')
const deleteOpen = ref(false)
const competitions = ref<Competition[]>([])
const hiInputs = ref<Record<number, string>>({})

const scan = computed(() => validation.scan)
const clubId = computed(() => club.currentClubId as string)
const scanId = computed(() => String(route.params.scanId))
const course = computed(() => courses.byId(scan.value?.course_id))
const holes = computed(() => {
  const s = scan.value
  if (!s) {
    return []
  }
  const start = s.holes_played === 9 && s.nine === 'back' ? 10 : 1
  return Array.from({ length: s.holes_played }, (_, i) => start + i)
})
const canReprocess = computed(() => {
  const s = scan.value
  return (
    !!s &&
    !s.image_deleted &&
    (s.status === 'needs_review' || s.status === 'failed' || (s.status === 'rejected' && !s.rejected_reason?.startsWith('quality_')))
  )
})
const canReopen = computed(() => scan.value?.status === 'approved' || scan.value?.status === 'auto_approved')
const canReject = computed(() => ['uploaded', 'needs_review', 'failed'].includes(scan.value?.status ?? ''))
const canDelete = computed(() => club.hasRole('admin') && !canReopen.value && !!scan.value)
const generalWarnings = computed(() => scan.value?.warnings ?? [])

function playerLabel(player: ScanPlayer): string {
  return player.golfer?.display_name ?? player.name_text ?? t('validation.playerN', { n: player.position })
}

function blockerText(code: string, position?: number): string {
  return position === undefined ? t(`validation.blockers.${code}`) : t(`validation.blockers.${code}`, { n: position })
}

async function load(): Promise<void> {
  await page.run(async () => {
    await validation.load(scanId.value)
    await courses.ensureLoaded()
    competitions.value = await competitionsStore.openCompetitions()
  })
}

function meta(body: Parameters<typeof validation.updateMeta>[0]): Promise<unknown> {
  return action.run(() => validation.updateMeta(body), { toast: true })
}

function onCourse(event: Event): void {
  const value = (event.target as HTMLSelectElement).value
  void meta({ course_id: value || null, tee_id: null })
}

function onSelectChange(key: 'tee_id' | 'competition_id', event: Event): void {
  const value = (event.target as HTMLSelectElement).value || null
  void meta(key === 'tee_id' ? { tee_id: value } : { competition_id: value })
}

function onPlayedOn(event: Event): void {
  void meta({ played_on: (event.target as HTMLInputElement).value || null })
}

function onScoreMode(event: Event): void {
  void meta({ score_mode: (event.target as HTMLSelectElement).value as ScoreMode })
}

function onPlayerStatus(position: number, event: Event): void {
  const status = (event.target as HTMLSelectElement).value as PlayerStatus
  void action.run(() => validation.updatePlayer(position, { status }), { toast: true })
}

function saveHandicap(position: number): void {
  const raw = hiInputs.value[position] ?? ''
  const value = raw.trim() === '' ? null : parseHandicap(raw)
  if (raw.trim() !== '' && value === null) {
    ui.notify('validation.invalidHandicap', 'error')
    return
  }
  void action.run(() => validation.updatePlayer(position, { handicap_index: value }), { toast: true })
}

function link(position: number, golferId: string | null): void {
  void action.run(() => validation.linkGolfer(position, golferId), { toast: true })
}

function createGolfer(position: number, name: string): void {
  void action.run(() => validation.createAndLinkGolfer(position, name), { toast: true, success: 'validation.golferCreated' })
}

function onCellInput(cellId: string, value: string): void {
  validation.setCellValue(cellId, value)
}

async function approve(): Promise<void> {
  await action.run(() => validation.approve(), { toast: true, success: 'validation.approved' })
}

async function reject(): Promise<void> {
  rejectOpen.value = false
  await action.run(() => validation.reject(rejectReason.value, rejectNote.value.trim() || null), {
    toast: true,
    success: 'validation.rejected'
  })
}

async function reprocess(): Promise<void> {
  await action.run(() => validation.reprocess(), { toast: true, success: 'validation.reprocessing' })
}

async function reopen(): Promise<void> {
  await action.run(() => validation.reopen(), { toast: true })
}

async function remove(): Promise<void> {
  deleteOpen.value = false
  const ok = await action.run(async () => {
    await validation.remove()
    return true
  }, { toast: true })
  if (ok) {
    await router.push({ name: 'scans', params: { clubId: clubId.value } })
  }
}

watch(
  () => validation.isProcessing,
  (processing) => (processing ? polling.start() : polling.stop()),
  { immediate: true }
)
watch(scanId, load)
onMounted(load)
onBeforeUnmount(() => validation.reset())
</script>

<template>
  <section class="page page--wide validation">
    <header class="page__header">
      <RouterLink :to="{ name: 'scans', params: { clubId } }" class="btn btn--ghost">← {{ t('validation.backToQueue') }}</RouterLink>
      <h1>{{ t('validation.title') }}</h1>
      <StatusChip v-if="scan" :status="scan.status" />
      <span v-if="validation.saving" class="muted" role="status">{{ t('validation.saving') }}</span>
    </header>
    <ErrorBanner :error="page.error.value" />
    <p v-if="page.loading.value && !scan" class="muted" role="status">{{ t('common.loading') }}</p>

    <template v-if="scan">
      <p v-if="validation.isProcessing" class="alert alert--info" role="status" data-test="processing">{{ t('validation.processing') }}</p>
      <p v-if="scan.template_status === 'draft'" class="alert alert--warn">
        {{ t('validation.templateDraft', { version: scan.template_version }) }}
      </p>
      <p v-if="scan.rejected_reason" class="alert alert--error">{{ t(`rejectReason.${scan.rejected_reason}`) }}</p>
      <p v-if="scan.error_code" class="alert alert--error">{{ t('validation.failed', { code: scan.error_code }) }}</p>
      <p v-if="scan.duplicate_of_scan_id" class="alert alert--warn">
        {{ t('validation.duplicateOf') }}
        <RouterLink :to="{ name: 'validation', params: { clubId, scanId: scan.duplicate_of_scan_id } }">
          {{ t('validation.openDuplicate') }}
        </RouterLink>
      </p>
      <ul v-if="generalWarnings.length" class="alert alert--warn list-plain" data-test="warnings">
        <li v-for="(w, i) in generalWarnings" :key="i">
          {{ t(`warnings.${w.code}`) }}
          <template v-if="w.player_position"> · {{ t('validation.playerN', { n: w.player_position }) }}</template>
        </li>
      </ul>

      <form class="panel form-grid" @submit.prevent>
        <label class="field">
          <span>{{ t('capture.course') }}</span>
          <select :value="scan.course_id ?? ''" :disabled="!validation.editable" data-test="meta-course" @change="onCourse">
            <option value="">{{ t('common.none') }}</option>
            <option v-for="c in courses.courses" :key="c.id" :value="c.id">{{ c.name }}</option>
          </select>
        </label>
        <label class="field">
          <span>{{ t('capture.tee') }}</span>
          <select :value="scan.tee_id ?? ''" :disabled="!validation.editable || !course" data-test="meta-tee" @change="onSelectChange('tee_id', $event)">
            <option value="">{{ t('common.none') }}</option>
            <option v-for="tee in course?.tees ?? []" :key="tee.id" :value="tee.id">{{ tee.name }}</option>
          </select>
        </label>
        <label class="field">
          <span>{{ t('capture.competition') }}</span>
          <select :value="scan.competition_id ?? ''" :disabled="!validation.editable" data-test="meta-competition" @change="onSelectChange('competition_id', $event)">
            <option value="">{{ t('common.none') }}</option>
            <option v-for="c in competitions" :key="c.id" :value="c.id">{{ c.name }}</option>
          </select>
        </label>
        <label class="field">
          <span>{{ t('capture.playedOn') }}</span>
          <input type="date" :value="scan.played_on ?? ''" :disabled="!validation.editable" data-test="meta-date" @change="onPlayedOn" />
        </label>
        <label class="field">
          <span>{{ t('capture.scoreMode') }}</span>
          <select :value="scan.score_mode" :disabled="!validation.editable" data-test="meta-mode" @change="onScoreMode">
            <option value="gross">{{ t('scoreMode.gross') }}</option>
            <option value="stableford_points">{{ t('scoreMode.stableford_points') }}</option>
          </select>
        </label>
      </form>

      <div class="pane-toggle" role="tablist" :aria-label="t('validation.paneToggle')">
        <button type="button" role="tab" :aria-selected="pane === 'photo'" class="btn btn--small" data-test="pane-photo" @click="pane = 'photo'">
          {{ t('validation.photo') }}
        </button>
        <button type="button" role="tab" :aria-selected="pane === 'grid'" class="btn btn--small" data-test="pane-grid" @click="pane = 'grid'">
          {{ t('validation.grid') }}
        </button>
      </div>

      <div class="validation__layout">
        <div class="validation__photo" :class="{ 'is-hidden-mobile': pane !== 'photo' }">
          <ScanImageOverlay
            v-if="scan.image"
            :image="scan.image"
            :cells="scan.cells"
            :focused-cell-id="validation.focusedCellId"
            @select="validation.focus"
          />
          <p v-else class="alert alert--info">{{ t('validation.imageDeleted') }}</p>
        </div>
        <div class="validation__grid" :class="{ 'is-hidden-mobile': pane !== 'grid' }">
          <CellZoom :image="scan.image" :cell="validation.focusedCell" />
          <p class="toolbar">
            <span>{{ t('validation.bandCounts', { red: validation.counts.red, amber: validation.counts.amber, green: validation.counts.green }) }}</span>
            <button
              type="button"
              class="btn btn--small"
              :disabled="validation.flagged.length === 0"
              data-test="next-flagged"
              @click="validation.focusNextFlagged()"
            >
              {{ t('validation.nextFlagged', validation.flagged.length) }}
            </button>
          </p>
          <p class="muted">{{ t('validation.keyboardHelp') }}</p>
          <ScoreGrid
            :players="scan.players"
            :cells="scan.cells"
            :holes="holes"
            :values="validation.pending"
            :invalid="validation.invalid"
            :focused-cell-id="validation.focusedCellId"
            :editable="validation.editable"
            @focus="validation.focus"
            @input="onCellInput"
            @commit="validation.commitCell()"
            @restore="validation.restoreCell"
          />
          <p v-if="Object.keys(validation.invalid).length" class="alert alert--error" role="alert" data-test="invalid-cells">
            {{ t('validation.invalidCells') }}
          </p>

          <article v-for="player in scan.players" :key="player.position" class="panel player" data-test="player-panel">
            <h2>{{ t('validation.playerN', { n: player.position }) }} · {{ playerLabel(player) }}</h2>
            <p v-if="player.name_text" class="muted">{{ t('validation.readAs', { name: player.name_text }) }}</p>
            <GolferPicker :player="player" :disabled="!validation.editable" @link="(id) => link(player.position, id)" @create="(name) => createGolfer(player.position, name)" />
            <div class="form-grid">
              <label class="field">
                <span>{{ t('validation.playerStatus') }}</span>
                <select :value="player.status" :disabled="!validation.editable" data-test="player-status" @change="onPlayerStatus(player.position, $event)">
                  <option v-for="s in PLAYER_STATUSES" :key="s" :value="s">{{ t(`playerStatus.${s}`) }}</option>
                </select>
              </label>
              <label class="field">
                <span>{{ t('validation.manualHi') }}</span>
                <input
                  v-model="hiInputs[player.position]"
                  type="text"
                  inputmode="decimal"
                  :placeholder="fmt.handicap(player.handicap_index)"
                  :disabled="!validation.editable"
                  data-test="manual-hi"
                  @change="saveHandicap(player.position)"
                />
              </label>
            </div>
            <dl class="stats">
              <div><dt>{{ t('golfers.hi') }}</dt><dd>{{ fmt.handicap(player.handicap_index) }}</dd></div>
              <div><dt>{{ t('validation.courseHandicap') }}</dt><dd>{{ player.course_handicap ?? '–' }}</dd></div>
              <div><dt>{{ t('competitions.playingHandicap') }}</dt><dd>{{ player.playing_handicap ?? '–' }}</dd></div>
              <div><dt>{{ t('validation.hcpSource') }}</dt><dd>{{ t(`handicapSource.${player.handicap_source}`) }}</dd></div>
              <div><dt>{{ t('competitions.gross') }}</dt><dd>{{ player.gross_total ?? '–' }}</dd></div>
              <div><dt>{{ t('competitions.net') }}</dt><dd>{{ player.net_total ?? '–' }}</dd></div>
              <div><dt>{{ t('competitions.points') }}</dt><dd>{{ player.points_total ?? '–' }}</dd></div>
              <div><dt>{{ t('validation.ags') }}</dt><dd>{{ player.adjusted_gross_score ?? '–' }}</dd></div>
              <div><dt>{{ t('validation.differential') }}</dt><dd>{{ fmt.decimal1(player.score_differential) }}</dd></div>
              <div v-if="player.marker_signed !== null">
                <dt>{{ t('validation.markerSigned') }}</dt><dd>{{ player.marker_signed ? t('common.yes') : t('common.no') }}</dd>
              </div>
              <div v-if="player.player_signed !== null">
                <dt>{{ t('validation.playerSigned') }}</dt><dd>{{ player.player_signed ? t('common.yes') : t('common.no') }}</dd>
              </div>
            </dl>
            <ReconciliationBadge :player="player" :override-reason="validation.overrides[player.position] ?? ''" />
            <label v-if="player.status === 'ok' && !player.reconciles" class="field">
              <span>{{ t('validation.overrideReason') }}</span>
              <input
                type="text"
                maxlength="200"
                :value="validation.overrides[player.position] ?? ''"
                :disabled="!validation.editable"
                data-test="override"
                @input="validation.setOverride(player.position, ($event.target as HTMLInputElement).value)"
                @change="action.run(() => validation.saveOverride(player.position), { toast: true })"
              />
            </label>
          </article>

          <section class="panel actions" :aria-label="t('validation.actions')">
            <ul v-if="validation.blockers.length && validation.editable" class="list-plain muted" data-test="blockers">
              <li v-for="(b, i) in validation.blockers" :key="i">
                {{ blockerText(b.code, 'position' in b ? b.position : undefined) }}
              </li>
            </ul>
            <div class="form-actions">
              <button
                v-if="validation.editable"
                type="button"
                class="btn btn--primary"
                :disabled="!validation.canApprove || action.loading.value"
                data-test="approve"
                @click="approve"
              >
                {{ t('validation.approve') }}
              </button>
              <button v-if="canReject" type="button" class="btn btn--danger" data-test="reject" @click="rejectOpen = true">
                {{ t('validation.reject') }}
              </button>
              <button v-if="canReprocess" type="button" class="btn" :disabled="action.loading.value" data-test="reprocess" @click="reprocess">
                {{ t('validation.reprocess') }}
              </button>
              <button v-if="canReopen" type="button" class="btn" :disabled="action.loading.value" data-test="reopen" @click="reopen">
                {{ t('validation.reopen') }}
              </button>
              <button v-if="canDelete" type="button" class="btn btn--danger" data-test="delete" @click="deleteOpen = true">
                {{ t('common.delete') }}
              </button>
            </div>
          </section>
        </div>
      </div>

      <ConfirmDialog
        :open="rejectOpen"
        :title="t('validation.rejectTitle')"
        :confirm-label="t('validation.reject')"
        danger
        @confirm="reject"
        @cancel="rejectOpen = false"
      >
        <label class="field">
          <span>{{ t('validation.rejectReason') }}</span>
          <select v-model="rejectReason" data-test="reject-reason">
            <option v-for="r in REJECT_REASONS" :key="r" :value="r">{{ t(`rejectReason.${r}`) }}</option>
          </select>
        </label>
        <label class="field">
          <span>{{ t('validation.rejectNote') }} ({{ t('common.optional') }})</span>
          <textarea v-model="rejectNote" maxlength="500" rows="3" />
        </label>
      </ConfirmDialog>
      <ConfirmDialog
        :open="deleteOpen"
        :title="t('validation.deleteTitle')"
        :message="t('validation.deleteBody')"
        danger
        @confirm="remove"
        @cancel="deleteOpen = false"
      />
    </template>
  </section>
</template>
