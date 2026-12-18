<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'
import type { CompetitionStatus, CompetitionWrite } from '../api/types'
import CompetitionForm from '../components/CompetitionForm.vue'
import ErrorBanner from '../components/ErrorBanner.vue'
import { useAsync } from '../composables/useAsync'
import { useLocaleFormat } from '../composables/useLocaleFormat'
import { PHASES, seasonYears } from '../lib/competitionFilters'
import { debounce } from '../lib/debounce'
import { useClubStore } from '../stores/club'
import { useCompetitionsStore } from '../stores/competitions'
import { useCoursesStore } from '../stores/courses'

const { t } = useI18n()
const router = useRouter()
const club = useClubStore()
const competitions = useCompetitionsStore()
const courses = useCoursesStore()
const fmt = useLocaleFormat()
const list = useAsync()
const create = useAsync()

const STATUSES: CompetitionStatus[] = ['open', 'closed', 'published']
const YEARS = seasonYears(new Date().getFullYear())
const clubId = computed(() => club.currentClubId as string)
const isAdmin = computed(() => club.hasRole('admin'))
const showCreate = ref(false)
const defaultAllowance = computed(() => club.club?.settings.default_allowance_pct ?? 95)

function load(): Promise<unknown> {
  return list.run(() => competitions.load())
}

const searchLater = debounce(() => void load(), 300)

function onYear(event: Event): void {
  const value = (event.target as HTMLSelectElement).value
  competitions.yearFilter = value ? Number(value) : null
  void load()
}

async function submit(body: CompetitionWrite): Promise<void> {
  const created = await create.run(() => competitions.create(body))
  if (created) {
    showCreate.value = false
    await router.push({ name: 'competition-detail', params: { clubId: clubId.value, competitionId: created.id } })
  }
}

onMounted(async () => {
  await list.run(async () => {
    await competitions.load()
    await courses.ensureLoaded()
  })
})
</script>

<template>
  <section class="page">
    <header class="page__header">
      <h1>{{ t('nav.competitions') }}</h1>
      <button v-if="isAdmin" type="button" class="btn btn--primary" data-test="toggle-create" @click="showCreate = !showCreate">
        {{ t('competitions.create') }}
      </button>
    </header>
    <template v-if="showCreate">
      <ErrorBanner :error="create.error.value" />
      <CompetitionForm
        :initial="null"
        :courses="courses.courses"
        :default-allowance="defaultAllowance"
        :busy="create.loading.value"
        @submit="submit"
        @cancel="showCreate = false"
      />
    </template>

    <div class="toolbar" role="search">
      <label class="field field--inline">
        <span>{{ t('common.status') }}</span>
        <select v-model="competitions.statusFilter" data-test="status-filter" @change="load">
          <option value="">{{ t('common.all') }}</option>
          <optgroup :label="t('competitionPhase.label')">
            <option v-for="p in PHASES" :key="p" :value="p">{{ t(`competitionPhase.${p}`) }}</option>
          </optgroup>
          <optgroup :label="t('common.status')">
            <option v-for="s in STATUSES" :key="s" :value="s">{{ t(`competitionStatus.${s}`) }}</option>
          </optgroup>
        </select>
      </label>
      <label class="field field--inline">
        <span>{{ t('competitionPhase.season') }}</span>
        <select :value="competitions.yearFilter ?? ''" data-test="year-filter" @change="onYear">
          <option value="">{{ t('common.all') }}</option>
          <option v-for="y in YEARS" :key="y" :value="y">{{ y }}</option>
        </select>
      </label>
      <label class="field field--inline">
        <span>{{ t('competitionPhase.search') }}</span>
        <input v-model="competitions.search" type="search" maxlength="120" data-test="competition-search" @input="searchLater.call()" />
      </label>
    </div>
    <ErrorBanner :error="list.error.value" />
    <p v-if="list.loading.value" class="muted" role="status">{{ t('common.loading') }}</p>
    <p v-if="!list.loading.value && competitions.items.length === 0" class="empty-state">{{ t('competitions.empty') }}</p>
    <div v-if="competitions.items.length" class="table-wrap">
      <table class="table" data-test="competitions-table">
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
          <tr v-for="c in competitions.items" :key="c.id">
            <td>
              <RouterLink :to="{ name: 'competition-detail', params: { clubId, competitionId: c.id } }">{{ c.name }}</RouterLink>
            </td>
            <td>{{ fmt.date(c.played_on) }}</td>
            <td>{{ t(`format.${c.format}`) }} · {{ t(`basis.${c.scoring_basis}`) }}</td>
            <td>
              <span class="badge" :class="`badge--${c.status}`">{{ t(`competitionStatus.${c.status}`) }}</span>
              <span v-if="c.phase" class="badge badge--info">{{ t(`competitionPhase.${c.phase}`) }}</span>
            </td>
            <td>{{ fmt.number(c.entries_count) }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <button v-if="competitions.nextCursor" type="button" class="btn" data-test="load-more" @click="list.run(() => competitions.loadMore())">
      {{ t('common.loadMore') }}
    </button>
  </section>
</template>
