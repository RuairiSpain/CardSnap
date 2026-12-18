<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter } from 'vue-router'
import type { DashboardClubRow } from '../api/types'
import Breadcrumbs from '../components/Breadcrumbs.vue'
import ClubDrilldown from '../components/ClubDrilldown.vue'
import DashboardKpis from '../components/DashboardKpis.vue'
import DateRangeFilter from '../components/DateRangeFilter.vue'
import ErrorBanner from '../components/ErrorBanner.vue'
import RegionTable from '../components/RegionTable.vue'
import TrendChart from '../components/TrendChart.vue'
import { useAsync } from '../composables/useAsync'
import { useLocaleFormat } from '../composables/useLocaleFormat'
import { breadcrumbs, csvFilename, toCsv, type DateRange, type RangePreset } from '../lib/dashboard'
import { downloadBlob } from '../lib/download'
import { countryName, normalizeCountry } from '../lib/regions'
import { usePlatformDashboardStore } from '../stores/platformDashboard'
import { useUiStore } from '../stores/ui'

/** Platform owner dashboard: Global → Region → Country → Club (one view, the level comes from the route). */
const { t, locale } = useI18n()
const route = useRoute()
const router = useRouter()
const fmt = useLocaleFormat()
const store = usePlatformDashboardStore()
const ui = useUiStore()
const page = useAsync()
const countryInput = ref('')

const LEVELS: Record<string, 'club' | 'country' | 'region'> = {
  'platform-club': 'club',
  'platform-country': 'country',
  'platform-region': 'region'
}
const level = computed(() => LEVELS[String(route.name)] ?? 'global')
const param = (name: string): string => String(route.params[name] ?? '')
const label = (code: string): string => countryName(code, String(locale.value))

const crumbs = computed(() => {
  if (level.value === 'club' && store.club) {
    const c = store.club.club
    return breadcrumbs({ region: c.region, country: c.country, clubId: c.id, clubName: c.name }, label)
  }
  if (level.value === 'country') {
    return breadcrumbs({ region: store.country?.region ?? null, country: param('country') }, label)
  }
  if (level.value === 'region') {
    return breadcrumbs({ region: param('region') }, label)
  }
  return breadcrumbs({}, label)
})

const title = computed(() => {
  switch (level.value) {
    case 'region':
      return t(`regions.${param('region')}`)
    case 'country':
      return label(param('country').toUpperCase())
    case 'club':
      return store.club?.club.name ?? t('platform.club')
    default:
      return t('platform.title')
  }
})

const cardPoints = computed(() => (store.series?.points ?? []).map((p) => ({ period: p.period, value: p.cards })))
const clubPoints = computed(() => (store.series?.points ?? []).map((p) => ({ period: p.period, value: p.new_clubs })))

const DASHBOARD_ROUTES = ['platform-dashboard', 'platform-region', 'platform-country', 'platform-club']

async function load(): Promise<void> {
  if (!DASHBOARD_ROUTES.includes(String(route.name))) {
    return // navigating away; the view is about to unmount
  }
  await page.run(() => {
    switch (level.value) {
      case 'club':
        return store.loadClub(param('clubId'))
      case 'country':
        return store.loadCountry(param('country'))
      case 'region':
        return store.loadRegion(param('region'))
      default:
        return store.loadGlobal()
    }
  })
}

function setPreset(preset: RangePreset): void {
  store.setPreset(preset)
}

function setCustom(range: DateRange): void {
  if (!store.setCustomRange(range)) {
    ui.notify('platform.invalidRange', 'error')
  }
}

function goCountry(): void {
  const code = normalizeCountry(countryInput.value)
  if (!code) {
    ui.notify('platform.invalidCountry', 'error')
    return
  }
  void router.push({ name: 'platform-country', params: { country: code } })
}

function exportClubs(rows: DashboardClubRow[]): void {
  const header = ['club_id', 'name', 'plan_code', 'lifecycle', 'members', 'cards', 'used_cards', 'included_cards', 'mrr_minor', 'currency', 'auto_approve_rate', 'csat_avg', 'nps', 'last_activity_at']
  const csv = toCsv(
    header,
    rows.map((r) => [r.club_id, r.name, r.plan_code, r.lifecycle, r.members, r.cards, r.used_cards, r.included_cards, r.mrr_minor, r.currency, r.auto_approve_rate, r.csat_avg, r.nps, r.last_activity_at])
  )
  downloadBlob(new Blob([csv], { type: 'text/csv;charset=utf-8' }), csvFilename(['cardsnap', 'clubs', param('country')]))
}

function exportTopClubs(): void {
  const rows = (store.summary?.top_clubs ?? []).map((c) => [c.club_id, c.name, c.country, c.cards])
  downloadBlob(new Blob([toCsv(['club_id', 'name', 'country', 'cards'], rows)], { type: 'text/csv;charset=utf-8' }), csvFilename(['cardsnap', 'top-clubs']))
}

watch(
  () => [route.fullPath, store.range.from, store.range.to],
  () => load(),
  { immediate: true }
)
</script>

<template>
  <section class="page platform-dashboard">
    <header class="page__header">
      <h1>{{ title }}</h1>
      <RouterLink class="btn" :to="{ name: 'platform-feedback' }" data-test="inbox-link">{{ t('platform.feedbackInbox') }}</RouterLink>
    </header>
    <Breadcrumbs :crumbs="crumbs" />
    <DateRangeFilter :preset="store.preset" :range="store.range" @preset="setPreset" @custom="setCustom" />
    <ErrorBanner :error="page.error.value" />
    <p v-if="page.loading.value" class="muted" role="status">{{ t('common.loading') }}</p>

    <template v-if="level === 'club'">
      <ClubDrilldown v-if="store.club" :data="store.club" />
    </template>
    <template v-else-if="store.summary">
      <form v-if="level === 'global'" class="inline-form" data-test="country-jump" @submit.prevent="goCountry">
        <label class="field field--inline">
          <span>{{ t('platform.countryFilter') }}</span>
          <input v-model="countryInput" maxlength="2" size="3" autocomplete="off" :placeholder="'GB'" data-test="country-input" />
        </label>
        <button type="submit" class="btn btn--small">{{ t('platform.go') }}</button>
      </form>
      <DashboardKpis :summary="store.summary" />
      <div class="grid-2">
        <section class="panel">
          <TrendChart :points="cardPoints" :label="t('platform.cardsScanned', { unit: t(`platform.granularity.${store.granularity}`) })" />
        </section>
        <section class="panel">
          <TrendChart :points="clubPoints" :label="t('platform.newClubsTrend', { unit: t(`platform.granularity.${store.granularity}`) })" mode="line" />
        </section>
      </div>

      <RegionTable
        v-if="level === 'global' && store.regions"
        :rows="store.regions.rows"
        kind="region"
        @select="(key) => router.push({ name: 'platform-region', params: { region: key } })"
      />
      <RegionTable
        v-if="level === 'region' && store.region"
        :rows="store.region.countries"
        kind="country"
        :filename-hint="param('region')"
        @select="(key) => router.push({ name: 'platform-country', params: { country: key } })"
      />

      <section v-if="level === 'country' && store.country" class="panel">
        <div class="toolbar">
          <h2>{{ t('platform.clubsInCountry') }}</h2>
          <button type="button" class="btn btn--small" data-test="export-clubs" @click="exportClubs(store.country.club_rows)">{{ t('platform.exportCsv') }}</button>
        </div>
        <div class="table-wrap">
          <table class="table table--compact" data-test="clubs-table">
            <thead>
              <tr>
                <th scope="col">{{ t('platform.club') }}</th>
                <th scope="col">{{ t('platform.plan') }}</th>
                <th scope="col">{{ t('platform.members') }}</th>
                <th scope="col">{{ t('platform.cards') }}</th>
                <th scope="col">{{ t('platform.usageVsCap') }}</th>
                <th scope="col">{{ t('platform.autoApproveRate') }}</th>
                <th scope="col">{{ t('platform.csat') }}</th>
                <th scope="col">{{ t('platform.lastActivity') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-if="store.country.club_rows.length === 0">
                <td colspan="8" class="muted">{{ t('platform.noData') }}</td>
              </tr>
              <tr v-for="c in store.country.club_rows" :key="c.club_id">
                <th scope="row">
                  <RouterLink :to="{ name: 'platform-club', params: { clubId: c.club_id } }" :data-test="`club-${c.club_id}`">{{ c.name }}</RouterLink>
                </th>
                <td>{{ t(`plans.${c.plan_code}`) }} <span class="badge" :class="`badge--lc-${c.lifecycle}`">{{ t(`platform.lifecycle.${c.lifecycle}`) }}</span></td>
                <td>{{ fmt.number(c.members) }}</td>
                <td>{{ fmt.number(c.cards) }}</td>
                <td>{{ fmt.number(c.used_cards) }} / {{ fmt.number(c.included_cards) }}</td>
                <td>{{ fmt.percent(c.auto_approve_rate) }}</td>
                <td>{{ c.csat_avg === null ? '–' : fmt.decimal1(c.csat_avg) }}</td>
                <td>{{ fmt.dateTime(c.last_activity_at) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <section v-if="store.summary.top_clubs.length" class="panel">
        <div class="toolbar">
          <h2>{{ t('platform.topClubs') }}</h2>
          <button type="button" class="btn btn--small" data-test="export-top" @click="exportTopClubs">{{ t('platform.exportCsv') }}</button>
        </div>
        <ol class="top-clubs" data-test="top-clubs">
          <li v-for="c in store.summary.top_clubs" :key="c.club_id">
            <RouterLink :to="{ name: 'platform-club', params: { clubId: c.club_id } }">{{ c.name }}</RouterLink>
            <span class="muted">{{ c.country }}</span> · {{ t('platform.cardsCount', c.cards) }}
          </li>
        </ol>
      </section>
    </template>
  </section>
</template>
