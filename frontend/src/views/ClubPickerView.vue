<script setup lang="ts">
import { computed, onMounted } from 'vue'
import { useI18n } from 'vue-i18n'
import ErrorBanner from '../components/ErrorBanner.vue'
import { useAsync } from '../composables/useAsync'
import { useAuthStore } from '../stores/auth'
import { useClubStore } from '../stores/club'

const { t } = useI18n()
const auth = useAuthStore()
const club = useClubStore()
const { loading, error, run } = useAsync()

const summaries = computed(() => new Map(club.clubs.map((c) => [c.id, c])))
const memberships = computed(() => auth.me?.memberships ?? [])

onMounted(() => run(() => club.loadClubs()))
</script>

<template>
  <section class="page">
    <header class="page__header">
      <h1>{{ t('clubs.title') }}</h1>
      <RouterLink class="btn btn--primary" :to="{ name: 'club-create' }" data-test="create-club">
        {{ t('clubs.create') }}
      </RouterLink>
    </header>
    <ErrorBanner :error="error" />
    <p v-if="loading" class="muted" role="status">{{ t('common.loading') }}</p>
    <div v-if="memberships.length === 0 && !loading" class="empty-state" data-test="no-clubs">
      <p>{{ t('clubs.empty') }}</p>
    </div>
    <ul class="card-list">
      <li v-for="m in memberships" :key="m.club_id" class="card">
        <RouterLink :to="{ name: 'dashboard', params: { clubId: m.club_id } }" class="card__link" data-test="club-link">
          <strong>{{ m.club_name }}</strong>
          <span class="muted">{{ t(`roles.${m.role}`) }}</span>
          <span v-if="summaries.get(m.club_id)" class="muted">
            {{ t(`plans.${summaries.get(m.club_id)?.plan_code}`) }} ·
            {{ t(`subscriptionStatus.${summaries.get(m.club_id)?.subscription_status}`) }}
          </span>
        </RouterLink>
      </li>
    </ul>
    <p v-if="auth.isPlatformAdmin">
      <RouterLink :to="{ name: 'platform-admin' }">{{ t('app.platformAdmin') }}</RouterLink>
    </p>
  </section>
</template>
