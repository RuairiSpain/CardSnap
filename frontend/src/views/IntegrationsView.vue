<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { exportsApi, webhooksApi } from '../api/endpoints/integrations'
import type { WebhookDelivery, WebhookEndpoint, WebhookEventType } from '../api/types'
import ConfirmDialog from '../components/ConfirmDialog.vue'
import ErrorBanner from '../components/ErrorBanner.vue'
import { useAsync } from '../composables/useAsync'
import { useLocaleFormat } from '../composables/useLocaleFormat'
import { downloadBlob } from '../lib/download'
import { useBillingStore } from '../stores/billing'
import { useClubStore } from '../stores/club'

const { t } = useI18n()
const club = useClubStore()
const billing = useBillingStore()
const fmt = useLocaleFormat()
const page = useAsync()
const action = useAsync()
const exporter = useAsync()

const EVENTS: WebhookEventType[] = ['scan.approved', 'scan.rejected', 'competition.published']
const clubId = computed(() => club.currentClubId as string)
const webhooksEnabled = ref<boolean | null>(null)
const endpoints = ref<WebhookEndpoint[]>([])
const deliveries = ref<Record<string, WebhookDelivery[]>>({})
const url = ref('')
const events = ref<WebhookEventType[]>(['scan.approved'])
const secret = ref<string | null>(null)
const deleting = ref<WebhookEndpoint | null>(null)
const from = ref('')
const to = ref('')

function toggleEvent(event: WebhookEventType, checked: boolean): void {
  events.value = checked ? [...events.value, event] : events.value.filter((e) => e !== event)
}

function replace(endpoint: WebhookEndpoint): void {
  endpoints.value = endpoints.value.map((e) => (e.id === endpoint.id ? endpoint : e))
}

async function create(): Promise<void> {
  const created = await action.run(() => webhooksApi.create(url.value.trim(), events.value), { toast: true })
  if (created) {
    endpoints.value = [...endpoints.value, created.endpoint]
    secret.value = created.secret
    url.value = ''
  }
}

async function toggleActive(endpoint: WebhookEndpoint): Promise<void> {
  const updated = await action.run(() => webhooksApi.update(endpoint.id, { active: !endpoint.active }), { toast: true })
  if (updated) {
    replace(updated)
  }
}

async function rotate(endpoint: WebhookEndpoint): Promise<void> {
  const result = await action.run(() => webhooksApi.rotateSecret(endpoint.id), { toast: true })
  if (result) {
    secret.value = result.secret
  }
}

async function loadDeliveries(endpoint: WebhookEndpoint): Promise<void> {
  const result = await action.run(() => webhooksApi.deliveries(endpoint.id, { limit: 20 }), { toast: true })
  if (result) {
    deliveries.value = { ...deliveries.value, [endpoint.id]: result.items }
  }
}

async function confirmDelete(): Promise<void> {
  const endpoint = deleting.value as WebhookEndpoint
  deleting.value = null
  const ok = await action.run(async () => {
    await webhooksApi.remove(endpoint.id)
    return true
  }, { toast: true })
  if (ok) {
    endpoints.value = endpoints.value.filter((e) => e.id !== endpoint.id)
  }
}

async function exportRounds(): Promise<void> {
  await exporter.run(async () => {
    const blob = await exportsApi.roundsCsv({ from: from.value || undefined, to: to.value || undefined })
    downloadBlob(blob, `rounds-${from.value || 'all'}-${to.value || 'all'}.csv`)
  })
}

onMounted(() =>
  page.run(async () => {
    const plans = await billing.loadPlans()
    const plan = plans.find((p) => p.code === club.club?.plan_code)
    webhooksEnabled.value = plan?.webhooks_enabled === true
    if (webhooksEnabled.value) {
      endpoints.value = await webhooksApi.list()
    }
  })
)
</script>

<template>
  <section class="page">
    <h1>{{ t('nav.integrations') }}</h1>
    <ErrorBanner :error="page.error.value" />

    <section class="panel">
      <h2>{{ t('integrations.webhooks') }}</h2>
      <p v-if="webhooksEnabled === false" class="alert alert--info" data-test="webhooks-upgrade">
        {{ t('integrations.webhooksUpgrade') }}
        <RouterLink :to="{ name: 'billing', params: { clubId } }">{{ t('dashboard.seePlans') }}</RouterLink>
      </p>
      <template v-if="webhooksEnabled">
        <ErrorBanner :error="action.error.value" />
        <div v-if="secret" class="alert alert--warn" role="alert" data-test="secret">
          <p>{{ t('integrations.secretOnce') }}</p>
          <code>{{ secret }}</code>
          <button type="button" class="btn btn--small" @click="secret = null">{{ t('common.dismiss') }}</button>
        </div>
        <form class="stack" data-test="webhook-form" @submit.prevent="create">
          <label class="field">
            <span>{{ t('integrations.url') }}</span>
            <input v-model="url" type="url" required pattern="https://.*" placeholder="https://" data-test="webhook-url" />
          </label>
          <fieldset class="field">
            <legend>{{ t('integrations.events') }}</legend>
            <label v-for="e in EVENTS" :key="e" class="check">
              <input type="checkbox" :checked="events.includes(e)" @change="toggleEvent(e, ($event.target as HTMLInputElement).checked)" />
              {{ t(`integrations.eventNames.${e}`) }}
            </label>
          </fieldset>
          <button type="submit" class="btn btn--primary" :disabled="!url.startsWith('https://') || events.length === 0" data-test="webhook-submit">
            {{ t('integrations.addWebhook') }}
          </button>
        </form>
        <p v-if="endpoints.length === 0" class="muted">{{ t('integrations.noWebhooks') }}</p>
        <article v-for="e in endpoints" :key="e.id" class="panel" data-test="webhook">
          <h3><code>{{ e.url }}</code></h3>
          <p class="muted">
            {{ e.events.map((ev) => t(`integrations.eventNames.${ev}`)).join(', ') }} ·
            {{ e.active ? t('integrations.active') : t('integrations.inactive') }} ·
            {{ t('integrations.failures', e.failure_count) }}
          </p>
          <p class="muted">
            {{ t('integrations.lastSuccess', { time: fmt.dateTime(e.last_success_at) }) }} ·
            {{ t('integrations.lastFailure', { time: fmt.dateTime(e.last_failure_at) }) }}
          </p>
          <div class="form-actions">
            <button type="button" class="btn btn--small" data-test="toggle-active" @click="toggleActive(e)">
              {{ e.active ? t('integrations.disable') : t('integrations.enable') }}
            </button>
            <button type="button" class="btn btn--small" data-test="test" @click="action.run(() => webhooksApi.test(e.id), { toast: true, success: 'integrations.testSent' })">
              {{ t('integrations.test') }}
            </button>
            <button type="button" class="btn btn--small" data-test="rotate" @click="rotate(e)">{{ t('integrations.rotate') }}</button>
            <button type="button" class="btn btn--small" data-test="deliveries" @click="loadDeliveries(e)">{{ t('integrations.deliveries') }}</button>
            <button type="button" class="btn btn--small btn--danger" data-test="delete" @click="deleting = e">{{ t('common.delete') }}</button>
          </div>
          <table v-if="deliveries[e.id]" class="table table--compact" data-test="delivery-table">
            <thead>
              <tr>
                <th scope="col">{{ t('common.date') }}</th>
                <th scope="col">{{ t('integrations.event') }}</th>
                <th scope="col">{{ t('common.status') }}</th>
                <th scope="col">{{ t('integrations.attempts') }}</th>
                <th scope="col">{{ t('integrations.httpStatus') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="d in deliveries[e.id]" :key="d.id">
                <td>{{ fmt.dateTime(d.created_at) }}</td>
                <td>{{ t(`integrations.eventNames.${d.event_type}`) }}</td>
                <td>{{ t(`integrations.deliveryStatus.${d.status}`) }}</td>
                <td>{{ d.attempts }}</td>
                <td>{{ d.last_status_code ?? '–' }}</td>
              </tr>
            </tbody>
          </table>
        </article>
      </template>
    </section>

    <section class="panel">
      <h2>{{ t('integrations.exports') }}</h2>
      <p class="muted">{{ t('integrations.roundsHint') }}</p>
      <form class="inline-form" data-test="export-form" @submit.prevent="exportRounds">
        <label class="field"><span>{{ t('common.from') }}</span><input v-model="from" type="date" /></label>
        <label class="field"><span>{{ t('common.to') }}</span><input v-model="to" type="date" /></label>
        <button type="submit" class="btn" :disabled="exporter.loading.value" data-test="export-rounds">{{ t('integrations.exportRounds') }}</button>
      </form>
      <ErrorBanner :error="exporter.error.value" />
    </section>

    <ConfirmDialog
      :open="deleting !== null"
      :title="t('integrations.deleteTitle')"
      :message="t('integrations.deleteBody')"
      danger
      @confirm="confirmDelete"
      @cancel="deleting = null"
    />
  </section>
</template>
