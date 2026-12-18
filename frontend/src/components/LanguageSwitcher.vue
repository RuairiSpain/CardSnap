<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import type { Locale } from '../api/types'
import { isSupportedLocale, setLocale, SUPPORTED_LOCALES } from '../i18n'
import { useAuthStore } from '../stores/auth'

const { t, locale } = useI18n()
const auth = useAuthStore()

async function onChange(event: Event): Promise<void> {
  const value = (event.target as HTMLSelectElement).value
  if (!isSupportedLocale(value)) {
    return
  }
  setLocale(value)
  if (auth.authenticated && auth.me) {
    try {
      await auth.updateProfile({ locale: value as Locale })
    } catch {
      // the local choice still applies; the profile sync is best-effort
    }
  }
}
</script>

<template>
  <label class="lang-switcher">
    <span class="visually-hidden">{{ t('app.language') }}</span>
    <select :value="locale" data-test="language-select" @change="onChange">
      <option v-for="code in SUPPORTED_LOCALES" :key="code" :value="code">{{ t(`locales.${code}`) }}</option>
    </select>
  </label>
</template>
