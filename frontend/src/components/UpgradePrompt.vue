<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'
import { useClubStore } from '../stores/club'
import { useUiStore } from '../stores/ui'

const { t, te } = useI18n()
const router = useRouter()
const ui = useUiStore()
const club = useClubStore()

const message = computed(() => {
  const prompt = ui.upgrade
  if (!prompt) {
    return ''
  }
  const key = te(`errors.${prompt.code}`) ? `errors.${prompt.code}` : 'errors.subscription_inactive'
  return t(key, { ...prompt.details })
})

const usage = computed(() => {
  const details = ui.upgrade?.details
  return details && typeof details.used_cards === 'number' && typeof details.included_cards === 'number'
    ? t('upgrade.usage', { used: details.used_cards, included: details.included_cards })
    : ''
})

async function viewPlans(): Promise<void> {
  ui.closeUpgrade()
  await router.push({ name: 'billing', params: { clubId: club.currentClubId } })
}
</script>

<template>
  <div v-if="ui.upgrade" class="modal-backdrop">
    <div class="modal" role="alertdialog" aria-modal="true" aria-labelledby="upgrade-title" data-test="upgrade-prompt">
      <h2 id="upgrade-title">{{ t('upgrade.title') }}</h2>
      <p>{{ message }}</p>
      <p v-if="usage">{{ usage }}</p>
      <p v-if="!club.hasRole('owner')">{{ t('upgrade.askOwner') }}</p>
      <div class="modal__actions">
        <button type="button" class="btn" @click="ui.closeUpgrade()">{{ t('common.close') }}</button>
        <button
          v-if="club.hasRole('owner') && club.currentClubId"
          type="button"
          class="btn btn--primary"
          data-test="view-plans"
          @click="viewPlans"
        >
          {{ t('upgrade.viewPlans') }}
        </button>
      </div>
    </div>
  </div>
</template>
