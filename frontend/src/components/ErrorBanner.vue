<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { isApiError } from '../api/client'
import { useErrorText } from '../composables/useAsync'

const props = defineProps<{ error: unknown }>()
const { t } = useI18n()
const errors = useErrorText()

const fieldErrors = computed(() => {
  if (!isApiError(props.error)) {
    return []
  }
  const list = props.error.details.errors
  if (!Array.isArray(list)) {
    return []
  }
  return list.map((e: { loc?: unknown[]; path?: string; type?: string; code?: string }) => ({
    where: Array.isArray(e.loc) ? e.loc.filter((p) => p !== 'body').join('.') : (e.path ?? ''),
    what: e.type ?? e.code ?? ''
  }))
})
</script>

<template>
  <div v-if="error" class="alert alert--error" role="alert" data-test="error-banner">
    <p>{{ errors.message(error) }}</p>
    <ul v-if="fieldErrors.length" class="alert__list">
      <li v-for="(item, i) in fieldErrors" :key="i">
        <code>{{ item.where }}</code> {{ item.what }}
      </li>
    </ul>
    <p v-if="errors.requestId(error)" class="alert__ref">{{ t('errors.requestId', { id: errors.requestId(error) }) }}</p>
  </div>
</template>
