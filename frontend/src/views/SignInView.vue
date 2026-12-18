<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter } from 'vue-router'
import ErrorBanner from '../components/ErrorBanner.vue'
import LanguageSwitcher from '../components/LanguageSwitcher.vue'
import ToastHost from '../components/ToastHost.vue'
import { useAsync } from '../composables/useAsync'
import { useAuthStore } from '../stores/auth'
import { useBillingStore } from '../stores/billing'

const { t } = useI18n()
const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const billing = useBillingStore()
const { loading, error, run } = useAsync()

const email = ref('')
const platformAdmin = ref(false)

const redirect = computed(() => {
  const value = route.query.redirect
  return typeof value === 'string' && value.startsWith('/') && !value.startsWith('//') ? value : '/'
})

const trialText = computed(() => {
  const offer = billing.trial
  return t('signIn.trialOffer', {
    cards: offer.cards,
    duration: t(`duration.${offer.duration.unit}`, offer.duration.count)
  })
})

async function signIn(): Promise<void> {
  await run(async () => {
    if (auth.mode === 'dev') {
      await auth.login({ email: email.value, platformAdmin: platformAdmin.value })
      await router.replace(redirect.value)
    } else {
      await auth.login({ redirectPath: redirect.value })
    }
  })
}

onMounted(async () => {
  if (auth.authenticated) {
    await router.replace(redirect.value)
    return
  }
  billing.loadPlans().catch(() => undefined)
})
</script>

<template>
  <main id="main" class="auth-page">
    <div class="auth-card">
      <div class="auth-card__top">
        <h1>{{ t('app.name') }}</h1>
        <LanguageSwitcher />
      </div>
      <p class="lead">{{ t('signIn.tagline') }}</p>
      <ErrorBanner :error="error" />
      <form v-if="auth.mode === 'dev'" class="stack" data-test="dev-form" @submit.prevent="signIn">
        <p class="badge badge--warn">{{ t('signIn.devMode') }}</p>
        <label class="field">
          <span>{{ t('common.email') }}</span>
          <input v-model="email" type="email" required autocomplete="email" data-test="dev-email" />
        </label>
        <label class="check">
          <input v-model="platformAdmin" type="checkbox" data-test="dev-platform" />
          {{ t('signIn.devPlatformAdmin') }}
        </label>
        <button type="submit" class="btn btn--primary" :disabled="loading || !email" data-test="sign-in">
          {{ t('signIn.submit') }}
        </button>
      </form>
      <div v-else class="stack">
        <button type="button" class="btn btn--primary" :disabled="loading" data-test="sign-in" @click="signIn">
          {{ t('signIn.submitEntra') }}
        </button>
      </div>
      <p class="muted" data-test="trial-offer">{{ trialText }}</p>
    </div>
    <ToastHost />
  </main>
</template>
