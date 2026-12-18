<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import type { Competition, ScoreModeRequest } from '../api/types'
import ErrorBanner from '../components/ErrorBanner.vue'
import { useAsync } from '../composables/useAsync'
import { useCamera } from '../composables/useCamera'
import { useImageQuality, type AnalyzedCapture } from '../composables/useImageQuality'
import { useLocaleFormat } from '../composables/useLocaleFormat'
import { useOnline } from '../composables/useOnline'
import { todayIso } from '../lib/format'
import { useClubStore } from '../stores/club'
import { useCompetitionsStore } from '../stores/competitions'
import { useCoursesStore } from '../stores/courses'
import { useOfflineQueueStore } from '../stores/offlineQueue'
import { useUiStore } from '../stores/ui'

const { t } = useI18n()
const club = useClubStore()
const courses = useCoursesStore()
const competitions = useCompetitionsStore()
const queue = useOfflineQueueStore()
const ui = useUiStore()
const fmt = useLocaleFormat()
const camera = useCamera()
const quality = useImageQuality()
const online = useOnline()
const { loading, error, run } = useAsync()

const video = ref<HTMLVideoElement | null>(null)
const fileInput = ref<HTMLInputElement | null>(null)
const capture = ref<AnalyzedCapture | null>(null)
const cameraOn = ref(false)
const aspect = ref(1.6)
const openCompetitions = ref<Competition[]>([])

const competitionId = ref('')
const courseId = ref('')
const teeId = ref('')
const playedOn = ref(todayIso(club.timezone))
const scoreMode = ref<ScoreModeRequest>('auto')

const course = computed(() => courses.byId(courseId.value))
const competition = computed(() => openCompetitions.value.find((c) => c.id === competitionId.value))
const guideStyle = computed(() => ({ aspectRatio: String(aspect.value) }))

watch(competitionId, () => {
  const comp = competition.value
  if (comp) {
    courseId.value = comp.course_id
    teeId.value = comp.tee_ids[0] ?? ''
    playedOn.value = comp.played_on
  }
})
watch(courseId, () => {
  if (!course.value?.tees.some((tee) => tee.id === teeId.value)) {
    teeId.value = ''
  }
})

async function startCamera(): Promise<void> {
  cameraOn.value = await camera.start(video.value as HTMLVideoElement)
}

function stopCamera(): void {
  camera.stop()
  cameraOn.value = false
}

function clearCapture(): void {
  if (capture.value) {
    URL.revokeObjectURL(capture.value.previewUrl)
  }
  capture.value = null
}

async function snap(): Promise<void> {
  clearCapture()
  capture.value = await quality.analyze(video.value as HTMLVideoElement)
}

async function onFile(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) {
    return
  }
  clearCapture()
  capture.value = await quality.analyze(file)
  input.value = ''
}

function pickFile(): void {
  fileInput.value?.click()
}

async function usePhoto(): Promise<void> {
  const current = capture.value as AnalyzedCapture
  await run(async () => {
    await queue.enqueue({
      clubId: club.currentClubId as string,
      blob: current.blob,
      width: current.width,
      height: current.height,
      meta: {
        competition_id: competitionId.value || null,
        course_id: courseId.value || null,
        tee_id: teeId.value || null,
        played_on: playedOn.value || null,
        score_mode: scoreMode.value
      }
    })
    clearCapture()
    if (online.value) {
      const result = await queue.flush()
      ui.notify(result.uploaded > 0 ? 'capture.uploaded' : 'capture.queued', result.uploaded > 0 ? 'success' : 'info')
    } else {
      ui.notify('capture.queuedOffline', 'info')
    }
  })
}

onMounted(() =>
  run(async () => {
    await courses.ensureLoaded()
    openCompetitions.value = await competitions.openCompetitions()
  })
)
onBeforeUnmount(clearCapture)
</script>

<template>
  <section class="page">
    <header class="page__header">
      <h1>{{ t('nav.capture') }}</h1>
      <span class="badge" :class="online ? 'badge--ok' : 'badge--warn'" data-test="capture-online">
        {{ online ? t('app.online') : t('app.offline') }}
      </span>
      <span v-if="queue.pendingCount > 0" class="badge badge--info" data-test="capture-queue">
        {{ t('app.queueBadge', queue.pendingCount) }}
      </span>
    </header>
    <ErrorBanner :error="error" />

    <form class="panel form-grid" @submit.prevent>
      <label class="field">
        <span>{{ t('capture.competition') }}</span>
        <select v-model="competitionId" data-test="pick-competition">
          <option value="">{{ t('common.none') }}</option>
          <option v-for="c in openCompetitions" :key="c.id" :value="c.id">{{ c.name }} · {{ fmt.date(c.played_on) }}</option>
        </select>
      </label>
      <label class="field">
        <span>{{ t('capture.course') }}</span>
        <select v-model="courseId" data-test="pick-course">
          <option value="">{{ t('capture.detectCourse') }}</option>
          <option v-for="c in courses.courses" :key="c.id" :value="c.id">{{ c.name }}</option>
        </select>
      </label>
      <label class="field">
        <span>{{ t('capture.tee') }}</span>
        <select v-model="teeId" :disabled="!course" data-test="pick-tee">
          <option value="">{{ t('common.none') }}</option>
          <option v-for="tee in course?.tees ?? []" :key="tee.id" :value="tee.id">{{ tee.name }}</option>
        </select>
      </label>
      <label class="field">
        <span>{{ t('capture.playedOn') }}</span>
        <input v-model="playedOn" type="date" />
      </label>
      <label class="field">
        <span>{{ t('capture.scoreMode') }}</span>
        <select v-model="scoreMode">
          <option value="auto">{{ t('scoreMode.auto') }}</option>
          <option value="gross">{{ t('scoreMode.gross') }}</option>
          <option value="stableford_points">{{ t('scoreMode.stableford_points') }}</option>
        </select>
      </label>
    </form>

    <div class="capture">
      <div v-show="!capture" class="capture__viewport">
        <video ref="video" class="capture__video" playsinline muted :aria-label="t('capture.cameraLabel')" />
        <div v-if="cameraOn" class="capture__guide" :style="guideStyle" aria-hidden="true" />
        <p v-if="!cameraOn" class="capture__hint muted">{{ t('capture.hint') }}</p>
      </div>
      <figure v-if="capture" class="capture__preview" data-test="preview">
        <img :src="capture.previewUrl" :alt="t('capture.previewAlt')" />
        <figcaption>
          <p v-if="capture.quality.blurry" class="alert alert--warn" role="alert" data-test="blur-warning">
            {{ t('capture.blurWarning', { score: fmt.number(capture.quality.blurScore) }) }}
          </p>
          <p v-if="capture.quality.glare" class="alert alert--warn" role="alert" data-test="glare-warning">
            {{ t('capture.glareWarning', { pct: fmt.percent(capture.quality.glareRatio) }) }}
          </p>
          <p v-if="!capture.quality.blurry && !capture.quality.glare" class="alert alert--ok" data-test="quality-ok">
            {{ t('capture.qualityOk') }}
          </p>
        </figcaption>
      </figure>
      <p v-if="camera.error.value" class="alert alert--warn" role="alert" data-test="camera-error">
        {{ t(`errors.${camera.error.value}`) }}
      </p>
      <p v-if="quality.error.value" class="alert alert--error" role="alert">{{ t('errors.image_load_failed') }}</p>

      <div class="form-actions">
        <template v-if="!capture">
          <button v-if="camera.supported && !cameraOn" type="button" class="btn" data-test="start-camera" @click="startCamera">
            {{ t('capture.startCamera') }}
          </button>
          <button v-if="cameraOn" type="button" class="btn btn--primary" :disabled="quality.busy.value" data-test="snap" @click="snap">
            {{ t('capture.snap') }}
          </button>
          <button v-if="cameraOn" type="button" class="btn" data-test="stop-camera" @click="stopCamera">
            {{ t('capture.stopCamera') }}
          </button>
          <button type="button" class="btn" data-test="pick-file" @click="pickFile">{{ t('capture.chooseFile') }}</button>
          <label v-if="cameraOn" class="field field--inline">
            <span>{{ t('capture.aspect') }}</span>
            <input v-model.number="aspect" type="range" min="1.2" max="2" step="0.05" />
          </label>
        </template>
        <template v-else>
          <button type="button" class="btn btn--primary" :disabled="loading" data-test="use-photo" @click="usePhoto">
            {{ t('capture.usePhoto') }}
          </button>
          <button type="button" class="btn" data-test="retake" @click="clearCapture">{{ t('capture.retake') }}</button>
        </template>
        <input
          ref="fileInput"
          class="visually-hidden"
          type="file"
          accept="image/*"
          capture="environment"
          :aria-label="t('capture.chooseFile')"
          data-test="file-input"
          @change="onFile"
        />
      </div>
    </div>
  </section>
</template>
