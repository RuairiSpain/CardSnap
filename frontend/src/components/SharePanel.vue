<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useAsync } from '../composables/useAsync'
import { useLocaleFormat } from '../composables/useLocaleFormat'
import { SHARE_EXPIRY_DAYS, shareExpiresAt, shareState } from '../lib/share'
import { useCompetitionsStore } from '../stores/competitions'
import { useUiStore } from '../stores/ui'
import ErrorBanner from './ErrorBanner.vue'

/** Public read-only links for a published leaderboard (admins). The link is shown once, then only revocable. */
const { t } = useI18n()
const fmt = useLocaleFormat()
const competitions = useCompetitionsStore()
const ui = useUiStore()
const action = useAsync()
const copied = ref(false)
const expiryDays = ref<number | null>(30)

function create(): Promise<unknown> {
  return action.run(() => competitions.createShare(shareExpiresAt(expiryDays.value, new Date())), { toast: true })
}

async function copy(url: string): Promise<void> {
  try {
    await navigator.clipboard.writeText(url)
    copied.value = true
    ui.notify('share.copied', 'success')
  } catch {
    copied.value = false
  }
}

onMounted(() => action.run(() => competitions.loadShares()))
</script>

<template>
  <section class="panel share-panel" data-test="share-panel">
    <h2>{{ t('share.title') }}</h2>
    <p class="muted">{{ t('share.intro') }}</p>
    <ErrorBanner :error="action.error.value" />
    <div v-if="competitions.lastShare" class="alert alert--ok" data-test="share-new">
      <label class="field">
        <span>{{ t('share.newLink') }}</span>
        <input :value="competitions.lastShare.url" type="url" readonly data-test="share-url" @focus="($event.target as HTMLInputElement).select()" />
      </label>
      <button type="button" class="btn btn--small" data-test="share-copy" @click="copy(competitions.lastShare.url)">{{ t('share.copy') }}</button>
      <p class="muted small">{{ t('share.onceHint') }}</p>
    </div>
    <div class="inline-form">
      <label class="field field--inline">
        <span>{{ t('share.expiry') }}</span>
        <select v-model="expiryDays" data-test="share-expiry">
          <option v-for="days in SHARE_EXPIRY_DAYS" :key="String(days)" :value="days">
            {{ days === null ? t('share.expiryNever') : t('share.expiryDays', { n: days }) }}
          </option>
        </select>
      </label>
      <button type="button" class="btn btn--primary" data-test="share-create" :disabled="action.loading.value" @click="create">
        {{ t('share.create') }}
      </button>
    </div>
    <ul v-if="competitions.shares.length" class="list-plain" data-test="share-list">
      <li v-for="s in competitions.shares" :key="s.id" class="share-item">
        <span>{{ t('share.createdAt', { time: fmt.dateTime(s.created_at) }) }}</span>
        <span class="muted">{{ t('share.views', s.view_count) }}</span>
        <span v-if="s.expires_at && s.active" class="muted">{{ t('share.expiresAt', { time: fmt.dateTime(s.expires_at) }) }}</span>
        <span class="badge" :class="s.active ? 'badge--ok' : 'badge--closed'" :data-test="`share-state-${s.id}`">{{ t(`share.${shareState(s)}`) }}</span>
        <button
          v-if="s.active"
          type="button"
          class="btn btn--small btn--danger"
          :data-test="`share-revoke-${s.id}`"
          @click="action.run(() => competitions.revokeShare(s.id), { toast: true, success: 'share.revokedToast' })"
        >
          {{ t('share.revoke') }}
        </button>
      </li>
    </ul>
  </section>
</template>
