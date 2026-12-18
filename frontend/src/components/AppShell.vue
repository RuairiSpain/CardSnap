<script setup lang="ts">
import { watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useAuthStore } from '../stores/auth'
import { useClubStore } from '../stores/club'
import { useFeedbackStore } from '../stores/feedback'
import FeedbackDialog from './FeedbackDialog.vue'
import FeedbackPrompt from './FeedbackPrompt.vue'
import NavBar from './NavBar.vue'
import ToastHost from './ToastHost.vue'
import UpgradePrompt from './UpgradePrompt.vue'

const { t } = useI18n()
const auth = useAuthStore()
const club = useClubStore()
const feedback = useFeedbackStore()

// Once per club visit: maybe show the gentle feedback prompt (after 20 approved scans, at most every 60 days).
watch(
  () => [club.currentClubId, auth.me?.id] as const,
  ([clubId, userId], previous) => {
    if (clubId && userId && clubId !== previous?.[0]) {
      void feedback.checkPrompt(userId)
    }
  },
  { immediate: true }
)
</script>

<template>
  <div class="shell">
    <a class="skip-link" href="#main">{{ t('app.skipToContent') }}</a>
    <NavBar />
    <main id="main" class="shell__main" tabindex="-1">
      <FeedbackPrompt />
      <slot />
    </main>
    <ToastHost />
    <UpgradePrompt />
    <FeedbackDialog />
  </div>
</template>
