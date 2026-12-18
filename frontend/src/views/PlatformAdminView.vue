<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { adminApi } from '../api/endpoints/admin'
import type { Accuracy, AdminClubSummary } from '../api/types'
import AccuracyReport from '../components/AccuracyReport.vue'
import ConfirmDialog from '../components/ConfirmDialog.vue'
import ErrorBanner from '../components/ErrorBanner.vue'
import { useAsync } from '../composables/useAsync'
import { useLocaleFormat } from '../composables/useLocaleFormat'
import { downloadBlob } from '../lib/download'

const { t } = useI18n()
const fmt = useLocaleFormat()
const list = useAsync()
const action = useAsync()
const analytics = useAsync()

const q = ref('')
const clubs = ref<AdminClubSummary[]>([])
const cursor = ref<string | null>(null)
const target = ref<{ club: AdminClubSummary; kind: 'extend' | 'grant' } | null>(null)
const days = ref(14)
const cards = ref(100)
const reason = ref('')
const from = ref('')
const to = ref('')
const accuracy = ref<Accuracy | null>(null)

async function search(): Promise<void> {
  const page = await list.run(() => adminApi.clubs({ q: q.value.trim() || undefined, limit: 50 }))
  if (page) {
    clubs.value = page.items
    cursor.value = page.next_cursor
  }
}

async function more(): Promise<void> {
  const page = await list.run(() => adminApi.clubs({ q: q.value.trim() || undefined, limit: 50, cursor: cursor.value as string }))
  if (page) {
    clubs.value = [...clubs.value, ...page.items]
    cursor.value = page.next_cursor
  }
}

async function confirmAction(): Promise<void> {
  const current = target.value as { club: AdminClubSummary; kind: 'extend' | 'grant' }
  target.value = null
  const ok = await action.run(
    async () => {
      if (current.kind === 'extend') {
        await adminApi.extendTrial(current.club.id, Number(days.value))
      } else {
        await adminApi.grantCards(current.club.id, Number(cards.value), reason.value.trim())
      }
      return true
    },
    { toast: true, success: 'common.saved' }
  )
  if (ok) {
    reason.value = ''
    await search()
  }
}

async function loadAccuracy(): Promise<void> {
  const result = await analytics.run(() => adminApi.accuracy({ from: from.value || undefined, to: to.value || undefined }))
  if (result) {
    accuracy.value = result
  }
}

async function downloadDataset(): Promise<void> {
  await analytics.run(async () => {
    const blob = await adminApi.evaluationDataset({ from: from.value || undefined, to: to.value || undefined })
    downloadBlob(blob, 'evaluation-dataset.jsonl')
  })
}

onMounted(search)
</script>

<template>
  <section class="page">
    <h1>{{ t('admin.title') }}</h1>
    <form class="panel inline-form" role="search" @submit.prevent="search">
      <label class="field"><span>{{ t('common.search') }}</span><input v-model="q" type="search" data-test="admin-q" /></label>
      <button type="submit" class="btn">{{ t('common.search') }}</button>
    </form>
    <ErrorBanner :error="list.error.value" />
    <ErrorBanner :error="action.error.value" />
    <div class="table-wrap">
      <table class="table" data-test="admin-clubs">
        <thead>
          <tr>
            <th scope="col">{{ t('common.name') }}</th>
            <th scope="col">{{ t('clubs.country') }}</th>
            <th scope="col">{{ t('admin.plan') }}</th>
            <th scope="col">{{ t('common.status') }}</th>
            <th scope="col">{{ t('usage.title') }}</th>
            <th scope="col">{{ t('admin.members') }}</th>
            <th scope="col">{{ t('admin.created') }}</th>
            <th scope="col"><span class="visually-hidden">{{ t('common.actions') }}</span></th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="c in clubs" :key="c.id">
            <td>
              <RouterLink :to="{ name: 'dashboard', params: { clubId: c.id } }">{{ c.name }}</RouterLink>
            </td>
            <td>{{ c.country }}</td>
            <td>{{ t(`plans.${c.plan_code}`) }}</td>
            <td>{{ t(`subscriptionStatus.${c.subscription_status}`) }}</td>
            <td>{{ t('usage.used', { used: fmt.number(c.usage.used_cards), included: fmt.number(c.usage.included_cards) }) }}</td>
            <td>{{ fmt.number(c.members_count) }}</td>
            <td>{{ fmt.date(c.created_at) }}</td>
            <td class="form-actions">
              <button v-if="c.plan_code === 'trial'" type="button" class="btn btn--small" data-test="extend" @click="target = { club: c, kind: 'extend' }">
                {{ t('admin.extendTrial') }}
              </button>
              <button type="button" class="btn btn--small" data-test="grant" @click="target = { club: c, kind: 'grant' }">
                {{ t('admin.grantCards') }}
              </button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
    <button v-if="cursor" type="button" class="btn" data-test="load-more" @click="more">{{ t('common.loadMore') }}</button>

    <section class="panel">
      <h2>{{ t('admin.accuracy') }}</h2>
      <form class="inline-form" @submit.prevent="loadAccuracy">
        <label class="field"><span>{{ t('common.from') }}</span><input v-model="from" type="date" /></label>
        <label class="field"><span>{{ t('common.to') }}</span><input v-model="to" type="date" /></label>
        <button type="submit" class="btn" data-test="admin-accuracy">{{ t('common.apply') }}</button>
        <button type="button" class="btn" data-test="dataset" @click="downloadDataset">{{ t('admin.dataset') }}</button>
      </form>
      <ErrorBanner :error="analytics.error.value" />
      <AccuracyReport v-if="accuracy" :report="accuracy" />
      <table v-if="accuracy?.by_club?.length" class="table table--compact">
        <caption>{{ t('admin.byClub') }}</caption>
        <tbody>
          <tr v-for="row in accuracy.by_club" :key="row.club_id">
            <th scope="row">{{ row.club_name ?? row.club_id }}</th>
            <td>{{ fmt.number(row.total) }}</td>
            <td>{{ fmt.number(row.corrected) }}</td>
          </tr>
        </tbody>
      </table>
    </section>

    <ConfirmDialog
      :open="target !== null"
      :title="target?.kind === 'extend' ? t('admin.extendTrial') : t('admin.grantCards')"
      :message="target ? target.club.name : ''"
      @confirm="confirmAction"
      @cancel="target = null"
    >
      <label v-if="target?.kind === 'extend'" class="field">
        <span>{{ t('admin.days') }}</span>
        <input v-model.number="days" type="number" min="1" max="90" data-test="days" />
      </label>
      <template v-else>
        <label class="field">
          <span>{{ t('admin.cards') }}</span>
          <input v-model.number="cards" type="number" min="1" data-test="cards" />
        </label>
        <label class="field">
          <span>{{ t('admin.reason') }}</span>
          <input v-model="reason" type="text" maxlength="200" data-test="reason" />
        </label>
      </template>
    </ConfirmDialog>
  </section>
</template>
