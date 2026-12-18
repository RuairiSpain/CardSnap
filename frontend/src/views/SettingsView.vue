<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import type { CardHandicapMeaning, ClubSettings, Locale, RetentionDays, Units } from '../api/types'
import ErrorBanner from '../components/ErrorBanner.vue'
import { useAsync } from '../composables/useAsync'
import { setLocale, SUPPORTED_LOCALES } from '../i18n'
import { useAuthStore } from '../stores/auth'
import { useClubStore } from '../stores/club'

const { t, locale } = useI18n()
const auth = useAuthStore()
const club = useClubStore()
const profile = useAsync()
const clubSave = useAsync()

const RETENTION: RetentionDays[] = [7, 30, 60, 90, 180, 365]
const MEANINGS: CardHandicapMeaning[] = ['playing_handicap', 'course_handicap', 'handicap_index']

const isAdmin = computed(() => club.hasRole('admin'))
const clubId = computed(() => club.currentClubId as string)
const displayName = ref(auth.me?.display_name ?? '')
const userLocale = ref<Locale>(locale.value as Locale)

interface ClubForm {
  name: string
  country: string
  timezone: string
  default_locale: Locale
  units: Units
  auto_approve_enabled: boolean
  retention_days: RetentionDays
  default_allowance_pct: number
  card_handicap_meaning: CardHandicapMeaning
  monthly_card_cap: string
}

const form = ref<ClubForm | null>(null)

watch(
  () => club.club,
  (c) => {
    form.value = c
      ? {
          name: c.name,
          country: c.country,
          timezone: c.timezone,
          default_locale: c.settings.default_locale,
          units: c.settings.units,
          auto_approve_enabled: c.settings.auto_approve_enabled,
          retention_days: c.settings.retention_days,
          default_allowance_pct: c.settings.default_allowance_pct,
          card_handicap_meaning: c.settings.card_handicap_meaning,
          monthly_card_cap: c.settings.monthly_card_cap === null ? '' : String(c.settings.monthly_card_cap)
        }
      : null
  },
  { immediate: true }
)

async function saveProfile(): Promise<void> {
  setLocale(userLocale.value)
  await profile.run(() => auth.updateProfile({ display_name: displayName.value.trim(), locale: userLocale.value }), {
    toast: true,
    success: 'common.saved'
  })
}

async function saveClub(): Promise<void> {
  const f = form.value as ClubForm
  const cap = f.monthly_card_cap.trim()
  const settings: Partial<Omit<ClubSettings, 'currency'>> = {
    default_locale: f.default_locale,
    units: f.units,
    auto_approve_enabled: f.auto_approve_enabled,
    retention_days: Number(f.retention_days) as RetentionDays,
    default_allowance_pct: Number(f.default_allowance_pct),
    card_handicap_meaning: f.card_handicap_meaning,
    monthly_card_cap: cap === '' ? null : Number(cap)
  }
  await clubSave.run(
    () => club.updateClub({ name: f.name.trim(), country: f.country.trim().toUpperCase(), timezone: f.timezone.trim(), settings }),
    { success: 'common.saved' }
  )
}
</script>

<template>
  <section class="page page--narrow">
    <h1>{{ t('nav.settings') }}</h1>

    <form class="panel stack" data-test="profile-form" @submit.prevent="saveProfile">
      <h2>{{ t('settings.profile') }}</h2>
      <ErrorBanner :error="profile.error.value" />
      <label class="field">
        <span>{{ t('settings.displayName') }}</span>
        <input v-model="displayName" type="text" required maxlength="120" data-test="display-name" />
      </label>
      <label class="field">
        <span>{{ t('app.language') }}</span>
        <select v-model="userLocale" data-test="user-locale">
          <option v-for="code in SUPPORTED_LOCALES" :key="code" :value="code">{{ t(`locales.${code}`) }}</option>
        </select>
      </label>
      <button type="submit" class="btn btn--primary" :disabled="!displayName.trim() || profile.loading.value" data-test="profile-save">
        {{ t('common.save') }}
      </button>
    </form>

    <form v-if="form" class="panel stack" data-test="club-form" @submit.prevent="saveClub">
      <h2>{{ t('settings.club') }}</h2>
      <p v-if="!isAdmin" class="muted" data-test="club-readonly">{{ t('settings.adminOnly') }}</p>
      <ErrorBanner :error="clubSave.error.value" />
      <fieldset :disabled="!isAdmin" class="stack">
        <label class="field"><span>{{ t('clubs.name') }}</span><input v-model="form.name" type="text" required maxlength="120" /></label>
        <label class="field"><span>{{ t('clubs.country') }}</span><input v-model="form.country" type="text" maxlength="2" pattern="[A-Za-z]{2}" /></label>
        <label class="field"><span>{{ t('clubs.timezone') }}</span><input v-model="form.timezone" type="text" /></label>
        <label class="field">
          <span>{{ t('clubs.defaultLocale') }}</span>
          <select v-model="form.default_locale">
            <option v-for="code in SUPPORTED_LOCALES" :key="code" :value="code">{{ t(`locales.${code}`) }}</option>
          </select>
        </label>
        <fieldset class="field">
          <legend>{{ t('clubs.units') }}</legend>
          <label class="check"><input v-model="form.units" type="radio" value="yards" /> {{ t('units.yards') }}</label>
          <label class="check"><input v-model="form.units" type="radio" value="metres" /> {{ t('units.metres') }}</label>
        </fieldset>
        <label class="check">
          <input v-model="form.auto_approve_enabled" type="checkbox" data-test="auto-approve" />
          {{ t('settings.autoApprove') }}
        </label>
        <p class="muted">{{ t('settings.autoApproveHint') }}</p>
        <label class="field">
          <span>{{ t('settings.retention') }}</span>
          <select v-model.number="form.retention_days" data-test="retention">
            <option v-for="d in RETENTION" :key="d" :value="d">{{ t('settings.days', d) }}</option>
          </select>
        </label>
        <label class="field">
          <span>{{ t('settings.allowance') }}</span>
          <input v-model.number="form.default_allowance_pct" type="number" min="0" max="100" />
        </label>
        <label class="field">
          <span>{{ t('settings.cardHandicap') }}</span>
          <select v-model="form.card_handicap_meaning">
            <option v-for="m in MEANINGS" :key="m" :value="m">{{ t(`settings.meaning.${m}`) }}</option>
          </select>
        </label>
        <label class="field">
          <span>{{ t('settings.monthlyCap') }} ({{ t('common.optional') }})</span>
          <input v-model="form.monthly_card_cap" type="number" min="0" data-test="monthly-cap" />
        </label>
        <p class="muted">
          {{ t('settings.currency') }}: {{ club.club?.settings.currency ?? t('settings.currencyUnset') }}
        </p>
        <button type="submit" class="btn btn--primary" :disabled="clubSave.loading.value" data-test="club-save">{{ t('common.save') }}</button>
      </fieldset>
      <p v-if="isAdmin">
        <RouterLink :to="{ name: 'integrations', params: { clubId } }">{{ t('settings.webhooksLink') }}</RouterLink>
      </p>
    </form>
  </section>
</template>
