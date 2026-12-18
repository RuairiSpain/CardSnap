<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter } from 'vue-router'
import type { CourseHole, Tee, TeeWrite } from '../api/types'
import ConfirmDialog from '../components/ConfirmDialog.vue'
import ErrorBanner from '../components/ErrorBanner.vue'
import HolesTable from '../components/HolesTable.vue'
import TeeEditor from '../components/TeeEditor.vue'
import { useAsync } from '../composables/useAsync'
import { useLocaleFormat } from '../composables/useLocaleFormat'
import { useClubStore } from '../stores/club'
import { useCoursesStore } from '../stores/courses'
import { useTemplatesStore } from '../stores/templates'

const { t } = useI18n()
const route = useRoute()
const router = useRouter()
const club = useClubStore()
const courses = useCoursesStore()
const templates = useTemplatesStore()
const fmt = useLocaleFormat()
const page = useAsync()
const action = useAsync()

const courseId = String(route.params.courseId)
const clubId = computed(() => club.currentClubId as string)
const course = computed(() => courses.current)
const name = ref('')
const editingTee = ref<Tee | null | 'new'>(null)
const deleteTee = ref<Tee | null>(null)
const blankFile = ref<File | null>(null)

async function load(): Promise<void> {
  await page.run(async () => {
    const loaded = await courses.loadOne(courseId)
    name.value = loaded.name
    await templates.loadList(courseId)
  })
}

function rename(): Promise<unknown> {
  return action.run(() => courses.update(courseId, { name: name.value.trim() }), { toast: true, success: 'common.saved' })
}

function toggleArchived(): Promise<unknown> {
  return action.run(() => courses.update(courseId, { archived: !course.value?.archived }), { toast: true })
}

function saveHoles(holes: CourseHole[]): Promise<unknown> {
  return action.run(() => courses.saveHoles(courseId, holes), { toast: true, success: 'common.saved' })
}

async function saveTee(body: TeeWrite): Promise<void> {
  const target = editingTee.value
  const saved = await action.run(
    () => (target && target !== 'new' ? courses.updateTee(courseId, target.id, body) : courses.createTee(courseId, body)),
    { toast: true, success: 'common.saved' }
  )
  if (saved) {
    editingTee.value = null
  }
}

async function confirmDeleteTee(): Promise<void> {
  const tee = deleteTee.value as Tee
  deleteTee.value = null
  const ok = await action.run(async () => {
    await courses.deleteTee(courseId, tee.id)
    return true
  }, { toast: true })
  if (ok) {
    editingTee.value = null
  }
}

function onBlankFile(event: Event): void {
  blankFile.value = (event.target as HTMLInputElement).files?.[0] ?? null
}

async function createTemplate(mode: 'manual' | 'auto'): Promise<void> {
  const file = blankFile.value as File
  const created = await action.run(() => templates.createFromImage(courseId, file, mode), { toast: true })
  if (created) {
    await router.push({ name: 'template-editor', params: { clubId: clubId.value, courseId, templateId: created.id } })
  }
}

onMounted(load)
</script>

<template>
  <section class="page">
    <header class="page__header">
      <RouterLink :to="{ name: 'courses', params: { clubId } }" class="btn btn--ghost">← {{ t('nav.courses') }}</RouterLink>
      <h1>{{ course?.name ?? t('courses.editTitle') }}</h1>
    </header>
    <ErrorBanner :error="page.error.value" />
    <template v-if="course">
      <form class="panel inline-form" @submit.prevent="rename">
        <label class="field">
          <span>{{ t('common.name') }}</span>
          <input v-model="name" type="text" required maxlength="120" data-test="course-rename" />
        </label>
        <button type="submit" class="btn" :disabled="!name.trim()">{{ t('common.save') }}</button>
        <button type="button" class="btn" data-test="toggle-archive" @click="toggleArchived">
          {{ course.archived ? t('courses.unarchive') : t('courses.archive') }}
        </button>
      </form>

      <HolesTable :holes="course.holes" :holes-count="course.holes_count" :editable="true" :busy="action.loading.value" @save="saveHoles" />

      <section class="panel">
        <header class="page__header">
          <h2>{{ t('competitions.tees') }}</h2>
          <button type="button" class="btn" data-test="add-tee" @click="editingTee = 'new'">{{ t('courses.addTee') }}</button>
        </header>
        <div class="table-wrap">
          <table class="table" data-test="tees-table">
            <thead>
              <tr>
                <th scope="col">{{ t('common.name') }}</th>
                <th scope="col">{{ t('courses.gender') }}</th>
                <th scope="col">{{ t('courses.courseRating') }}</th>
                <th scope="col">{{ t('courses.slopeRating') }}</th>
                <th scope="col">{{ t('courses.par') }}</th>
                <th scope="col">{{ t('courses.length') }}</th>
                <th scope="col"><span class="visually-hidden">{{ t('common.actions') }}</span></th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="tee in course.tees" :key="tee.id">
                <td><span class="swatch" :style="{ background: tee.colour }" aria-hidden="true" /> {{ tee.name }}</td>
                <td>{{ t(`teeGender.${tee.gender}`) }}</td>
                <td>{{ fmt.decimal1(tee.course_rating) }}</td>
                <td>{{ tee.slope_rating }}</td>
                <td>{{ tee.par }}</td>
                <td>{{ fmt.length(tee.total_length, tee.length_unit) }}</td>
                <td>
                  <button type="button" class="btn btn--small" data-test="edit-tee" @click="editingTee = tee">{{ t('common.edit') }}</button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <TeeEditor
          v-if="editingTee"
          :key="editingTee === 'new' ? 'new' : editingTee.id"
          :course="course"
          :tee="editingTee === 'new' ? null : editingTee"
          :units="club.units"
          :busy="action.loading.value"
          @save="saveTee"
          @cancel="editingTee = null"
          @remove="deleteTee = editingTee === 'new' ? null : editingTee"
        />
      </section>

      <section class="panel">
        <h2>{{ t('courses.templates') }}</h2>
        <ul class="list-plain">
          <li v-for="tpl in templates.list" :key="tpl.id">
            <RouterLink :to="{ name: 'template-editor', params: { clubId, courseId, templateId: tpl.id } }" data-test="template-link">
              {{ t('template.versionN', { n: tpl.version }) }}
            </RouterLink>
            <span class="badge" :class="`badge--${tpl.status}`">{{ t(`templateStatus.${tpl.status}`) }}</span>
            <span class="muted">{{ t(`templateSource.${tpl.source}`) }} · {{ fmt.dateTime(tpl.created_at) }}</span>
          </li>
        </ul>
        <p v-if="templates.list.length === 0" class="muted">{{ t('courses.noTemplates') }}</p>
        <div class="stack">
          <label class="field">
            <span>{{ t('courses.blankCard') }}</span>
            <input type="file" accept="image/jpeg,image/png" data-test="blank-card" @change="onBlankFile" />
          </label>
          <div class="form-actions">
            <button type="button" class="btn" :disabled="!blankFile || action.loading.value" data-test="create-manual" @click="createTemplate('manual')">
              {{ t('courses.createManualTemplate') }}
            </button>
            <button type="button" class="btn btn--primary" :disabled="!blankFile || action.loading.value" data-test="create-auto" @click="createTemplate('auto')">
              {{ t('courses.createAutoTemplate') }}
            </button>
          </div>
        </div>
      </section>
    </template>

    <ConfirmDialog
      :open="deleteTee !== null"
      :title="t('courses.deleteTeeTitle')"
      :message="t('courses.deleteTeeBody')"
      danger
      @confirm="confirmDeleteTee"
      @cancel="deleteTee = null"
    />
  </section>
</template>
