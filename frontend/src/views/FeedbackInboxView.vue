<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { adminFeedbackApi } from '../api/endpoints/feedback'
import type { AdminFeedbackFilters, AdminFeedbackItem, FeedbackCategory, FeedbackStatus } from '../api/types'
import ErrorBanner from '../components/ErrorBanner.vue'
import { useAsync } from '../composables/useAsync'
import { useLocaleFormat } from '../composables/useLocaleFormat'
import { csvFilename, toCsv } from '../lib/dashboard'
import { downloadBlob } from '../lib/download'
import { normalizeCountry, REGIONS } from '../lib/regions'
import { useAuthStore } from '../stores/auth'

/** Platform feedback inbox: filter across clubs and triage (admins); support staff read only. */
const { t } = useI18n()
const fmt = useLocaleFormat()
const auth = useAuthStore()
const list = useAsync()
const save = useAsync()

const CATEGORIES: FeedbackCategory[] = ['bug', 'feature_request', 'accuracy', 'billing', 'other']
const STATUSES: FeedbackStatus[] = ['new', 'triaged', 'planned', 'done', 'wont_fix']
const filters = reactive({ region: '', country: '', rating: '', category: '', status: '', from: '', to: '' })
const items = ref<AdminFeedbackItem[]>([])
const cursor = ref<string | null>(null)
const drafts = reactive<Record<string, { status: FeedbackStatus; note: string }>>({})
const canTriage = computed(() => auth.isPlatformAdmin)

function query(): AdminFeedbackFilters {
  return {
    region: filters.region || undefined,
    country: normalizeCountry(filters.country) ?? undefined,
    rating: filters.rating ? Number(filters.rating) : undefined,
    category: (filters.category || undefined) as FeedbackCategory | undefined,
    status: (filters.status || undefined) as FeedbackStatus | undefined,
    from: filters.from || undefined,
    to: filters.to || undefined,
    limit: 50
  }
}

function track(rows: AdminFeedbackItem[]): void {
  for (const row of rows) {
    drafts[row.id] = { status: row.status, note: row.admin_note ?? '' }
  }
}

async function search(): Promise<void> {
  const page = await list.run(() => adminFeedbackApi.list(query()))
  if (page) {
    items.value = page.items
    cursor.value = page.next_cursor
    track(page.items)
  }
}

async function more(): Promise<void> {
  const page = await list.run(() => adminFeedbackApi.list({ ...query(), cursor: cursor.value as string }))
  if (page) {
    items.value = [...items.value, ...page.items]
    cursor.value = page.next_cursor
    track(page.items)
  }
}

async function triage(item: AdminFeedbackItem): Promise<void> {
  const draft = drafts[item.id] as { status: FeedbackStatus; note: string }
  const updated = await save.run(
    () => adminFeedbackApi.update(item.id, { status: draft.status, admin_note: draft.note.trim() || null }),
    { toast: true, success: 'common.saved' }
  )
  if (updated) {
    items.value = items.value.map((i) => (i.id === updated.id ? updated : i))
    track([updated])
  }
}

function exportCsv(): void {
  const header = ['created_at', 'club_name', 'country', 'region', 'rating', 'nps', 'category', 'status', 'comment', 'admin_note', 'route', 'app_version', 'locale']
  const rows = items.value.map((i) => [i.created_at, i.club_name, i.country, i.region, i.rating, i.nps, i.category, i.status, i.comment, i.admin_note, i.route, i.app_version, i.locale])
  downloadBlob(new Blob([toCsv(header, rows)], { type: 'text/csv;charset=utf-8' }), csvFilename(['cardsnap', 'feedback']))
}

onMounted(search)
</script>

<template>
  <section class="page">
    <header class="page__header">
      <h1>{{ t('platform.feedbackInbox') }}</h1>
      <RouterLink class="btn" :to="{ name: 'platform-dashboard' }">← {{ t('platform.title') }}</RouterLink>
    </header>
    <form class="toolbar inbox-filters" data-test="inbox-filters" @submit.prevent="search">
      <label class="field field--inline">
        <span>{{ t('platform.region') }}</span>
        <select v-model="filters.region" data-test="filter-region">
          <option value="">{{ t('common.all') }}</option>
          <option v-for="r in REGIONS" :key="r" :value="r">{{ t(`regions.${r}`) }}</option>
        </select>
      </label>
      <label class="field field--inline">
        <span>{{ t('platform.country') }}</span>
        <input v-model="filters.country" maxlength="2" size="3" data-test="filter-country" />
      </label>
      <label class="field field--inline">
        <span>{{ t('feedback.ratingLabel') }}</span>
        <select v-model="filters.rating" data-test="filter-rating">
          <option value="">{{ t('common.all') }}</option>
          <option v-for="n in 5" :key="n" :value="String(n)">{{ '★'.repeat(n) }}</option>
        </select>
      </label>
      <label class="field field--inline">
        <span>{{ t('feedback.categoryLabel') }}</span>
        <select v-model="filters.category" data-test="filter-category">
          <option value="">{{ t('common.all') }}</option>
          <option v-for="c in CATEGORIES" :key="c" :value="c">{{ t(`feedbackCategory.${c}`) }}</option>
        </select>
      </label>
      <label class="field field--inline">
        <span>{{ t('common.status') }}</span>
        <select v-model="filters.status" data-test="filter-status">
          <option value="">{{ t('common.all') }}</option>
          <option v-for="s in STATUSES" :key="s" :value="s">{{ t(`feedbackStatus.${s}`) }}</option>
        </select>
      </label>
      <label class="field field--inline">
        <span>{{ t('common.from') }}</span>
        <input v-model="filters.from" type="date" data-test="filter-from" />
      </label>
      <label class="field field--inline">
        <span>{{ t('common.to') }}</span>
        <input v-model="filters.to" type="date" data-test="filter-to" />
      </label>
      <button type="submit" class="btn btn--primary btn--small" data-test="filter-apply">{{ t('platform.apply') }}</button>
      <button type="button" class="btn btn--small" data-test="export-csv" @click="exportCsv">{{ t('platform.exportCsv') }}</button>
    </form>
    <ErrorBanner :error="list.error.value" />
    <p v-if="!canTriage" class="muted" data-test="read-only">{{ t('platform.readOnly') }}</p>
    <p v-if="!list.loading.value && items.length === 0" class="empty-state">{{ t('feedback.none') }}</p>
    <ul class="list-plain feedback-list" data-test="inbox-list">
      <li v-for="item in items" :key="item.id" class="feedback-item panel">
        <div class="feedback-item__meta">
          <span class="stars" :aria-label="t('feedback.ratingValue', item.rating)">{{ '★'.repeat(item.rating) }}{{ '☆'.repeat(5 - item.rating) }}</span>
          <span v-if="item.nps !== null" class="badge badge--info">{{ t('feedback.npsValue', { n: item.nps }) }}</span>
          <span class="badge">{{ t(`feedbackCategory.${item.category}`) }}</span>
          <RouterLink :to="{ name: 'platform-club', params: { clubId: item.club_id } }">{{ item.club_name }}</RouterLink>
          <span class="muted">{{ item.country }} · {{ t(`regions.${item.region}`) }} · {{ fmt.dateTime(item.created_at) }}</span>
        </div>
        <p v-if="item.comment" class="feedback-item__comment">{{ item.comment }}</p>
        <p class="muted small">{{ t('feedback.contextLine', { route: item.route ?? '–', version: item.app_version ?? '–', locale: item.locale ?? '–' }) }}</p>
        <form v-if="canTriage && drafts[item.id]" class="inline-form" :data-test="`triage-${item.id}`" @submit.prevent="triage(item)">
          <label class="field field--inline">
            <span>{{ t('common.status') }}</span>
            <select v-model="drafts[item.id]!.status" :data-test="`status-${item.id}`">
              <option v-for="s in STATUSES" :key="s" :value="s">{{ t(`feedbackStatus.${s}`) }}</option>
            </select>
          </label>
          <label class="field">
            <span>{{ t('feedback.adminNote') }}</span>
            <textarea v-model="drafts[item.id]!.note" rows="2" maxlength="2000" :data-test="`note-${item.id}`" />
          </label>
          <button type="submit" class="btn btn--small btn--primary" :disabled="save.loading.value">{{ t('common.save') }}</button>
        </form>
        <p v-else-if="item.admin_note" class="muted">{{ t('feedback.adminNote') }}: {{ item.admin_note }}</p>
      </li>
    </ul>
    <button v-if="cursor" type="button" class="btn" data-test="load-more" @click="more">{{ t('common.loadMore') }}</button>
  </section>
</template>
