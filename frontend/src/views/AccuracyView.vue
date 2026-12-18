<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { analyticsApi } from '../api/endpoints/analytics'
import type { Accuracy } from '../api/types'
import AccuracyReport from '../components/AccuracyReport.vue'
import ErrorBanner from '../components/ErrorBanner.vue'
import { useAsync } from '../composables/useAsync'

const { t } = useI18n()
const { loading, error, run } = useAsync()
const from = ref('')
const to = ref('')
const report = ref<Accuracy | null>(null)

async function load(): Promise<void> {
  const result = await run(() => analyticsApi.accuracy({ from: from.value || undefined, to: to.value || undefined }))
  if (result) {
    report.value = result
  }
}

onMounted(load)
</script>

<template>
  <section class="page">
    <h1>{{ t('nav.accuracy') }}</h1>
    <p class="muted">{{ t('accuracy.hint') }}</p>
    <form class="panel inline-form" @submit.prevent="load">
      <label class="field"><span>{{ t('common.from') }}</span><input v-model="from" type="date" /></label>
      <label class="field"><span>{{ t('common.to') }}</span><input v-model="to" type="date" /></label>
      <button type="submit" class="btn" :disabled="loading" data-test="accuracy-apply">{{ t('common.apply') }}</button>
    </form>
    <ErrorBanner :error="error" />
    <p v-if="loading" class="muted" role="status">{{ t('common.loading') }}</p>
    <AccuracyReport v-if="report" :report="report" />
  </section>
</template>
