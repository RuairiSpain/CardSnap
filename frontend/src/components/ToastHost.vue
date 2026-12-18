<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import { useUiStore } from '../stores/ui'

const { t } = useI18n()
const ui = useUiStore()
</script>

<template>
  <div class="toasts" aria-live="polite">
    <div
      v-for="toast in ui.toasts"
      :key="toast.id"
      class="toast"
      :class="`toast--${toast.kind}`"
      :role="toast.kind === 'error' ? 'alert' : 'status'"
      data-test="toast"
    >
      <p class="toast__text">{{ toast.text ?? t(toast.key, toast.params) }}</p>
      <p v-if="toast.requestId" class="toast__ref">{{ t('errors.requestId', { id: toast.requestId }) }}</p>
      <button type="button" class="btn btn--ghost btn--small" :aria-label="t('common.dismiss')" @click="ui.dismiss(toast.id)">
        <span aria-hidden="true">✕</span>
      </button>
    </div>
  </div>
</template>
