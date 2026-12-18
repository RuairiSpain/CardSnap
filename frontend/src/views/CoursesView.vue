<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'
import ErrorBanner from '../components/ErrorBanner.vue'
import { useAsync } from '../composables/useAsync'
import { defaultHoles } from '../lib/course'
import { useClubStore } from '../stores/club'
import { useCoursesStore } from '../stores/courses'

const { t } = useI18n()
const router = useRouter()
const club = useClubStore()
const courses = useCoursesStore()
const { loading, error, run } = useAsync()
const create = useAsync()

const includeArchived = ref(false)
const name = ref('')
const holesCount = ref<9 | 18>(18)
const clubId = computed(() => club.currentClubId as string)
const isAdmin = computed(() => club.hasRole('admin'))

function load(): Promise<unknown> {
  return run(() => courses.load(includeArchived.value))
}

async function submit(): Promise<void> {
  const course = await create.run(() =>
    courses.create({ name: name.value.trim(), holes_count: holesCount.value, holes: defaultHoles(holesCount.value) })
  )
  if (course) {
    name.value = ''
    await router.push({ name: 'course-editor', params: { clubId: clubId.value, courseId: course.id } })
  }
}

onMounted(load)
</script>

<template>
  <section class="page">
    <header class="page__header">
      <h1>{{ t('nav.courses') }}</h1>
      <label class="check">
        <input v-model="includeArchived" type="checkbox" data-test="include-archived" @change="load" />
        {{ t('courses.includeArchived') }}
      </label>
    </header>
    <ErrorBanner :error="error" />
    <p v-if="loading" class="muted" role="status">{{ t('common.loading') }}</p>
    <p v-if="!loading && courses.courses.length === 0" class="empty-state">{{ t('courses.empty') }}</p>
    <div v-if="courses.courses.length" class="table-wrap">
      <table class="table" data-test="courses-table">
        <thead>
          <tr>
            <th scope="col">{{ t('common.name') }}</th>
            <th scope="col">{{ t('competitions.holes') }}</th>
            <th scope="col">{{ t('competitions.tees') }}</th>
            <th scope="col">{{ t('courses.template') }}</th>
            <th scope="col">{{ t('common.status') }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="course in courses.courses" :key="course.id">
            <td>
              <RouterLink v-if="isAdmin" :to="{ name: 'course-editor', params: { clubId, courseId: course.id } }" data-test="course-link">
                {{ course.name }}
              </RouterLink>
              <span v-else>{{ course.name }}</span>
            </td>
            <td>{{ course.holes_count }}</td>
            <td>{{ course.tees.map((tee) => tee.name).join(', ') || '–' }}</td>
            <td>{{ course.active_template_id ? t('courses.templateActive') : t('courses.templateMissing') }}</td>
            <td>{{ course.archived ? t('courses.archived') : t('courses.active') }}</td>
          </tr>
        </tbody>
      </table>
    </div>

    <form v-if="isAdmin" class="panel inline-form" data-test="course-create" @submit.prevent="submit">
      <h2>{{ t('courses.create') }}</h2>
      <ErrorBanner :error="create.error.value" />
      <label class="field">
        <span>{{ t('common.name') }}</span>
        <input v-model="name" type="text" required maxlength="120" data-test="course-name" />
      </label>
      <label class="field">
        <span>{{ t('competitions.holes') }}</span>
        <select v-model.number="holesCount">
          <option :value="18">18</option>
          <option :value="9">9</option>
        </select>
      </label>
      <button type="submit" class="btn btn--primary" :disabled="create.loading.value || !name.trim()" data-test="course-submit">
        {{ t('common.create') }}
      </button>
    </form>
  </section>
</template>
