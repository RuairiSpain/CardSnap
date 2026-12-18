<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'
import type { Role } from '../api/types'
import { useOnline } from '../composables/useOnline'
import { useAuthStore } from '../stores/auth'
import { useClubStore } from '../stores/club'
import { useFeedbackStore } from '../stores/feedback'
import { useOfflineQueueStore } from '../stores/offlineQueue'
import { useUiStore } from '../stores/ui'
import LanguageSwitcher from './LanguageSwitcher.vue'

const { t } = useI18n()
const router = useRouter()
const auth = useAuthStore()
const club = useClubStore()
const queue = useOfflineQueueStore()
const ui = useUiStore()
const feedback = useFeedbackStore()
const online = useOnline()

const NAV: { name: string; key: string; role: Role }[] = [
  { name: 'dashboard', key: 'nav.dashboard', role: 'staff' },
  { name: 'capture', key: 'nav.capture', role: 'staff' },
  { name: 'scans', key: 'nav.scans', role: 'staff' },
  { name: 'courses', key: 'nav.courses', role: 'staff' },
  { name: 'golfers', key: 'nav.golfers', role: 'staff' },
  { name: 'competitions', key: 'nav.competitions', role: 'staff' },
  { name: 'team', key: 'nav.team', role: 'admin' },
  { name: 'billing', key: 'nav.billing', role: 'staff' },
  { name: 'settings', key: 'nav.settings', role: 'staff' },
  { name: 'integrations', key: 'nav.integrations', role: 'admin' },
  { name: 'accuracy', key: 'nav.accuracy', role: 'admin' },
  { name: 'audit', key: 'nav.audit', role: 'admin' }
]

const items = computed(() => (club.currentClubId ? NAV.filter((item) => club.hasRole(item.role)) : []))

async function signOut(): Promise<void> {
  await auth.logout()
  club.reset()
  await router.push({ name: 'sign-in' })
}

function closeNav(): void {
  ui.toggleNav(false)
}
</script>

<template>
  <header class="navbar">
    <div class="navbar__bar">
      <button
        type="button"
        class="btn btn--ghost navbar__toggle"
        :aria-expanded="ui.navOpen ? 'true' : 'false'"
        aria-controls="main-nav"
        :aria-label="t('app.menu')"
        @click="ui.toggleNav()"
      >
        <span aria-hidden="true">☰</span>
      </button>
      <RouterLink class="navbar__brand" :to="{ name: 'home' }">{{ t('app.name') }}</RouterLink>
      <span v-if="club.club" class="navbar__club" data-test="club-name">{{ club.club.name }}</span>
      <span class="navbar__spacer" />
      <span
        class="badge"
        :class="online ? 'badge--ok' : 'badge--warn'"
        role="status"
        data-test="online-status"
      >
        {{ online ? t('app.online') : t('app.offline') }}
      </span>
      <RouterLink
        v-if="queue.pendingCount + queue.failedCount > 0 && club.currentClubId"
        class="badge badge--info"
        data-test="queue-badge"
        :to="{ name: 'scans', params: { clubId: club.currentClubId } }"
      >
        {{ t('app.queueBadge', queue.pendingCount + queue.failedCount) }}
      </RouterLink>
      <LanguageSwitcher />
    </div>
    <nav id="main-nav" class="navbar__nav" :class="{ 'navbar__nav--open': ui.navOpen }" :aria-label="t('nav.main')">
      <ul class="navbar__links">
        <li v-for="item in items" :key="item.name">
          <RouterLink
            :to="{ name: item.name, params: { clubId: club.currentClubId } }"
            class="navbar__link"
            active-class="navbar__link--active"
            @click="closeNav"
          >
            {{ t(item.key) }}
          </RouterLink>
        </li>
      </ul>
      <ul class="navbar__links navbar__links--secondary">
        <li>
          <RouterLink :to="{ name: 'clubs' }" class="navbar__link" @click="closeNav">{{ t('app.switchClub') }}</RouterLink>
        </li>
        <li v-if="club.currentClubId">
          <button type="button" class="btn btn--ghost" data-test="feedback-button" @click="closeNav(); feedback.openDialog()">
            {{ t('feedback.button') }}
          </button>
        </li>
        <li v-if="auth.isPlatformStaff">
          <RouterLink :to="{ name: 'platform-dashboard' }" class="navbar__link" data-test="platform-dashboard-link" @click="closeNav">
            {{ t('platform.navDashboard') }}
          </RouterLink>
        </li>
        <li v-if="auth.isPlatformStaff">
          <RouterLink :to="{ name: 'platform-feedback' }" class="navbar__link" data-test="platform-feedback-link" @click="closeNav">
            {{ t('platform.feedbackInbox') }}
          </RouterLink>
        </li>
        <li v-if="auth.isPlatformAdmin">
          <RouterLink :to="{ name: 'platform-admin' }" class="navbar__link" data-test="platform-link" @click="closeNav">
            {{ t('app.platformAdmin') }}
          </RouterLink>
        </li>
        <li>
          <span v-if="auth.me" class="navbar__user">{{ auth.me.display_name || auth.me.email }}</span>
          <button type="button" class="btn btn--ghost" data-test="sign-out" @click="signOut">{{ t('app.signOut') }}</button>
        </li>
      </ul>
    </nav>
  </header>
</template>
