<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import type { Member, Role } from '../api/types'
import ConfirmDialog from '../components/ConfirmDialog.vue'
import ErrorBanner from '../components/ErrorBanner.vue'
import { useAsync } from '../composables/useAsync'
import { useLocaleFormat } from '../composables/useLocaleFormat'
import { assignableRoles } from '../lib/roles'
import { useAuthStore } from '../stores/auth'
import { useClubStore } from '../stores/club'
import { useTeamStore } from '../stores/team'
import { useUiStore } from '../stores/ui'

const { t } = useI18n()
const auth = useAuthStore()
const club = useClubStore()
const team = useTeamStore()
const ui = useUiStore()
const fmt = useLocaleFormat()
const page = useAsync()
const action = useAsync()

const roles = computed(() => assignableRoles(club.role))
const email = ref('')
const role = ref<Role>('staff')
const removing = ref<Member | null>(null)

function canEdit(member: Member): boolean {
  return member.role !== 'owner' || club.role === 'owner'
}

function onRole(member: Member, event: Event): void {
  const next = (event.target as HTMLSelectElement).value as Role
  void action.run(() => team.changeRole(member.id, next), { toast: true, success: 'common.saved' })
}

async function invite(): Promise<void> {
  const created = await action.run(() => team.invite(email.value, role.value), { toast: true })
  if (created) {
    email.value = ''
  }
}

async function copyLink(url: string): Promise<void> {
  try {
    await navigator.clipboard.writeText(url)
    ui.notify('team.copied', 'success')
  } catch {
    ui.notify('team.copyFailed', 'error')
  }
}

async function confirmRemove(): Promise<void> {
  const member = removing.value as Member
  removing.value = null
  await action.run(() => team.removeMember(member.id), { toast: true })
}

onMounted(() => page.run(() => team.load()))
</script>

<template>
  <section class="page">
    <h1>{{ t('nav.team') }}</h1>
    <ErrorBanner :error="page.error.value" />

    <section class="panel">
      <h2>{{ t('team.members') }}</h2>
      <div class="table-wrap">
        <table class="table" data-test="members-table">
          <thead>
            <tr>
              <th scope="col">{{ t('common.name') }}</th>
              <th scope="col">{{ t('common.email') }}</th>
              <th scope="col">{{ t('common.role') }}</th>
              <th scope="col">{{ t('team.joined') }}</th>
              <th scope="col"><span class="visually-hidden">{{ t('common.actions') }}</span></th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="m in team.members" :key="m.id">
              <td>{{ m.display_name }}</td>
              <td>{{ m.email }}</td>
              <td>
                <select
                  v-if="canEdit(m) && roles.length"
                  :value="m.role"
                  :aria-label="t('team.roleFor', { name: m.display_name })"
                  data-test="member-role"
                  @change="onRole(m, $event)"
                >
                  <option v-for="r in roles" :key="r" :value="r">{{ t(`roles.${r}`) }}</option>
                  <option v-if="!roles.includes(m.role)" :value="m.role" disabled>{{ t(`roles.${m.role}`) }}</option>
                </select>
                <span v-else>{{ t(`roles.${m.role}`) }}</span>
              </td>
              <td>{{ fmt.date(m.created_at) }}</td>
              <td>
                <button
                  v-if="canEdit(m) || m.user_id === auth.me?.id"
                  type="button"
                  class="btn btn--small btn--danger"
                  data-test="remove-member"
                  @click="removing = m"
                >
                  {{ m.user_id === auth.me?.id ? t('team.leave') : t('team.remove') }}
                </button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section class="panel">
      <h2>{{ t('team.invites') }}</h2>
      <form class="inline-form" data-test="invite-form" @submit.prevent="invite">
        <label class="field">
          <span>{{ t('common.email') }}</span>
          <input v-model="email" type="email" required data-test="invite-email" />
        </label>
        <label class="field">
          <span>{{ t('common.role') }}</span>
          <select v-model="role">
            <option v-for="r in roles" :key="r" :value="r">{{ t(`roles.${r}`) }}</option>
          </select>
        </label>
        <button type="submit" class="btn btn--primary" :disabled="!email || action.loading.value" data-test="invite-submit">
          {{ t('team.invite') }}
        </button>
      </form>
      <div v-if="team.lastInvite" class="alert alert--ok" role="status" data-test="invite-link">
        <p>{{ t('team.inviteSent', { email: team.lastInvite.invite.email }) }}</p>
        <code>{{ team.lastInvite.accept_url }}</code>
        <button type="button" class="btn btn--small" data-test="copy-link" @click="copyLink((team.lastInvite as { accept_url: string }).accept_url)">
          {{ t('team.copyLink') }}
        </button>
      </div>
      <p v-if="team.invites.length === 0" class="muted">{{ t('team.noInvites') }}</p>
      <ul class="list-plain">
        <li v-for="i in team.invites" :key="i.id" data-test="invite">
          {{ i.email }} · {{ t(`roles.${i.role}`) }}
          <span class="muted">{{ t('team.expires', { date: fmt.dateTime(i.expires_at) }) }}</span>
          <button type="button" class="btn btn--small" data-test="revoke" @click="action.run(() => team.revoke(i.id), { toast: true })">
            {{ t('team.revoke') }}
          </button>
        </li>
      </ul>
    </section>

    <ConfirmDialog
      :open="removing !== null"
      :title="t('team.removeTitle')"
      :message="t('team.removeBody', { name: removing?.display_name ?? '' })"
      danger
      @confirm="confirmRemove"
      @cancel="removing = null"
    />
  </section>
</template>
