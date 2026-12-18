<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute } from 'vue-router'
import type { FeedbackCategory, Locale } from '../api/types'
import { useAsync } from '../composables/useAsync'
import { useFeedbackStore } from '../stores/feedback'
import ErrorBanner from './ErrorBanner.vue'

const COMMENT_MAX = 2000
const CATEGORIES: FeedbackCategory[] = ['bug', 'feature_request', 'accuracy', 'billing', 'other']
const NPS_SCALE = Array.from({ length: 11 }, (_, i) => i)

const { t, locale } = useI18n()
const route = useRoute()
const feedback = useFeedbackStore()
const action = useAsync()
const dialog = ref<HTMLElement | null>(null)
const rating = ref<number | null>(null)
const nps = ref<number | null>(null)
const category = ref<FeedbackCategory>('other')
const comment = ref('')
let opener: HTMLElement | null = null

const remaining = computed(() => COMMENT_MAX - comment.value.length)
const canSubmit = computed(() => rating.value !== null && remaining.value >= 0 && !action.loading.value)
const appVersion = String(import.meta.env.VITE_APP_VERSION ?? '') || null

function reset(): void {
  rating.value = null
  nps.value = null
  category.value = 'other'
  comment.value = ''
  action.error.value = null
}

watch(
  () => feedback.dialogOpen,
  async (open) => {
    if (open) {
      opener = document.activeElement instanceof HTMLElement ? document.activeElement : null
      reset()
      await nextTick()
      dialog.value?.querySelector<HTMLElement>('input, select, textarea, button')?.focus()
    } else {
      opener?.focus()
    }
  }
)

function close(): void {
  feedback.closeDialog()
}

function focusables(): HTMLElement[] {
  return Array.from(dialog.value?.querySelectorAll<HTMLElement>('input, select, textarea, button:not([disabled])') ?? [])
}

function onKeydown(event: KeyboardEvent): void {
  if (event.key === 'Escape') {
    close()
    return
  }
  if (event.key !== 'Tab') {
    return
  }
  const items = focusables()
  const first = items[0]
  const last = items[items.length - 1]
  if (event.shiftKey && document.activeElement === first) {
    event.preventDefault()
    last?.focus()
  } else if (!event.shiftKey && document.activeElement === last) {
    event.preventDefault()
    first?.focus()
  }
}

async function submit(): Promise<void> {
  if (!canSubmit.value) {
    return
  }
  await action.run(
    () =>
      feedback.submit({
        rating: rating.value as number,
        nps: nps.value,
        category: category.value,
        comment: comment.value.trim() || null,
        route: typeof route.name === 'string' ? route.name : null,
        app_version: appVersion,
        locale: String(locale.value) as Locale
      }),
    { success: 'feedback.thanks' }
  )
}
</script>

<template>
  <div v-if="feedback.dialogOpen" class="modal-backdrop" @keydown="onKeydown">
    <div ref="dialog" class="modal feedback-dialog" role="dialog" aria-modal="true" aria-labelledby="feedback-title" data-test="feedback-dialog">
      <h2 id="feedback-title">{{ t('feedback.title') }}</h2>
      <p class="muted">{{ t('feedback.intro') }}</p>
      <form @submit.prevent="submit">
        <fieldset class="stars-input">
          <legend>{{ t('feedback.ratingLabel') }} <span aria-hidden="true">*</span></legend>
          <label v-for="n in 5" :key="n" class="stars-input__star" :class="{ 'is-on': rating !== null && n <= rating }">
            <input v-model="rating" type="radio" name="rating" :value="n" class="visually-hidden" :data-test="`rating-${n}`" required />
            <span aria-hidden="true">★</span>
            <span class="visually-hidden">{{ t('feedback.ratingValue', n) }}</span>
          </label>
        </fieldset>
        <fieldset class="nps-input">
          <legend>{{ t('feedback.npsLabel') }} <span class="muted">({{ t('common.optional') }})</span></legend>
          <div class="nps-input__scale">
            <label v-for="n in NPS_SCALE" :key="n" class="chip chip--toggle" :class="{ 'is-on': nps === n }">
              <input v-model="nps" type="radio" name="nps" :value="n" class="visually-hidden" :data-test="`nps-${n}`" />
              {{ n }}
            </label>
          </div>
          <div class="nps-input__ends muted"><span>{{ t('feedback.npsLow') }}</span><span>{{ t('feedback.npsHigh') }}</span></div>
        </fieldset>
        <label class="field">
          <span>{{ t('feedback.categoryLabel') }}</span>
          <select v-model="category" data-test="feedback-category">
            <option v-for="c in CATEGORIES" :key="c" :value="c">{{ t(`feedbackCategory.${c}`) }}</option>
          </select>
        </label>
        <label class="field">
          <span>{{ t('feedback.commentLabel') }} <span class="muted">({{ t('common.optional') }})</span></span>
          <textarea v-model="comment" rows="5" :maxlength="COMMENT_MAX" aria-describedby="feedback-remaining" data-test="feedback-comment" />
          <small id="feedback-remaining" class="muted" aria-live="polite">{{ t('feedback.remaining', { n: remaining }) }}</small>
        </label>
        <p class="muted small">{{ t('feedback.context') }}</p>
        <ErrorBanner :error="action.error.value" />
        <div class="modal__actions">
          <button type="button" class="btn" data-test="feedback-cancel" @click="close">{{ t('common.cancel') }}</button>
          <button type="submit" class="btn btn--primary" :disabled="!canSubmit" data-test="feedback-submit">{{ t('feedback.send') }}</button>
        </div>
      </form>
    </div>
  </div>
</template>
