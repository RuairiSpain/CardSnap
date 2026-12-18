<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute } from 'vue-router'
import type { GolferGender } from '../api/types'
import ConfirmDialog from '../components/ConfirmDialog.vue'
import ErrorBanner from '../components/ErrorBanner.vue'
import HandicapChart from '../components/HandicapChart.vue'
import { useAsync } from '../composables/useAsync'
import { useLocaleFormat } from '../composables/useLocaleFormat'
import { todayIso } from '../lib/format'
import { parseHandicap } from '../lib/handicap'
import { useClubStore } from '../stores/club'
import { useGolfersStore } from '../stores/golfers'
import { useUiStore } from '../stores/ui'

const { t } = useI18n()
const route = useRoute()
const club = useClubStore()
const golfers = useGolfersStore()
const ui = useUiStore()
const fmt = useLocaleFormat()
const page = useAsync()
const action = useAsync()

const golferId = String(route.params.golferId)
const clubId = computed(() => club.currentClubId as string)
const isAdmin = computed(() => club.hasRole('admin'))
const golfer = computed(() => golfers.current)
const editable = computed(() => isAdmin.value && !golfer.value?.erased)

const editing = ref(false)
const form = ref({
  display_name: '',
  first_name: '',
  last_name: '',
  membership_number: '',
  gender: 'unspecified' as GolferGender,
  email: '',
  home_club_name: '',
  active: true
})
const newAlias = ref('')
const newHi = ref('')
const newHiDate = ref(todayIso(club.timezone))
const newHiNote = ref('')
const eraseOpen = ref(false)

function startEdit(): void {
  const g = golfer.value
  if (!g) {
    return
  }
  form.value = {
    display_name: g.display_name,
    first_name: g.first_name ?? '',
    last_name: g.last_name ?? '',
    membership_number: g.membership_number ?? '',
    gender: g.gender ?? 'unspecified',
    email: g.email ?? '',
    home_club_name: g.home_club_name ?? '',
    active: g.active
  }
  editing.value = true
}

async function saveProfile(): Promise<void> {
  const f = form.value
  const ok = await action.run(
    async () => {
      await golfers.update({
        display_name: f.display_name.trim(),
        first_name: f.first_name.trim() || null,
        last_name: f.last_name.trim() || null,
        membership_number: f.membership_number.trim() || null,
        gender: f.gender,
        email: f.email.trim() || null,
        home_club_name: f.home_club_name.trim() || null,
        active: f.active
      })
      return true
    },
    { toast: true, success: 'common.saved' }
  )
  if (ok) {
    editing.value = false
  }
}

async function addAlias(): Promise<void> {
  const value = newAlias.value.trim()
  if (!value) {
    return
  }
  const ok = await action.run(async () => {
    await golfers.addAlias(value)
    return true
  }, { toast: true })
  if (ok) {
    newAlias.value = ''
  }
}

async function addHistory(): Promise<void> {
  const hi = parseHandicap(newHi.value)
  if (hi === null) {
    ui.notify('golfers.invalidHandicap', 'error')
    return
  }
  const ok = await action.run(
    async () => {
      await golfers.addHistory({ handicap_index: hi, effective_date: newHiDate.value, note: newHiNote.value.trim() || null })
      return true
    },
    { toast: true, success: 'common.saved' }
  )
  if (ok) {
    newHi.value = ''
    newHiNote.value = ''
  }
}

async function erase(): Promise<void> {
  eraseOpen.value = false
  await action.run(() => golfers.erase(), { toast: true, success: 'golfers.erasedToast' })
}

onMounted(() => page.run(() => golfers.open(golferId)))
</script>

<template>
  <section class="page">
    <header class="page__header">
      <RouterLink :to="{ name: 'golfers', params: { clubId } }" class="btn btn--ghost">← {{ t('nav.golfers') }}</RouterLink>
      <h1>{{ golfer?.display_name ?? t('golfers.detailTitle') }}</h1>
    </header>
    <ErrorBanner :error="page.error.value" />
    <template v-if="golfer">
      <p v-if="golfer.erased" class="alert alert--info" data-test="erased-banner">{{ t('golfers.erasedBanner') }}</p>

      <section class="panel">
        <h2>{{ t('golfers.profile') }}</h2>
        <dl v-if="!editing" class="stats">
          <div><dt>{{ t('golfers.hi') }}</dt><dd data-test="current-hi">{{ fmt.handicap(golfer.handicap_index) }}</dd></div>
          <div><dt>{{ t('golfers.membershipNumber') }}</dt><dd>{{ golfer.membership_number ?? '–' }}</dd></div>
          <div><dt>{{ t('golfers.firstName') }}</dt><dd>{{ golfer.first_name ?? '–' }}</dd></div>
          <div><dt>{{ t('golfers.lastName') }}</dt><dd>{{ golfer.last_name ?? '–' }}</dd></div>
          <div><dt>{{ t('golfers.gender') }}</dt><dd>{{ golfer.gender ? t(`gender.${golfer.gender}`) : '–' }}</dd></div>
          <div><dt>{{ t('common.email') }}</dt><dd>{{ golfer.email ?? '–' }}</dd></div>
          <div><dt>{{ t('golfers.homeClub') }}</dt><dd>{{ golfer.home_club_name ?? '–' }}</dd></div>
          <div><dt>{{ t('common.status') }}</dt><dd>{{ golfer.active ? t('golfers.active') : t('golfers.inactive') }}</dd></div>
        </dl>
        <form v-else class="form-grid" data-test="profile-form" @submit.prevent="saveProfile">
          <label class="field"><span>{{ t('golfers.displayName') }}</span><input v-model="form.display_name" type="text" required maxlength="120" /></label>
          <label class="field"><span>{{ t('golfers.firstName') }}</span><input v-model="form.first_name" type="text" maxlength="60" /></label>
          <label class="field"><span>{{ t('golfers.lastName') }}</span><input v-model="form.last_name" type="text" maxlength="60" /></label>
          <label class="field"><span>{{ t('golfers.membershipNumber') }}</span><input v-model="form.membership_number" type="text" maxlength="40" /></label>
          <label class="field">
            <span>{{ t('golfers.gender') }}</span>
            <select v-model="form.gender">
              <option value="male">{{ t('gender.male') }}</option>
              <option value="female">{{ t('gender.female') }}</option>
              <option value="unspecified">{{ t('gender.unspecified') }}</option>
            </select>
          </label>
          <label class="field"><span>{{ t('common.email') }}</span><input v-model="form.email" type="email" /></label>
          <label class="field"><span>{{ t('golfers.homeClub') }}</span><input v-model="form.home_club_name" type="text" maxlength="120" /></label>
          <label class="check"><input v-model="form.active" type="checkbox" /> {{ t('golfers.active') }}</label>
          <div class="form-actions">
            <button type="submit" class="btn btn--primary" :disabled="!form.display_name.trim()" data-test="profile-save">{{ t('common.save') }}</button>
            <button type="button" class="btn" @click="editing = false">{{ t('common.cancel') }}</button>
          </div>
        </form>
        <div v-if="editable && !editing" class="form-actions">
          <button type="button" class="btn" data-test="edit-profile" @click="startEdit">{{ t('common.edit') }}</button>
        </div>
      </section>

      <section class="panel">
        <h2>{{ t('golfers.aliases') }}</h2>
        <ul class="list-plain">
          <li v-for="a in golfer.aliases" :key="a.id" data-test="alias">
            {{ a.alias }} <span class="muted">({{ t(`aliasSource.${a.source}`) }})</span>
            <button v-if="editable" type="button" class="btn btn--small" :aria-label="t('golfers.removeAlias', { alias: a.alias })" @click="action.run(() => golfers.removeAlias(a.id), { toast: true })">
              {{ t('common.delete') }}
            </button>
          </li>
        </ul>
        <p v-if="golfer.aliases.length === 0" class="muted">{{ t('golfers.noAliases') }}</p>
        <form v-if="!golfer.erased" class="inline-form" @submit.prevent="addAlias">
          <label class="field">
            <span>{{ t('golfers.newAlias') }}</span>
            <input v-model="newAlias" type="text" maxlength="80" data-test="alias-input" />
          </label>
          <button type="submit" class="btn" :disabled="!newAlias.trim()" data-test="alias-add">{{ t('common.add') }}</button>
        </form>
      </section>

      <section class="panel">
        <h2>{{ t('golfers.handicapHistory') }}</h2>
        <HandicapChart :history="golfers.history" :rounds="golfers.rounds" />
        <div class="table-wrap">
          <table class="table table--compact">
            <thead>
              <tr>
                <th scope="col">{{ t('golfers.effectiveDate') }}</th>
                <th scope="col">{{ t('golfers.hi') }}</th>
                <th scope="col">{{ t('golfers.source') }}</th>
                <th scope="col">{{ t('golfers.note') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="h in golfers.history" :key="h.id">
                <td>{{ fmt.date(h.effective_date) }}</td>
                <td>{{ fmt.handicap(h.handicap_index) }}</td>
                <td>{{ t(`historySource.${h.source}`) }}</td>
                <td>{{ h.note ?? '' }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <form v-if="editable" class="inline-form" data-test="history-form" @submit.prevent="addHistory">
          <label class="field">
            <span>{{ t('golfers.hi') }}</span>
            <input v-model="newHi" type="text" inputmode="decimal" required :placeholder="t('golfers.hiPlaceholder')" data-test="history-hi" />
          </label>
          <label class="field">
            <span>{{ t('golfers.effectiveDate') }}</span>
            <input v-model="newHiDate" type="date" required />
          </label>
          <label class="field">
            <span>{{ t('golfers.note') }}</span>
            <input v-model="newHiNote" type="text" maxlength="200" />
          </label>
          <button type="submit" class="btn" data-test="history-add">{{ t('common.add') }}</button>
        </form>
      </section>

      <section class="panel">
        <h2>{{ t('golfers.rounds') }}</h2>
        <p v-if="golfers.rounds.length === 0" class="muted">{{ t('golfers.noRounds') }}</p>
        <div v-else class="table-wrap">
          <table class="table table--compact" data-test="rounds-table">
            <thead>
              <tr>
                <th scope="col">{{ t('common.date') }}</th>
                <th scope="col">{{ t('capture.course') }}</th>
                <th scope="col">{{ t('capture.tee') }}</th>
                <th scope="col">{{ t('competitions.gross') }}</th>
                <th scope="col">{{ t('competitions.net') }}</th>
                <th scope="col">{{ t('competitions.points') }}</th>
                <th scope="col">{{ t('validation.ags') }}</th>
                <th scope="col">{{ t('validation.differential') }}</th>
                <th scope="col">{{ t('capture.competition') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="r in golfers.rounds" :key="r.id">
                <td>
                  <RouterLink :to="{ name: 'validation', params: { clubId, scanId: r.scan_id } }">{{ fmt.date(r.played_on) }}</RouterLink>
                </td>
                <td>{{ r.course_name }}</td>
                <td>{{ r.tee_name }}</td>
                <td>{{ r.status === 'ok' ? (r.gross_total ?? '–') : t(`playerStatus.${r.status}`) }}</td>
                <td>{{ r.net_total ?? '–' }}</td>
                <td>{{ r.stableford_points ?? '–' }}</td>
                <td>{{ r.adjusted_gross_score ?? '–' }}</td>
                <td>{{ fmt.decimal1(r.score_differential) }}</td>
                <td>
                  <RouterLink v-if="r.competition_id" :to="{ name: 'competition-detail', params: { clubId, competitionId: r.competition_id } }">
                    {{ t('golfers.viewCompetition') }}
                  </RouterLink>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <button v-if="golfers.roundsCursor" type="button" class="btn" data-test="more-rounds" @click="action.run(() => golfers.loadMoreRounds())">
          {{ t('common.loadMore') }}
        </button>
      </section>

      <section v-if="isAdmin" class="panel" data-test="gdpr">
        <h2>{{ t('golfers.gdpr') }}</h2>
        <div class="form-actions">
          <button type="button" class="btn" data-test="export" @click="action.run(() => golfers.exportData(), { toast: true })">
            {{ t('golfers.export') }}
          </button>
          <button v-if="!golfer.erased" type="button" class="btn btn--danger" data-test="erase" @click="eraseOpen = true">
            {{ t('golfers.erase') }}
          </button>
        </div>
      </section>
      <ConfirmDialog
        :open="eraseOpen"
        :title="t('golfers.eraseTitle')"
        :message="t('golfers.eraseBody')"
        :confirm-label="t('golfers.erase')"
        require-text="ERASE"
        danger
        @confirm="erase"
        @cancel="eraseOpen = false"
      />
    </template>
  </section>
</template>
