<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'
import type { Locale, Units } from '../api/types'
import ErrorBanner from '../components/ErrorBanner.vue'
import { useAsync } from '../composables/useAsync'
import { currentLocale, SUPPORTED_LOCALES } from '../i18n'
import { useBillingStore } from '../stores/billing'
import { useClubStore } from '../stores/club'

const { t, locale } = useI18n()
const router = useRouter()
const club = useClubStore()
const billing = useBillingStore()
const { loading, error, run } = useAsync()

interface CountryOption {
  code: string
  name: string
}

const COUNTRY_CODES = ['ES', 'GB', 'IE', 'FR', 'DE', 'IT', 'PT', 'NL', 'BE', 'SE', 'DK', 'NO', 'FI', 'CH', 'AT', 'US']
const FALLBACK_ZONES = ['Europe/London', 'Europe/Dublin', 'Europe/Madrid', 'Europe/Paris', 'Europe/Berlin', 'Europe/Rome', 'Europe/Lisbon', 'Europe/Amsterdam', 'Europe/Stockholm', 'America/New_York', 'UTC']

function timeZones(): string[] {
  const intl = Intl as unknown as { supportedValuesOf?: (key: string) => string[] }
  return intl.supportedValuesOf ? intl.supportedValuesOf('timeZone') : FALLBACK_ZONES
}

const countries = computed<CountryOption[]>(() => {
  const names = new Intl.DisplayNames([String(locale.value)], { type: 'region' })
  return COUNTRY_CODES.map((code) => ({ code, name: names.of(code) ?? code })).sort((a, b) => a.name.localeCompare(b.name))
})
const zones = timeZones()

const name = ref('')
const country = ref('ES')
const timezone = ref(Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC')
const units = ref<Units>('yards')
const defaultLocale = ref<Locale>(currentLocale())

const trialText = computed(() =>
  t('signIn.trialOffer', {
    cards: billing.trial.cards,
    duration: t(`duration.${billing.trial.duration.unit}`, billing.trial.duration.count)
  })
)

async function submit(): Promise<void> {
  const created = await run(() =>
    club.createClub({
      name: name.value.trim(),
      country: country.value,
      timezone: timezone.value,
      units: units.value,
      default_locale: defaultLocale.value
    })
  )
  if (created) {
    await router.push({ name: 'dashboard', params: { clubId: created.id } })
  }
}

onMounted(() => {
  billing.loadPlans().catch(() => undefined)
})
</script>

<template>
  <section class="page page--narrow">
    <h1>{{ t('clubs.createTitle') }}</h1>
    <p class="lead" data-test="trial-offer">{{ trialText }}</p>
    <ErrorBanner :error="error" />
    <form class="stack" data-test="club-form" @submit.prevent="submit">
      <label class="field">
        <span>{{ t('clubs.name') }}</span>
        <input v-model="name" type="text" required maxlength="120" data-test="club-name" />
      </label>
      <label class="field">
        <span>{{ t('clubs.country') }}</span>
        <select v-model="country">
          <option v-for="c in countries" :key="c.code" :value="c.code">{{ c.name }}</option>
        </select>
      </label>
      <label class="field">
        <span>{{ t('clubs.timezone') }}</span>
        <select v-model="timezone">
          <option v-for="z in zones" :key="z" :value="z">{{ z }}</option>
        </select>
      </label>
      <fieldset class="field">
        <legend>{{ t('clubs.units') }}</legend>
        <label class="check"><input v-model="units" type="radio" value="yards" /> {{ t('units.yards') }}</label>
        <label class="check"><input v-model="units" type="radio" value="metres" /> {{ t('units.metres') }}</label>
      </fieldset>
      <label class="field">
        <span>{{ t('clubs.defaultLocale') }}</span>
        <select v-model="defaultLocale">
          <option v-for="code in SUPPORTED_LOCALES" :key="code" :value="code">{{ t(`locales.${code}`) }}</option>
        </select>
      </label>
      <div class="form-actions">
        <button type="submit" class="btn btn--primary" :disabled="loading || !name.trim()" data-test="club-submit">
          {{ t('clubs.createSubmit') }}
        </button>
        <RouterLink class="btn" :to="{ name: 'clubs' }">{{ t('common.cancel') }}</RouterLink>
      </div>
    </form>
  </section>
</template>
