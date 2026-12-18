<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter } from 'vue-router'
import { teamApi } from '../api/endpoints/team'
import type { InviteLookup } from '../api/types'
import ErrorBanner from '../components/ErrorBanner.vue'
import { useAsync } from '../composables/useAsync'
import { useLocaleFormat } from '../composables/useLocaleFormat'
import { useAuthStore } from '../stores/auth'

const { t } = useI18n()
const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const fmt = useLocaleFormat()
const lookup = useAsync()
const accept = useAsync()
const invite = ref<InviteLookup | null>(null)
const token = String(route.params.token)

async function signIn(): Promise<void> {
  await router.push({ name: 'sign-in', query: { redirect: `/invite/${token}` } })
}

async function acceptInvite(): Promise<void> {
  const result = await accept.run(async () => {
    const accepted = await teamApi.acceptInvite(token)
    await auth.loadMe()
    return accepted
  })
  if (result) {
    await router.push({ name: 'dashboard', params: { clubId: result.club_id } })
  }
}

onMounted(async () => {
  invite.value = (await lookup.run(() => teamApi.lookupInvite(token))) ?? null
})
</script>

<template>
  <main id="main" class="auth-page">
    <div class="auth-card">
      <h1>{{ t('invite.title') }}</h1>
      <p v-if="lookup.loading.value" role="status">{{ t('common.loading') }}</p>
      <ErrorBanner :error="lookup.error.value" />
      <template v-if="invite">
        <p data-test="invite-summary">
          {{ t('invite.summary', { club: invite.club_name, role: t(`roles.${invite.role}`) }) }}
        </p>
        <p class="muted">{{ t('invite.expires', { date: fmt.dateTime(invite.expires_at) }) }}</p>
        <ErrorBanner :error="accept.error.value" />
        <button
          v-if="auth.authenticated"
          type="button"
          class="btn btn--primary"
          :disabled="accept.loading.value"
          data-test="accept"
          @click="acceptInvite"
        >
          {{ t('invite.accept') }}
        </button>
        <button v-else type="button" class="btn btn--primary" data-test="sign-in-to-accept" @click="signIn">
          {{ t('invite.signInToAccept') }}
        </button>
      </template>
    </div>
  </main>
</template>
