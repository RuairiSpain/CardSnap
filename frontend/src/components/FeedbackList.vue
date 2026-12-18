<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import type { FeedbackItem } from '../api/types'
import { useLocaleFormat } from '../composables/useLocaleFormat'

/** Feedback cards; comments are rendered as text (never v-html) so user input cannot inject markup. */
defineProps<{ items: (FeedbackItem & { admin_note?: string | null; club_name?: string | null })[]; showClub?: boolean }>()
const { t } = useI18n()
const fmt = useLocaleFormat()
</script>

<template>
  <p v-if="items.length === 0" class="muted">{{ t('feedback.none') }}</p>
  <ul v-else class="list-plain feedback-list" data-test="feedback-list">
    <li v-for="item in items" :key="item.id" class="feedback-item">
      <div class="feedback-item__meta">
        <span class="stars" :aria-label="t('feedback.ratingValue', item.rating)">{{ '★'.repeat(item.rating) }}{{ '☆'.repeat(5 - item.rating) }}</span>
        <span v-if="item.nps !== null" class="badge badge--info">{{ t('feedback.npsValue', { n: item.nps }) }}</span>
        <span class="badge">{{ t(`feedbackCategory.${item.category}`) }}</span>
        <span class="badge" :class="`badge--fb-${item.status}`">{{ t(`feedbackStatus.${item.status}`) }}</span>
        <span v-if="showClub && item.club_name" class="muted">{{ item.club_name }}</span>
        <span class="muted">{{ fmt.dateTime(item.created_at) }}</span>
      </div>
      <p v-if="item.comment" class="feedback-item__comment">{{ item.comment }}</p>
      <p v-if="item.admin_note" class="feedback-item__note muted">{{ t('feedback.adminNote') }}: {{ item.admin_note }}</p>
    </li>
  </ul>
</template>
