<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import { useFeedbackStore } from '../stores/feedback'

const { t } = useI18n()
const feedback = useFeedbackStore()
</script>

<template>
  <aside v-if="feedback.promptVisible" class="alert alert--info feedback-prompt" role="status" data-test="feedback-prompt">
    <span>{{ t('feedback.promptText') }}</span>
    <button type="button" class="btn btn--small btn--primary" data-test="feedback-prompt-open" @click="feedback.openDialog()">
      {{ t('feedback.promptAction') }}
    </button>
    <button type="button" class="btn btn--small btn--ghost" data-test="feedback-prompt-dismiss" @click="feedback.dismissPrompt()">
      {{ t('feedback.promptDismiss') }}
    </button>
  </aside>
</template>
