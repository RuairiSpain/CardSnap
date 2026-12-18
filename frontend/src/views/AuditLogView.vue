<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { analyticsApi } from '../api/endpoints/analytics'
import type { AuditEntry, AuditFilters } from '../api/types'
import ErrorBanner from '../components/ErrorBanner.vue'
import { useAsync } from '../composables/useAsync'
import { useLocaleFormat } from '../composables/useLocaleFormat'

const { t } = useI18n()
const fmt = useLocaleFormat()
const { loading, error, run } = useAsync()

const entityType = ref('')
const entityId = ref('')
const from = ref('')
const to = ref('')
const items = ref<AuditEntry[]>([])
const cursor = ref<string | null>(null)

function filters(next?: string): AuditFilters {
  return {
    entity_type: entityType.value.trim() || undefined,
    entity_id: entityId.value.trim() || undefined,
    from: from.value || undefined,
    to: to.value || undefined,
    limit: 50,
    cursor: next
  }
}

async function load(): Promise<void> {
  const page = await run(() => analyticsApi.auditLog(filters()))
  if (page) {
    items.value = page.items
    cursor.value = page.next_cursor
  }
}

async function more(): Promise<void> {
  const page = await run(() => analyticsApi.auditLog(filters(cursor.value as string)))
  if (page) {
    items.value = [...items.value, ...page.items]
    cursor.value = page.next_cursor
  }
}

onMounted(load)
</script>

<template>
  <section class="page">
    <h1>{{ t('nav.audit') }}</h1>
    <form class="panel inline-form" role="search" @submit.prevent="load">
      <label class="field"><span>{{ t('audit.entityType') }}</span><input v-model="entityType" type="text" data-test="audit-type" /></label>
      <label class="field"><span>{{ t('audit.entityId') }}</span><input v-model="entityId" type="text" /></label>
      <label class="field"><span>{{ t('common.from') }}</span><input v-model="from" type="date" /></label>
      <label class="field"><span>{{ t('common.to') }}</span><input v-model="to" type="date" /></label>
      <button type="submit" class="btn" data-test="audit-search">{{ t('common.search') }}</button>
    </form>
    <ErrorBanner :error="error" />
    <p v-if="loading" class="muted" role="status">{{ t('common.loading') }}</p>
    <p v-if="!loading && items.length === 0" class="empty-state">{{ t('audit.empty') }}</p>
    <div v-if="items.length" class="table-wrap">
      <table class="table table--compact" data-test="audit-table">
        <thead>
          <tr>
            <th scope="col">{{ t('audit.time') }}</th>
            <th scope="col">{{ t('audit.user') }}</th>
            <th scope="col">{{ t('audit.action') }}</th>
            <th scope="col">{{ t('audit.entity') }}</th>
            <th scope="col">{{ t('audit.data') }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="e in items" :key="e.id">
            <td>{{ fmt.dateTime(e.created_at) }}</td>
            <td>{{ e.user_id ? (e.user_email ?? e.user_id) : t('audit.system') }}</td>
            <td><code>{{ e.action }}</code></td>
            <td>{{ e.entity_type }}<template v-if="e.entity_id"> · <code>{{ e.entity_id }}</code></template></td>
            <td>
              <details v-if="Object.keys(e.data).length">
                <summary>{{ t('audit.showData') }}</summary>
                <pre>{{ JSON.stringify(e.data, null, 2) }}</pre>
              </details>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
    <button v-if="cursor" type="button" class="btn" :disabled="loading" data-test="load-more" @click="more">{{ t('common.loadMore') }}</button>
  </section>
</template>
